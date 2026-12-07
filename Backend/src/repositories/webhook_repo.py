"""Async repository for deduplicated ``webhook_events`` persistence."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import raiseload

from src.models.webhook_event import WebhookEvent


class WebhookEventRepository:
    """Concurrency-safe inbound webhook deduplication repository."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_provider_event(
        self,
        provider: str,
        external_event_id: str,
    ) -> WebhookEvent | None:
        """Fetch a persisted webhook delivery by ``(provider, external_event_id)``."""
        stmt = (
            select(WebhookEvent)
            .where(
                WebhookEvent.provider == provider,
                WebhookEvent.external_event_id == external_event_id,
            )
            .options(raiseload("*"))
        )
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def record_if_new(
        self,
        *,
        provider: str,
        external_event_id: str,
        payload_hash: str,
        payload: dict[str, Any],
    ) -> tuple[WebhookEvent, bool]:
        """Insert a verified webhook delivery or return existing record on duplicate.

        Uses PostgreSQL ``INSERT ... ON CONFLICT DO NOTHING`` so simultaneous duplicate
        deliveries never trigger ``IntegrityError`` or double-processing.
        """
        stmt = (
            pg_insert(WebhookEvent)
            .values(
                id=uuid4(),
                provider=provider,
                external_event_id=external_event_id,
                payload_hash=payload_hash,
                status="received",
                payload=payload,
            )
            .on_conflict_do_nothing(constraint="uq_webhook_events_provider_event")
            .returning(WebhookEvent.id)
        )
        res = await self._session.execute(stmt)
        inserted_id = res.scalar_one_or_none()
        if inserted_id is not None:
            row_res = await self._session.execute(
                select(WebhookEvent).where(WebhookEvent.id == inserted_id).options(raiseload("*"))
            )
            return row_res.scalar_one(), True

        existing = await self.get_by_provider_event(provider, external_event_id)
        if existing is None:
            raise RuntimeError(
                f"WebhookEvent conflict occurred, but row was missing for {provider}:{external_event_id}"
            )
        return existing, False

    async def mark_processed(self, event_id: UUID) -> None:
        """Transition webhook event status to ``processed``."""
        await self._session.execute(
            update(WebhookEvent)
            .where(WebhookEvent.id == event_id)
            .values(status="processed", processed_at=datetime.now(UTC))
        )

    async def mark_failed(self, event_id: UUID) -> None:
        """Transition webhook event status to ``failed``."""
        await self._session.execute(
            update(WebhookEvent).where(WebhookEvent.id == event_id).values(status="failed")
        )
