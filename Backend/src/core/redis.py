"""Async Redis client factory and bounded healthcheck utilities."""

from __future__ import annotations

from typing import cast

from redis.asyncio import Redis
from redis.exceptions import RedisError

from src.core.config import Settings
from src.core.exceptions import CacheConnectionError


def create_redis_client(settings: Settings) -> Redis:
    """Create a bounded async Redis client from validated runtime settings."""
    client = Redis.from_url(
        settings.redis_url,
        socket_timeout=settings.redis_socket_timeout_seconds,
        socket_connect_timeout=settings.redis_connect_timeout_seconds,
        health_check_interval=30,
        retry_on_timeout=False,
        decode_responses=True,
    )
    return cast(Redis, client)


async def check_redis_health(client: Redis) -> bool:
    """Verify Redis connectivity with ``PING``."""
    try:
        pong = await client.ping()
        return bool(pong)
    except RedisError as exc:
        raise CacheConnectionError(
            "Redis healthcheck failed",
            code="REDIS_HEALTHCHECK_FAILED",
            details={"reason": str(exc)},
        ) from exc


async def close_redis_client(client: Redis) -> None:
    """Close Redis connection pool cleanly on shutdown."""
    await client.aclose()
