"""FastAPI application factory with clean async lifespan management."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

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

        app.state.settings = runtime_settings
        app.state.ephemeris = ephemeris
        app.state.db_engine = db_engine
        app.state.session_factory = session_factory
        app.state.redis = redis
        app.state.compute_semaphore = compute_semaphore

        try:
            yield
        finally:
            await close_redis_client(redis)
            await db_engine.dispose()

    app = FastAPI(
        title="TARAVYA Astrology Engine API",
        version=ENGINE_VERSION,
        lifespan=lifespan,
    )
    app.add_middleware(CorrelationIdMiddleware)
    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(v1_router)
    return app


def __getattr__(name: str) -> FastAPI:
    """Lazily expose ``src.main:app`` for ``uvicorn src.main:app`` without import-time env coupling."""
    if name == "app":
        return create_app()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
