"""Versioned inbound webhook endpoints (``/api/v1/webhooks``)."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Annotated, Any

from arq.connections import ArqRedis
from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import PlainTextResponse
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_app_settings, get_arq_pool, get_db_session
from src.api.schemas.webhooks import MetaWebhookAckResponse
from src.core.config import Settings
from src.core.exceptions import ValidationDomainError, WebhookAuthError
from src.core.logging import get_correlation_id
from src.integrations.hmac_verify import verify_meta_signature
from src.repositories.webhook_repo import WebhookEventRepository

logger = logging.getLogger("taravya.api.webhooks")

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


def _extract_meta_event_ids(payload: dict[str, Any], payload_hash: str) -> list[str]:
    """Extract Meta ``wamid`` IDs from messages/statuses or fall back to payload SHA-256."""
    extracted: list[str] = []
    entries = payload.get("entry")
    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            changes = entry.get("changes")
            if not isinstance(changes, list):
                continue
            for change in changes:
                if not isinstance(change, dict):
                    continue
                value = change.get("value")
                if not isinstance(value, dict):
                    continue
                for group_key in ("messages", "statuses"):
                    items = value.get(group_key)
                    if not isinstance(items, list):
                        continue
                    for item in items:
                        if isinstance(item, dict):
                            item_id = item.get("id")
                            if isinstance(item_id, str) and item_id.strip():
                                extracted.append(item_id.strip())

    deduped = list(dict.fromkeys(extracted))
    if deduped:
        return deduped
    return [f"sha256:{payload_hash}"]


@router.get(
    "/meta",
    response_class=PlainTextResponse,
    status_code=status.HTTP_200_OK,
    summary="Meta WhatsApp webhook verification handshake",
)
async def verify_meta_webhook_challenge(
    settings: Annotated[Settings, Depends(get_app_settings)],
    hub_mode: Annotated[str | None, Query(alias="hub.mode")] = None,
    hub_verify_token: Annotated[str | None, Query(alias="hub.verify_token")] = None,
    hub_challenge: Annotated[str | None, Query(alias="hub.challenge")] = None,
) -> PlainTextResponse:
    """Validate ``hub.mode`` and ``hub.verify_token`` and echo plain-text ``hub.challenge``."""
    configured_token = settings.meta_verify_token
    if configured_token is None or not configured_token.strip():
        raise WebhookAuthError(
            "Meta webhook verify token is not configured.",
            status_code=503,
            code="META_VERIFY_TOKEN_UNCONFIGURED",
        )

    if hub_mode != "subscribe" or hub_challenge is None:
        raise WebhookAuthError(
            "Invalid Meta webhook verification request parameters.",
            status_code=403,
            code="INVALID_WEBHOOK_CHALLENGE",
        )

    expected_bytes = configured_token.strip().encode("utf-8")
    provided_bytes = (hub_verify_token or "").encode("utf-8")
    if not hmac.compare_digest(expected_bytes, provided_bytes):
        raise WebhookAuthError(
            "Invalid Meta webhook verification token.",
            status_code=403,
            code="INVALID_WEBHOOK_VERIFY_TOKEN",
        )

    return PlainTextResponse(content=hub_challenge, status_code=status.HTTP_200_OK)


@router.post(
    "/meta",
    response_model=MetaWebhookAckResponse,
    status_code=status.HTTP_200_OK,
    summary="Ingest HMAC-SHA256 signed Meta WhatsApp webhooks idempotently",
)
async def receive_meta_webhook(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    arq_pool: Annotated[ArqRedis | None, Depends(get_arq_pool)],
) -> MetaWebhookAckResponse:
    """Verify ``X-Hub-Signature-256`` over raw bytes, deduplicate events, and enqueue ARQ."""
    raw_body = await request.body()
    verify_meta_signature(
        raw_body=raw_body,
        signature_header=request.headers.get("X-Hub-Signature-256"),
        app_secret=settings.meta_app_secret,
    )

    payload_hash = hashlib.sha256(raw_body).hexdigest()
    try:
        parsed_payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationDomainError(
            "Meta webhook body must be valid UTF-8 JSON.",
            code="INVALID_WEBHOOK_JSON",
            details={"reason": str(exc)},
        ) from exc

    if not isinstance(parsed_payload, dict):
        raise ValidationDomainError(
            "Meta webhook payload must be a JSON object.",
            code="INVALID_WEBHOOK_PAYLOAD",
        )

    external_event_ids = _extract_meta_event_ids(parsed_payload, payload_hash)
    webhook_repo = WebhookEventRepository(session)
    new_event_db_ids: list[str] = []
    duplicate_count = 0

    for ext_id in external_event_ids:
        row, created = await webhook_repo.record_if_new(
            provider="meta",
            external_event_id=ext_id,
            payload_hash=payload_hash,
            payload=parsed_payload,
        )
        if created:
            new_event_db_ids.append(str(row.id))
        else:
            duplicate_count += 1

    await session.commit()

    enqueued_count = 0
    if new_event_db_ids:
        if arq_pool is None:
            logger.warning(
                "Verified Meta webhook persisted (%d new events) without ARQ pool",
                len(new_event_db_ids),
            )
        else:
            try:
                await arq_pool.enqueue_job(
                    "process_meta_webhook_task",
                    new_event_db_ids,
                    get_correlation_id(),
                )
                enqueued_count = len(new_event_db_ids)
            except (RedisError, OSError) as exc:
                logger.warning(
                    "Verified Meta webhook persisted (%d new events) but ARQ enqueue failed: %s",
                    len(new_event_db_ids),
                    exc,
                )

    return MetaWebhookAckResponse(
        received_count=len(external_event_ids),
        duplicate_count=duplicate_count,
        enqueued_count=enqueued_count,
        event_ids=external_event_ids,
    )
