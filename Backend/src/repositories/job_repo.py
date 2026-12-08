"""Async repository for ``background_jobs`` and ``dead_letter_jobs`` (DLQ)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import raiseload, selectinload

from src.models.background_job import BackgroundJob
from src.models.dead_letter_job import DeadLetterJob


class JobRepository:
    """Async repository managing ARQ job status transitions and transactional DLQ entries."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        job_id: UUID | None = None,
        job_type: str,
        user_id: UUID | None = None,
        profile_id: UUID | None = None,
        correlation_id: str | None = None,
        idempotency_key: str | None = None,
        max_attempts: int = 3,
    ) -> BackgroundJob:
        """Create a new ``queued`` background job record."""
        resolved_job_id = job_id or uuid4()
        cleaned_key = idempotency_key.strip() if idempotency_key is not None else None
        resolved_idempotency_key = (
            cleaned_key if cleaned_key else f"{job_type}:{resolved_job_id}"
        )[:128]
        job = BackgroundJob(
            id=resolved_job_id,
            job_type=job_type,
            status="queued",
            user_id=user_id,
            profile_id=profile_id,
            correlation_id=correlation_id,
            idempotency_key=resolved_idempotency_key,
            attempts=0,
            max_attempts=max_attempts,
        )
        self._session.add(job)
        await self._session.flush()
        return job

    async def get_by_id(
        self,
        job_id: UUID,
        *,
        owner_user_id: UUID | None = None,
        include_dead_letter: bool = False,
    ) -> BackgroundJob | None:
        """Retrieve a ``BackgroundJob`` by UUID with optional owner check and loading policy."""
        stmt = select(BackgroundJob).where(BackgroundJob.id == job_id)
        if owner_user_id is not None:
            stmt = stmt.where(BackgroundJob.user_id == owner_user_id)
        if include_dead_letter:
            stmt = stmt.options(selectinload(BackgroundJob.dead_letter_entry))
        else:
            stmt = stmt.options(raiseload("*"))
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_idempotency_key(
        self,
        idempotency_key: str,
        *,
        user_id: UUID | None = None,
    ) -> BackgroundJob | None:
        """Fetch an existing job associated with ``(user_id, idempotency_key)``."""
        stmt = select(BackgroundJob).where(BackgroundJob.idempotency_key == idempotency_key)
        if user_id is not None:
            stmt = stmt.where(BackgroundJob.user_id == user_id)
        else:
            stmt = stmt.where(BackgroundJob.user_id.is_(None))
        stmt = stmt.options(raiseload("*"))
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def mark_running(self, job_id: UUID, *, attempts: int) -> None:
        """Transition job status to ``running`` with active attempt count."""
        await self._session.execute(
            update(BackgroundJob)
            .where(BackgroundJob.id == job_id)
            .values(
                status="running",
                attempts=attempts,
                updated_at=datetime.now(UTC),
            )
        )

    async def mark_completed(
        self,
        job_id: UUID,
        *,
        result_metadata: dict[str, Any],
    ) -> None:
        """Transition job status to ``completed`` and persist output metadata."""
        now = datetime.now(UTC)
        await self._session.execute(
            update(BackgroundJob)
            .where(BackgroundJob.id == job_id)
            .values(
                status="completed",
                result_metadata=result_metadata,
                error_message=None,
                completed_at=now,
                updated_at=now,
            )
        )

    async def mark_failed(self, job_id: UUID, *, error_message: str) -> None:
        """Transition job status to ``failed`` awaiting retry."""
        await self._session.execute(
            update(BackgroundJob)
            .where(BackgroundJob.id == job_id)
            .values(
                status="failed",
                error_message=error_message[:4000],
                updated_at=datetime.now(UTC),
            )
        )

    async def mark_dead_lettered(
        self,
        *,
        job_id: UUID,
        job_type: str,
        payload: dict[str, Any],
        error_type: str,
        error_message: str,
        tb_text: str,
    ) -> DeadLetterJob:
        """Atomically mark job ``dead_lettered`` and persist its ``DeadLetterJob`` entry."""
        now = datetime.now(UTC)
        await self._session.execute(
            update(BackgroundJob)
            .where(BackgroundJob.id == job_id)
            .values(
                status="dead_lettered",
                error_message=error_message[:4000],
                updated_at=now,
            )
        )
        stmt = (
            pg_insert(DeadLetterJob)
            .values(
                id=uuid4(),
                job_id=job_id,
                job_type=job_type,
                payload=payload,
                error_type=error_type[:128],
                error_message=error_message[:4000],
                traceback=tb_text,
                failed_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_dead_letter_jobs_job_id")
            .returning(DeadLetterJob.id)
        )
        await self._session.execute(stmt)
        existing = await self.get_dead_letter_by_job_id(job_id)
        if existing is None:
            raise RuntimeError(f"DeadLetterJob insert failed unexpectedly for job_id={job_id}")
        return existing

    async def get_dead_letter_by_job_id(self, job_id: UUID) -> DeadLetterJob | None:
        """Fetch the DLQ record linked to ``job_id`` if any."""
        stmt = select(DeadLetterJob).where(DeadLetterJob.job_id == job_id).options(raiseload("*"))
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()
