"""Root process liveness and dependency readiness endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncEngine

from src.api.dependencies import (
    get_app_settings,
    get_db_engine,
    get_ephemeris_engine,
    get_redis_client,
)
from src.api.schemas.common import (
    DependencyHealth,
    HealthLiveResponse,
    HealthReadyResponse,
    WorkerHealthResponse,
)
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import EphemerisFileError
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.core.config import Settings
from src.core.database import check_database_health
from src.core.exceptions import CacheConnectionError, DatabaseConnectionError
from src.core.redis import check_redis_health
from src.workers.settings import ARQ_HEARTBEAT_PREFIX

router = APIRouter(tags=["health"])


@router.get(
    "/health/live",
    response_model=HealthLiveResponse,
    status_code=status.HTTP_200_OK,
    summary="Process liveness probe",
)
async def health_live(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> HealthLiveResponse:
    """Confirm the FastAPI process and event loop are responsive."""
    return HealthLiveResponse(
        status="ok",
        service="taravya-backend",
        engine_version=ENGINE_VERSION,
        min_mobile_version=settings.min_mobile_version,
    )


@router.get(
    "/health/ready",
    response_model=HealthReadyResponse,
    summary="Dependency readiness probe (PostgreSQL, Redis, Swiss Ephemeris)",
)
async def health_ready(
    db_engine: Annotated[AsyncEngine, Depends(get_db_engine)],
    redis: Annotated[Redis, Depends(get_redis_client)],
    ephemeris: Annotated[EphemerisEngine, Depends(get_ephemeris_engine)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> JSONResponse:
    """Verify PostgreSQL 16 pool, Redis 7 client, and verified ``.se1`` ephemeris files."""
    deps: dict[str, DependencyHealth] = {}
    all_up = True

    try:
        ok = await check_database_health(db_engine)
        deps["postgres"] = DependencyHealth(status="up" if ok else "down")
        all_up = all_up and ok
    except DatabaseConnectionError as exc:
        deps["postgres"] = DependencyHealth(status="down", detail=exc.message)
        all_up = False

    try:
        ok = await check_redis_health(redis)
        deps["redis"] = DependencyHealth(status="up" if ok else "down")
        all_up = all_up and ok
    except CacheConnectionError as exc:
        deps["redis"] = DependencyHealth(status="down", detail=exc.message)
        all_up = False

    try:
        ephemeris.verify_ephemeris_files()
        deps["ephemeris"] = DependencyHealth(status="up")
    except EphemerisFileError as exc:
        deps["ephemeris"] = DependencyHealth(status="down", detail=str(exc))
        all_up = False

    body = HealthReadyResponse(
        status="ready" if all_up else "degraded",
        engine_version=ENGINE_VERSION,
        min_mobile_version=settings.min_mobile_version,
        dependencies=deps,
    )
    http_status = status.HTTP_200_OK if all_up else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=http_status, content=body.model_dump(mode="json"))


@router.get(
    "/health/worker",
    response_model=WorkerHealthResponse,
    summary="ARQ worker heartbeat (credential-free infrastructure status)",
)
async def health_worker(
    redis: Annotated[Redis, Depends(get_redis_client)],
) -> JSONResponse:
    """Report whether a live ARQ worker heartbeat is present in Redis."""
    try:
        await check_redis_health(redis)
        worker_up = False
        async for _heartbeat_key in redis.scan_iter(match=f"{ARQ_HEARTBEAT_PREFIX}*"):
            worker_up = True
            break
    except (CacheConnectionError, RedisError):
        worker_up = False

    body = WorkerHealthResponse(
        status="up" if worker_up else "down",
        engine_version=ENGINE_VERSION,
    )
    http_status = status.HTTP_200_OK if worker_up else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=http_status, content=body.model_dump(mode="json"))
