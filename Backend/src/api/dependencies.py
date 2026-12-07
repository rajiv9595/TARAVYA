"""FastAPI Annotated dependency providers for DB sessions, Redis, Ephemeris, and services."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated, cast

from fastapi import Depends, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.core.config import Settings
from src.services.chart_service import ChartService
from src.services.idempotency_service import IdempotencyService
from src.services.profile_service import ProfileService


def get_app_settings(request: Request) -> Settings:
    """Return runtime ``Settings`` attached during FastAPI lifespan startup."""
    return cast(Settings, request.app.state.settings)


def get_db_engine(request: Request) -> AsyncEngine:
    """Return initialized SQLAlchemy ``AsyncEngine``."""
    return cast(AsyncEngine, request.app.state.db_engine)


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    """Return initialized SQLAlchemy async session factory."""
    return cast(async_sessionmaker[AsyncSession], request.app.state.session_factory)


async def get_db_session(
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> AsyncIterator[AsyncSession]:
    """Yield a request-scoped ``AsyncSession`` and close/rollback cleanly."""
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def get_redis_client(request: Request) -> Redis:
    """Return initialized async ``Redis`` client."""
    return cast(Redis, request.app.state.redis)


def get_ephemeris_engine(request: Request) -> EphemerisEngine:
    """Return startup-verified ``EphemerisEngine`` singleton."""
    return cast(EphemerisEngine, request.app.state.ephemeris)


def get_compute_semaphore(request: Request) -> asyncio.Semaphore:
    """Return shared bounded concurrency semaphore for astronomical thread offloading."""
    return cast(asyncio.Semaphore, request.app.state.compute_semaphore)


def get_profile_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProfileService:
    """Build request-scoped ``ProfileService``."""
    return ProfileService(session)


def get_idempotency_service(
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> IdempotencyService:
    """Build request-scoped ``IdempotencyService``."""
    return IdempotencyService(
        session_factory,
        ttl_seconds=settings.idempotency_ttl_seconds,
    )


def get_chart_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    redis: Annotated[Redis, Depends(get_redis_client)],
    ephemeris: Annotated[EphemerisEngine, Depends(get_ephemeris_engine)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    compute_semaphore: Annotated[asyncio.Semaphore, Depends(get_compute_semaphore)],
) -> ChartService:
    """Build request-scoped ``ChartService``."""
    return ChartService(
        session=session,
        redis=redis,
        ephemeris=ephemeris,
        settings=settings,
        compute_semaphore=compute_semaphore,
    )
