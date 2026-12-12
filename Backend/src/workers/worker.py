"""ARQ worker entrypoint and startup/shutdown lifecycle."""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime
from typing import Any, ClassVar, cast

import httpx
from arq import func
from arq.cron import CronJob, cron
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.core.config import Settings, get_settings
from src.core.database import check_database_health, create_async_db_engine, create_session_factory
from src.core.logging import configure_logging
from src.core.redis import check_redis_health, close_redis_client, create_redis_client
from src.services.pdf_service import VedicKundliPdfGenerator
from src.services.storage import ArtifactStorage, create_artifact_storage
from src.workers.settings import (
    ARQ_HEARTBEAT_KEY,
    ARQ_HEARTBEAT_TTL_SECONDS,
    ARQ_QUEUE_NAME,
    default_worker_redis_settings,
)
from src.workers.tasks import (
    generate_kundli_pdf_task,
    ingest_knowledge_source_task,
    process_meta_webhook_task,
    purge_expired_idempotency_keys_cron,
    purge_expired_refresh_tokens_cron,
    worker_heartbeat_cron,
)


async def startup(ctx: dict[str, Any], *, settings: Settings | None = None) -> None:
    """Initialize PostgreSQL pool, Redis client, fail-fast EphemerisEngine, and storage."""
    runtime_settings = settings or cast(Settings | None, ctx.get("settings")) or get_settings()
    configure_logging(
        level=runtime_settings.log_level,
        json_format=runtime_settings.log_json,
    )
    ephemeris = EphemerisEngine(runtime_settings.ephe_dir)
    ephemeris.verify_ephemeris_files()
    db_engine = create_async_db_engine(runtime_settings)
    session_factory = create_session_factory(db_engine)
    redis = create_redis_client(runtime_settings)
    await check_redis_health(redis)
    await check_database_health(db_engine)
    await redis.set(
        ARQ_HEARTBEAT_KEY,
        datetime.now(UTC).isoformat(),
        ex=ARQ_HEARTBEAT_TTL_SECONDS,
    )
    storage = create_artifact_storage(runtime_settings)
    pdf_generator = VedicKundliPdfGenerator()
    compute_semaphore = asyncio.Semaphore(runtime_settings.astro_compute_max_concurrency)
    gemini_http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(runtime_settings.gemini_timeout_seconds, connect=10.0),
        follow_redirects=False,
    )

    ctx["settings"] = runtime_settings
    ctx["ephemeris"] = ephemeris
    ctx["db_engine"] = db_engine
    ctx["session_factory"] = session_factory
    ctx["redis"] = redis
    ctx["storage"] = storage
    ctx["pdf_generator"] = pdf_generator
    ctx["compute_semaphore"] = compute_semaphore
    ctx["gemini_http_client"] = gemini_http_client


async def shutdown(ctx: dict[str, Any]) -> None:
    """Tear down HTTP clients, Redis, and PostgreSQL pools cleanly on worker exit."""
    gemini_http_client = ctx.get("gemini_http_client")
    if isinstance(gemini_http_client, httpx.AsyncClient):
        await gemini_http_client.aclose()
    redis = ctx.get("redis")
    if isinstance(redis, Redis):
        await redis.delete(ARQ_HEARTBEAT_KEY)
        await close_redis_client(redis)
    db_engine = ctx.get("db_engine")
    if isinstance(db_engine, AsyncEngine):
        await db_engine.dispose()
    storage = cast(ArtifactStorage | None, ctx.get("storage"))
    if storage is not None:
        await storage.close()


class WorkerSettings:
    """ARQ WorkerSettings read by ``arq src.workers.worker.WorkerSettings``."""

    functions: ClassVar[list[Any]] = [
        generate_kundli_pdf_task,
        func(
            ingest_knowledge_source_task,
            timeout=int(os.environ.get("TARAVYA_ARQ_INGESTION_TIMEOUT_SECONDS", "900")),
        ),
        process_meta_webhook_task,
    ]
    cron_jobs: ClassVar[list[CronJob]] = [
        cron(
            worker_heartbeat_cron,
            minute=set(range(60)),
            second={0, 30},
            run_at_startup=True,
            unique=False,
        ),
        cron(purge_expired_idempotency_keys_cron, minute={0, 15, 30, 45}),
        cron(purge_expired_refresh_tokens_cron, minute={5, 35}),
    ]
    on_startup: ClassVar[Any] = startup
    on_shutdown: ClassVar[Any] = shutdown
    redis_settings = default_worker_redis_settings()
    queue_name = ARQ_QUEUE_NAME
    max_tries = int(os.environ.get("TARAVYA_ARQ_MAX_TRIES", "3"))
    job_timeout = int(os.environ.get("TARAVYA_ARQ_JOB_TIMEOUT_SECONDS", "120"))
