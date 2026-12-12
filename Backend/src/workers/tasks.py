"""ARQ asynchronous task definitions, DLQ routing, and cron maintenance jobs."""

from __future__ import annotations

import asyncio
import logging
import traceback
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import httpx
from arq import Retry
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.api.schemas.charts import VedicChartRequest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.core.config import Settings
from src.core.exceptions import NotFoundError
from src.core.logging import correlation_context
from src.integrations.gemini_client import build_embedding_provider, build_rule_extractor
from src.repositories.idempotency_repo import IdempotencyRepository
from src.repositories.job_repo import JobRepository
from src.repositories.profile_repo import BirthProfileRepository
from src.repositories.rag_repo import IngestionJobRepository
from src.repositories.refresh_token_repo import RefreshTokenRepository
from src.repositories.webhook_repo import WebhookEventRepository
from src.services.chart_service import ChartService
from src.services.ingestion_service import DevKnowledgeService
from src.services.pdf_service import VedicKundliPdfGenerator
from src.services.storage import ArtifactStorage
from src.workers.settings import ARQ_HEARTBEAT_KEY, ARQ_HEARTBEAT_TTL_SECONDS, compute_backoff_defer

logger = logging.getLogger("taravya.worker.tasks")


async def _run_with_dlq(
    ctx: dict[str, Any],
    *,
    job_id: UUID,
    job_type: str,
    payload: dict[str, Any],
    correlation_id: str | None,
    work_fn: Callable[[AsyncSession], Awaitable[dict[str, Any]]],
) -> dict[str, Any]:
    """Execute an ARQ job with correlation ID binding, exponential retry, and atomic DLQ."""
    session_factory = cast(async_sessionmaker[AsyncSession], ctx["session_factory"])
    settings = cast(Settings, ctx["settings"])
    job_try = int(ctx.get("job_try", 1))

    with correlation_context(correlation_id):
        async with session_factory() as ledger_session:
            job_repo = JobRepository(ledger_session)
            job_row = await job_repo.get_by_id(job_id)
            max_attempts = job_row.max_attempts if job_row is not None else settings.arq_max_tries
            await job_repo.mark_running(job_id, attempts=job_try)
            await ledger_session.commit()

        logger.info(
            "Starting job %s (%s) attempt %d/%d",
            job_id,
            job_type,
            job_try,
            max_attempts,
        )

        async with session_factory() as work_session:
            try:
                result_metadata = await work_fn(work_session)
            except Exception as exc:
                await work_session.rollback()
                tb_text = traceback.format_exc()

                async with session_factory() as err_session:
                    err_repo = JobRepository(err_session)
                    if job_try < max_attempts:
                        defer = compute_backoff_defer(
                            job_try,
                            base_seconds=settings.arq_retry_base_seconds,
                        )
                        await err_repo.mark_failed(job_id, error_message=str(exc))
                        await err_session.commit()
                        logger.warning(
                            "Job %s attempt %d/%d failed (%s); scheduling retry in %.1fs",
                            job_id,
                            job_try,
                            max_attempts,
                            exc,
                            defer.total_seconds(),
                        )
                        raise Retry(defer=defer) from exc

                    await err_repo.mark_dead_lettered(
                        job_id=job_id,
                        job_type=job_type,
                        payload=payload,
                        error_type=type(exc).__name__,
                        error_message=str(exc),
                        tb_text=tb_text,
                    )
                    await err_session.commit()
                    logger.error(
                        "Job %s exhausted %d attempts and was routed to DLQ: %s",
                        job_id,
                        max_attempts,
                        exc,
                    )
                    raise

        async with session_factory() as done_session:
            done_repo = JobRepository(done_session)
            await done_repo.mark_completed(job_id, result_metadata=result_metadata)
            await done_session.commit()

        logger.info("Completed job %s (%s)", job_id, job_type)
        return result_metadata


async def generate_kundli_pdf_task(
    ctx: dict[str, Any],
    job_id_str: str,
    profile_id_str: str,
    vedic_request_payload: dict[str, Any],
    correlation_id: str | None = None,
) -> dict[str, Any]:
    """Compute or load versioned Vedic chart, render Kundli PDF, and store artifact."""
    job_id = UUID(job_id_str)
    profile_id = UUID(profile_id_str)

    async def _do_work(session: AsyncSession) -> dict[str, Any]:
        ephemeris = cast(EphemerisEngine, ctx["ephemeris"])
        redis = cast(Redis, ctx["redis"])
        settings = cast(Settings, ctx["settings"])
        storage = cast(ArtifactStorage, ctx["storage"])
        pdf_gen = cast(VedicKundliPdfGenerator, ctx["pdf_generator"])
        semaphore = cast(asyncio.Semaphore, ctx["compute_semaphore"])

        profile_repo = BirthProfileRepository(session)
        profile = await profile_repo.get_by_id(profile_id)
        if profile is None:
            raise NotFoundError(
                f"Birth profile {profile_id} was not found for PDF generation",
                code="PROFILE_NOT_FOUND",
            )

        req_data = {**vedic_request_payload, "profile_id": profile_id}
        vedic_req = VedicChartRequest.model_validate(req_data)

        chart_service = ChartService(
            session=session,
            redis=redis,
            ephemeris=ephemeris,
            settings=settings,
            compute_semaphore=semaphore,
        )
        envelope = await chart_service.compute_vedic(
            profile_id=profile_id,
            config=vedic_req.to_vedic_config(),
            vimshottari_max_level=max(3, vedic_req.vimshottari_max_level),
        )

        pdf_bytes = await asyncio.to_thread(
            pdf_gen.render,
            profile=profile,
            chart_payload=envelope.payload,
            ayanamsa=envelope.ayanamsa,
            house_system=envelope.house_system,
            node_type=envelope.node_type,
            engine_version=envelope.engine_version,
        )
        storage_key = f"kundli/{profile_id}/{job_id}.pdf"
        stored = await storage.save_bytes(
            key=storage_key,
            data=pdf_bytes,
            content_type="application/pdf",
        )
        return {
            "storage_key": stored.storage_key,
            "content_type": stored.content_type,
            "size_bytes": stored.size_bytes,
            "sha256_hex": stored.sha256_hex,
            "snapshot_id": str(envelope.snapshot_id) if envelope.snapshot_id else None,
        }

    return await _run_with_dlq(
        ctx,
        job_id=job_id,
        job_type="generate_kundli_pdf",
        payload={"profile_id": profile_id_str, "vedic_request": vedic_request_payload},
        correlation_id=correlation_id,
        work_fn=_do_work,
    )


async def process_meta_webhook_task(
    ctx: dict[str, Any],
    webhook_event_ids: list[str],
    correlation_id: str | None = None,
) -> dict[str, int]:
    """Process deduplicated inbound Meta webhook events asynchronously."""
    session_factory = cast(async_sessionmaker[AsyncSession], ctx["session_factory"])
    settings = cast(Settings, ctx["settings"])
    job_try = int(ctx.get("job_try", 1))
    processed_count = 0

    with correlation_context(correlation_id):
        try:
            async with session_factory() as session:
                repo = WebhookEventRepository(session)
                for raw_id in webhook_event_ids:
                    event_id = UUID(raw_id)
                    await repo.mark_processed(event_id)
                    processed_count += 1
                await session.commit()
        except Exception as exc:
            if job_try < settings.arq_max_tries:
                defer = compute_backoff_defer(
                    job_try,
                    base_seconds=settings.arq_retry_base_seconds,
                )
                raise Retry(defer=defer) from exc

            async with session_factory() as failed_session:
                repo = WebhookEventRepository(failed_session)
                for raw_id in webhook_event_ids:
                    await repo.mark_failed(UUID(raw_id))
                await failed_session.commit()
            logger.error(
                "Meta webhook task exhausted %d attempts",
                settings.arq_max_tries,
            )
            raise

        logger.info("Processed %d Meta webhook event(s)", processed_count)
    return {"processed_count": processed_count}


async def worker_heartbeat_cron(ctx: dict[str, Any]) -> dict[str, str]:
    """Refresh the private worker heartbeat key consumed only by the health endpoint."""
    redis = cast(Redis, ctx["redis"])
    heartbeat = datetime.now(UTC).isoformat()
    await redis.set(
        ARQ_HEARTBEAT_KEY,
        heartbeat,
        ex=ARQ_HEARTBEAT_TTL_SECONDS,
    )
    return {"heartbeat": heartbeat}


async def purge_expired_idempotency_keys_cron(ctx: dict[str, Any]) -> dict[str, int]:
    """Scheduled ARQ cron task deleting expired ``idempotency_keys`` in bounded batches."""
    session_factory = cast(async_sessionmaker[AsyncSession], ctx["session_factory"])
    settings = cast(Settings, ctx["settings"])
    batch_size = settings.idempotency_cleanup_batch_size
    total_deleted = 0

    with correlation_context(f"cron-idem-{uuid4().hex[:10]}"):
        for _ in range(20):
            async with session_factory() as session:
                repo = IdempotencyRepository(session)
                deleted = await repo.purge_expired(batch_size=batch_size)
                await session.commit()
            total_deleted += deleted
            if deleted < batch_size:
                break

        logger.info("Purged %d expired idempotency_keys row(s)", total_deleted)
    return {"deleted_count": total_deleted}


async def purge_expired_refresh_tokens_cron(ctx: dict[str, Any]) -> dict[str, int]:
    """Scheduled ARQ cron task deleting expired ``refresh_tokens`` in bounded batches."""
    session_factory = cast(async_sessionmaker[AsyncSession], ctx["session_factory"])
    settings = cast(Settings, ctx["settings"])
    batch_size = settings.refresh_token_cleanup_batch_size
    total_deleted = 0

    with correlation_context(f"cron-rtok-{uuid4().hex[:10]}"):
        for _ in range(20):
            async with session_factory() as session:
                repo = RefreshTokenRepository(session)
                deleted = await repo.purge_expired(batch_size=batch_size)
                await session.commit()
            total_deleted += deleted
            if deleted < batch_size:
                break

        logger.info("Purged %d expired refresh_tokens row(s)", total_deleted)
    return {"deleted_count": total_deleted}


async def ingest_knowledge_source_task(
    ctx: dict[str, Any],
    job_id_str: str,
    ingestion_job_id_str: str,
    correlation_id: str | None = None,
) -> dict[str, Any]:
    """Extract candidate astrological rules from uploaded text/PDF and store for review."""
    job_id = UUID(job_id_str)
    ingestion_job_id = UUID(ingestion_job_id_str)
    session_factory = cast(async_sessionmaker[AsyncSession], ctx["session_factory"])

    async with session_factory() as run_session:
        await IngestionJobRepository(run_session).mark_running(ingestion_job_id)
        await run_session.commit()

    async def _do_work(session: AsyncSession) -> dict[str, Any]:
        settings = cast(Settings, ctx["settings"])
        http_client = cast(httpx.AsyncClient | None, ctx.get("gemini_http_client"))
        embedding_provider = build_embedding_provider(settings, http_client=http_client)
        rule_extractor = build_rule_extractor(settings, http_client=http_client)
        service = DevKnowledgeService(
            embedding_provider=embedding_provider,
            rule_extractor=rule_extractor,
        )
        updated = await service.process_ingestion_job(
            session,
            ingestion_job_id=ingestion_job_id,
        )
        await session.commit()
        return {
            "ingestion_job_id": str(updated.id),
            "chunk_count": updated.chunk_count,
            "extracted_rules_count": updated.extracted_rules_count,
            "extractor": rule_extractor.extractor_name,
        }

    try:
        return await _run_with_dlq(
            ctx,
            job_id=job_id,
            job_type="ingest_knowledge_source",
            payload={"ingestion_job_id": ingestion_job_id_str},
            correlation_id=correlation_id,
            work_fn=_do_work,
        )
    except Exception as exc:
        if not isinstance(exc, Retry):
            session_factory = cast(async_sessionmaker[AsyncSession], ctx["session_factory"])
            async with session_factory() as err_session:
                repo = IngestionJobRepository(err_session)
                await repo.mark_failed(
                    ingestion_job_id,
                    error_message=f"Ingestion failed: {type(exc).__name__}: {exc}",
                )
                await err_session.commit()
        raise
