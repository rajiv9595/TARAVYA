"""ARQ Redis connection and worker configuration helpers."""

from __future__ import annotations

import os
from datetime import timedelta
from uuid import uuid4

from arq.connections import RedisSettings

ARQ_QUEUE_NAME: str = "arq:queue"
ARQ_HEARTBEAT_PREFIX: str = "taravya:worker:heartbeat:v2:"
ARQ_HEARTBEAT_TTL_SECONDS: int = 120


def resolve_worker_id() -> str:
    """Resolve a stable, non-secret worker identity for this process instance."""
    for variable in ("TARAVYA_WORKER_ID", "RENDER_INSTANCE_ID", "HOSTNAME"):
        value = os.environ.get(variable, "").strip()
        if value:
            return value
    return uuid4().hex


ARQ_WORKER_ID: str = resolve_worker_id()
ARQ_HEARTBEAT_KEY: str = f"{ARQ_HEARTBEAT_PREFIX}{ARQ_WORKER_ID}"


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
