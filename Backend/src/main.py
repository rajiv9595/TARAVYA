"""FastAPI application factory with clean async lifespan management."""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from arq import create_pool
from arq.connections import ArqRedis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.exceptions import RedisError
from timezonefinder import TimezoneFinder

from src.api.exception_handlers import register_exception_handlers
from src.api.middleware import CorrelationIdMiddleware
from src.api.v1 import v1_router
from src.api.v1.health import router as health_router
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.core.config import Settings, get_settings
from src.core.database import create_async_db_engine, create_session_factory
from src.core.logging import configure_logging
from src.core.redis import close_redis_client, create_redis_client
from src.services.storage import create_artifact_storage
from src.workers.settings import ARQ_QUEUE_NAME, build_arq_redis_settings

logger = logging.getLogger("taravya.api")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct the FastAPI application bound to validated ``Settings``."""
    runtime_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(
            level=runtime_settings.log_level,
            json_format=runtime_settings.log_json,
        )
        # Fail fast if required Swiss Ephemeris (.se1) files are missing or corrupt.
        ephemeris = EphemerisEngine(runtime_settings.ephe_dir)
        db_engine = create_async_db_engine(runtime_settings)
        session_factory = create_session_factory(db_engine)
        redis = create_redis_client(runtime_settings)
        compute_semaphore = asyncio.Semaphore(runtime_settings.astro_compute_max_concurrency)
        artifact_storage = create_artifact_storage(runtime_settings)
        geoapify_http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(runtime_settings.geoapify_timeout_seconds),
            follow_redirects=False,
        )
        gemini_http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(runtime_settings.gemini_timeout_seconds),
            follow_redirects=False,
        )
        timezone_finder = await asyncio.to_thread(TimezoneFinder, in_memory=True)
        timezone_finder_lock = threading.Lock()

        arq_pool: ArqRedis | None = None
        try:
            arq_pool = await create_pool(
                build_arq_redis_settings(runtime_settings.redis_url),
                default_queue_name=ARQ_QUEUE_NAME,
            )
        except (RedisError, OSError) as exc:
            logger.warning("ARQ Redis pool unavailable during API startup: %s", exc)

        app.state.settings = runtime_settings
        app.state.ephemeris = ephemeris
        app.state.db_engine = db_engine
        app.state.session_factory = session_factory
        app.state.redis = redis
        app.state.compute_semaphore = compute_semaphore
        app.state.artifact_storage = artifact_storage
        app.state.arq_pool = arq_pool
        app.state.geoapify_http_client = geoapify_http_client
        app.state.gemini_http_client = gemini_http_client
        app.state.timezone_finder = timezone_finder
        app.state.timezone_finder_lock = timezone_finder_lock

        try:
            yield
        finally:
            await gemini_http_client.aclose()
            await geoapify_http_client.aclose()
            if arq_pool is not None:
                await arq_pool.aclose()
            await close_redis_client(redis)
            await db_engine.dispose()
            await artifact_storage.close()

    app = FastAPI(
        title="TARAVYA Astrology Engine API",
        version=ENGINE_VERSION,
        lifespan=lifespan,
    )
    app.state.settings = runtime_settings
    app.add_middleware(CorrelationIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=runtime_settings.cors_allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Client-Platform",
            "X-Request-ID",
        ],
        expose_headers=[
            "Content-Disposition",
            "ETag",
            "Retry-After",
            "X-Artifact-SHA256",
            "X-Cache-Status",
            "X-Idempotency-Replayed",
            "X-RateLimit-Limit",
            "X-RateLimit-Remaining",
            "X-RateLimit-Reset",
            "X-Request-ID",
        ],
    )
    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(v1_router)
    return app


def __getattr__(name: str) -> FastAPI:
    """Lazily expose ``src.main:app`` for ``uvicorn src.main:app`` without import-time env coupling."""
    if name == "app":
        return create_app()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
