"""Asynchronous background job orchestration for Kundli PDF reports."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from arq.connections import ArqRedis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import Settings
from src.core.exceptions import (
    ArtifactNotFoundError,
    CacheConnectionError,
    JobNotReadyError,
    NotFoundError,
)
from src.models.background_job import BackgroundJob
from src.repositories.job_repo import JobRepository
from src.repositories.profile_repo import BirthProfileRepository
from src.services.storage import ArtifactStorage


class JobService:
    """Validates, persists, enqueues, and retrieves async Kundli generation jobs."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        arq_pool: ArqRedis | None,
        storage: ArtifactStorage,
        settings: Settings,
    ) -> None:
        self._session = session
        self._arq_pool = arq_pool
        self._storage = storage
        self._settings = settings
        self._job_repo = JobRepository(session)
        self._profile_repo = BirthProfileRepository(session)

    async def enqueue_kundli_report(
        self,
        *,
        profile_id: UUID,
        vedic_request_payload: dict[str, Any],
        user_id: UUID | None = None,
        correlation_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> BackgroundJob:
        """Validate BirthProfile ownership, persist queued job row, and enqueue to ARQ."""
        profile = await self._profile_repo.get_by_id(profile_id, owner_user_id=user_id)
        if profile is None:
            raise NotFoundError(
                f"Birth profile {profile_id} was not found",
                code="PROFILE_NOT_FOUND",
                details={"profile_id": str(profile_id)},
            )

        if self._arq_pool is None:
            raise CacheConnectionError(
                "ARQ Redis pool is unavailable; cannot enqueue background job",
                code="JOB_QUEUE_UNAVAILABLE",
            )

        cleaned_idem_key = idempotency_key.strip() if idempotency_key is not None else None
        if cleaned_idem_key == "":
            cleaned_idem_key = None

        if cleaned_idem_key is not None:
            existing_job = await self._job_repo.get_by_idempotency_key(
                cleaned_idem_key,
                user_id=user_id,
            )
            if existing_job is not None:
                if existing_job.status != "failed":
                    return existing_job
                existing_job.status = "queued"
                existing_job.error_message = None
                existing_job.attempts = 0
                await self._session.commit()
                job = existing_job
            else:
                job = await self._job_repo.create(
                    job_id=uuid4(),
                    job_type="generate_kundli_pdf",
                    user_id=user_id,
                    profile_id=profile_id,
                    correlation_id=correlation_id,
                    idempotency_key=cleaned_idem_key,
                    max_attempts=self._settings.arq_max_tries,
                )
                await self._session.commit()
        else:
            generated_job_id = uuid4()
            job = await self._job_repo.create(
                job_id=generated_job_id,
                job_type="generate_kundli_pdf",
                user_id=user_id,
                profile_id=profile_id,
                correlation_id=correlation_id,
                idempotency_key=f"generate_kundli_pdf:{generated_job_id}",
                max_attempts=self._settings.arq_max_tries,
            )
            await self._session.commit()

        try:
            await self._arq_pool.enqueue_job(
                "generate_kundli_pdf_task",
                str(job.id),
                str(profile_id),
                vedic_request_payload,
                correlation_id,
                _job_id=str(job.id),
            )
        except (RedisError, OSError) as exc:
            await self._job_repo.mark_failed(job.id, error_message=f"Enqueue failed: {exc}")
            await self._session.commit()
            raise CacheConnectionError(
                "Failed to enqueue background job onto Redis ARQ",
                code="JOB_ENQUEUE_FAILED",
                details={"job_id": str(job.id)},
            ) from exc

        return job

    async def get_job(
        self,
        job_id: UUID,
        *,
        owner_user_id: UUID | None = None,
    ) -> BackgroundJob:
        """Retrieve a BackgroundJob by ID (optionally owner-scoped) or raise 404."""
        job = await self._job_repo.get_by_id(job_id, owner_user_id=owner_user_id)
        if job is None:
            raise NotFoundError(
                f"Background job {job_id} was not found",
                code="JOB_NOT_FOUND",
                details={"job_id": str(job_id)},
            )
        return job

    async def read_report_pdf(
        self,
        job_id: UUID,
        *,
        owner_user_id: UUID | None = None,
    ) -> tuple[BackgroundJob, bytes]:
        """Load finished Kundli PDF bytes for owner-scoped ``job_id`` or raise 404/409."""
        job = await self.get_job(job_id, owner_user_id=owner_user_id)
        if job.status != "completed":
            raise JobNotReadyError(
                f"Report job {job_id} is currently '{job.status}', not 'completed'.",
                code="REPORT_NOT_READY",
                details={"job_id": str(job_id), "status": job.status},
            )
        meta = job.result_metadata or {}
        storage_key = meta.get("storage_key")
        if not isinstance(storage_key, str) or not storage_key:
            raise ArtifactNotFoundError(
                f"Completed job {job_id} has no persisted storage_key.",
                code="ARTIFACT_NOT_FOUND",
            )
        pdf_bytes = await self._storage.read_bytes(key=storage_key)
        return job, pdf_bytes
