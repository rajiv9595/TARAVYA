"""Concurrency-safe HTTP Idempotency-Key orchestration service."""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.core.exceptions import (
    IdempotencyConflictError,
    IdempotencyInProgressError,
    ValidationDomainError,
)
from src.repositories.idempotency_repo import IdempotencyRepository


def compute_request_hash(
    endpoint: str,
    payload: Mapping[str, Any],
    *,
    actor_scope: str = "anon",
) -> str:
    """Compute canonical SHA-256 hash over actor scope, endpoint, and JSON payload."""
    canonical = json.dumps(
        {"actor_scope": actor_scope, "endpoint": endpoint, "payload": payload},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class IdempotencyService:
    """Enforces atomic claim, cached replay, and 409 conflict semantics for write endpoints."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        ttl_seconds: int = 86400,
        in_progress_wait_seconds: float = 2.5,
    ) -> None:
        self._session_factory = session_factory
        self._ttl_seconds = ttl_seconds
        self._wait_seconds = in_progress_wait_seconds

    async def execute_idempotent(
        self,
        *,
        idempotency_key: str,
        endpoint: str,
        request_payload: Mapping[str, Any],
        action: Callable[[], Awaitable[tuple[int, dict[str, Any]]]],
        actor_scope: str = "anon",
    ) -> tuple[int, dict[str, Any], bool]:
        """Run ``action`` once for ``(idempotency_key, endpoint, actor_scope)``."""
        normalized_key = idempotency_key.strip()
        if not normalized_key or len(normalized_key) > 128:
            raise ValidationDomainError(
                "Idempotency-Key header must be a non-empty string up to 128 characters.",
                code="INVALID_IDEMPOTENCY_KEY",
            )

        normalized_scope = (actor_scope or "anon").strip()[:64] or "anon"
        req_hash = compute_request_hash(
            endpoint,
            request_payload,
            actor_scope=normalized_scope,
        )
        expires_at = datetime.now(UTC) + timedelta(seconds=self._ttl_seconds)

        claimed = await self._try_claim_or_wait(
            idempotency_key=normalized_key,
            endpoint=endpoint,
            actor_scope=normalized_scope,
            request_hash=req_hash,
            expires_at=expires_at,
        )
        if claimed is not None:
            status_code, body = claimed
            return status_code, body, True

        try:
            status_code, body = await action()
        except Exception:
            await self._mark_failed(
                idempotency_key=normalized_key,
                endpoint=endpoint,
                actor_scope=normalized_scope,
            )
            raise

        await self._mark_completed(
            idempotency_key=normalized_key,
            endpoint=endpoint,
            actor_scope=normalized_scope,
            status_code=status_code,
            response_body=body,
        )
        return status_code, body, False

    async def _try_claim_or_wait(
        self,
        *,
        idempotency_key: str,
        endpoint: str,
        actor_scope: str,
        request_hash: str,
        expires_at: datetime,
    ) -> tuple[int, dict[str, Any]] | None:
        """Return ``None`` when caller claimed execution, or ``(status, body)`` for replay."""
        deadline = time.monotonic() + self._wait_seconds

        while True:
            async with self._session_factory() as ledger_session:
                repo = IdempotencyRepository(ledger_session)
                if await repo.try_claim(
                    idempotency_key=idempotency_key,
                    endpoint=endpoint,
                    actor_scope=actor_scope,
                    request_hash=request_hash,
                    expires_at=expires_at,
                ):
                    await ledger_session.commit()
                    return None
                await ledger_session.commit()

                existing = await repo.get(
                    idempotency_key,
                    endpoint,
                    actor_scope=actor_scope,
                )
                if existing is None:
                    continue

                now = datetime.now(UTC)
                if existing.expires_at > now and existing.request_hash != request_hash:
                    raise IdempotencyConflictError(
                        "Idempotency-Key was previously used with a different request payload.",
                        code="IDEMPOTENCY_KEY_PAYLOAD_MISMATCH",
                        details={"endpoint": endpoint},
                    )

                if existing.status == "completed" and existing.expires_at > now:
                    return (
                        int(existing.response_status_code or 200),
                        dict(existing.response_body or {}),
                    )

                if (existing.status == "failed" or existing.expires_at <= now) and (
                    await repo.reclaim_failed_or_expired(
                        idempotency_key=idempotency_key,
                        endpoint=endpoint,
                        actor_scope=actor_scope,
                        request_hash=request_hash,
                        expires_at=expires_at,
                    )
                ):
                    await ledger_session.commit()
                    return None

            if time.monotonic() >= deadline:
                raise IdempotencyInProgressError(
                    "A matching request with this Idempotency-Key is currently in progress.",
                    code="IDEMPOTENCY_REQUEST_IN_PROGRESS",
                    details={"endpoint": endpoint},
                )
            await asyncio.sleep(0.05)

    async def _mark_completed(
        self,
        *,
        idempotency_key: str,
        endpoint: str,
        actor_scope: str,
        status_code: int,
        response_body: dict[str, Any],
    ) -> None:
        async with self._session_factory() as ledger_session:
            repo = IdempotencyRepository(ledger_session)
            await repo.mark_completed(
                idempotency_key=idempotency_key,
                endpoint=endpoint,
                actor_scope=actor_scope,
                status_code=status_code,
                response_body=response_body,
            )
            await ledger_session.commit()

    async def _mark_failed(
        self,
        *,
        idempotency_key: str,
        endpoint: str,
        actor_scope: str,
    ) -> None:
        async with self._session_factory() as ledger_session:
            repo = IdempotencyRepository(ledger_session)
            await repo.mark_failed(
                idempotency_key=idempotency_key,
                endpoint=endpoint,
                actor_scope=actor_scope,
            )
            await ledger_session.commit()
