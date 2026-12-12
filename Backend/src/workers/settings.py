"""ARQ Redis connection and worker configuration helpers."""

from __future__ import annotations

import os
from datetime import timedelta

from arq.connections import RedisSettings

ARQ_QUEUE_NAME: str = "arq:queue"
ARQ_HEARTBEAT_KEY: str = "taravya:worker:heartbeat:v1"
ARQ_HEARTBEAT_TTL_SECONDS: int = 180


def build_arq_redis_settings(redis_url: str) -> RedisSettings:
    """Parse ``redis://`` or ``rediss://`` DSN into ``arq.connections.RedisSettings``."""
    return RedisSettings.from_dsn(redis_url)


def default_worker_redis_settings() -> RedisSettings:
    """Resolve RedisSettings safely at import time for ``arq`` CLI startup."""
    dsn = os.environ.get("TARAVYA_REDIS_URL") or os.environ.get(
        "REDIS_URL",
        "redis://localhost:6379/0",
    )
    return build_arq_redis_settings(dsn)


def compute_backoff_defer(attempt: int, *, base_seconds: float = 2.0) -> timedelta:
    """Compute bounded exponential retry delay starting from attempt 1."""
    delay = min(base_seconds * (2 ** max(attempt - 1, 0)), 60.0)
    return timedelta(seconds=delay)
