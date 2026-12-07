"""Async repository for atomic ``idempotency_keys`` state management."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.idempotency import IdempotencyKey


class IdempotencyRepository:
    """Concurrent-safe idempotency ledger repository using composite PK locking."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(
        self,
        idempotency_key: str,
        endpoint: str,
        *,
        actor_scope: str = "anon",
    ) -> IdempotencyKey | None:
        """Read current idempotency row bypassing any stale session cache."""
        stmt = (
            select(IdempotencyKey)
            .where(
                IdempotencyKey.idempotency_key == idempotency_key,
                IdempotencyKey.endpoint == endpoint,
                IdempotencyKey.actor_scope == actor_scope,
            )
            .execution_options(populate_existing=True)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def try_claim(
        self,
        *,
        idempotency_key: str,
        endpoint: str,
        actor_scope: str = "anon",
        request_hash: str,
        expires_at: datetime,
    ) -> bool:
        """Atomically purge expired entry and attempt ``in_progress`` claim."""
        now = datetime.now(UTC)
        await self._session.execute(
            delete(IdempotencyKey).where(
                IdempotencyKey.idempotency_key == idempotency_key,
                IdempotencyKey.endpoint == endpoint,
                IdempotencyKey.actor_scope == actor_scope,
                IdempotencyKey.expires_at <= now,
            )
        )
        stmt = (
            pg_insert(IdempotencyKey)
            .values(
                idempotency_key=idempotency_key,
                endpoint=endpoint,
                actor_scope=actor_scope,
                request_hash=request_hash,
                status="in_progress",
                response_status_code=None,
                response_body=None,
                expires_at=expires_at,
            )
            .on_conflict_do_nothing(index_elements=["idempotency_key", "endpoint", "actor_scope"])
            .returning(IdempotencyKey.idempotency_key)
        )
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none() is not None

    async def reclaim_failed_or_expired(
        self,
        *,
        idempotency_key: str,
        endpoint: str,
        actor_scope: str = "anon",
        request_hash: str,
        expires_at: datetime,
    ) -> bool:
        """Atomically reclaim a prior ``failed`` or expired record for retry."""
        now = datetime.now(UTC)
        stmt = (
            update(IdempotencyKey)
            .where(
                IdempotencyKey.idempotency_key == idempotency_key,
                IdempotencyKey.endpoint == endpoint,
                IdempotencyKey.actor_scope == actor_scope,
                IdempotencyKey.request_hash == request_hash,
                or_(IdempotencyKey.status == "failed", IdempotencyKey.expires_at <= now),
            )
            .values(
                status="in_progress",
                response_status_code=None,
                response_body=None,
                expires_at=expires_at,
            )
            .returning(IdempotencyKey.idempotency_key)
        )
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none() is not None

    async def mark_completed(
        self,
        *,
        idempotency_key: str,
        endpoint: str,
        actor_scope: str = "anon",
        status_code: int,
        response_body: dict[str, Any],
    ) -> None:
        """Persist final response status code and body for future replays."""
        await self._session.execute(
            update(IdempotencyKey)
            .where(
                IdempotencyKey.idempotency_key == idempotency_key,
                IdempotencyKey.endpoint == endpoint,
                IdempotencyKey.actor_scope == actor_scope,
            )
            .values(
                status="completed",
                response_status_code=status_code,
                response_body=response_body,
            )
        )

    async def mark_failed(
        self,
        *,
        idempotency_key: str,
        endpoint: str,
        actor_scope: str = "anon",
    ) -> None:
        """Mark claim as ``failed`` so subsequent retries may reclaim it."""
        await self._session.execute(
            update(IdempotencyKey)
            .where(
                IdempotencyKey.idempotency_key == idempotency_key,
                IdempotencyKey.endpoint == endpoint,
                IdempotencyKey.actor_scope == actor_scope,
            )
            .values(status="failed")
        )

    async def purge_expired(self, *, batch_size: int = 500) -> int:
        """Delete expired idempotency rows in a bounded batch to avoid lock contention."""
        now = datetime.now(UTC)
        expired_batch = (
            select(
                IdempotencyKey.idempotency_key,
                IdempotencyKey.endpoint,
                IdempotencyKey.actor_scope,
            )
            .where(IdempotencyKey.expires_at <= now)
            .order_by(IdempotencyKey.expires_at.asc())
            .limit(batch_size)
        )
        res = await self._session.execute(
            delete(IdempotencyKey)
            .where(
                tuple_(
                    IdempotencyKey.idempotency_key,
                    IdempotencyKey.endpoint,
                    IdempotencyKey.actor_scope,
                ).in_(expired_batch)
            )
            .returning(IdempotencyKey.idempotency_key)
        )
        return len(res.scalars().all())
