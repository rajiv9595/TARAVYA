"""Atomic Redis Lua sliding-window rate limiter with tiered presets and fail-open guard."""

from __future__ import annotations

import ipaddress
import logging
import time
from dataclasses import dataclass
from typing import Annotated, Any, Final, cast
from uuid import uuid4

from fastapi import Depends, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from src.api.dependencies import get_app_settings, get_current_user, get_redis_client
from src.core.config import Settings
from src.core.exceptions import ExternalServiceError, RateLimitExceededError
from src.models.user import User

logger = logging.getLogger("taravya.rate_limit")

_SLIDING_WINDOW_LUA: Final[str] = """
local key = KEYS[1]
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]

local window_start = now_ms - window_ms
redis.call("ZREMRANGEBYSCORE", key, "-inf", window_start)

local current = tonumber(redis.call("ZCARD", key))
if current < limit then
    redis.call("ZADD", key, now_ms, member)
    redis.call("PEXPIRE", key, window_ms)
    local remaining = limit - current - 1
    local oldest = redis.call("ZRANGE", key, 0, 0, "WITHSCORES")
    local oldest_ms = tonumber(oldest[2]) or now_ms
    local reset_ms = oldest_ms + window_ms
    return {1, remaining, math.ceil(reset_ms / 1000), 0}
else
    local oldest = redis.call("ZRANGE", key, 0, 0, "WITHSCORES")
    local oldest_ms = tonumber(oldest[2]) or now_ms
    local reset_ms = oldest_ms + window_ms
    local retry_after = math.max(1, math.ceil((reset_ms - now_ms) / 1000))
    redis.call("PEXPIRE", key, window_ms)
    return {0, 0, math.ceil(reset_ms / 1000), retry_after}
end
"""


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    """Outcome of a single sliding-window rate-limit check."""

    allowed: bool
    limit: int
    remaining: int
    reset_epoch: int
    retry_after_seconds: int = 0
    degraded: bool = False

    def to_headers(self) -> dict[str, str]:
        """Serialize standard ``X-RateLimit-*`` response headers."""
        return {
            "X-RateLimit-Limit": str(self.limit),
            "X-RateLimit-Remaining": str(max(0, self.remaining)),
            "X-RateLimit-Reset": str(self.reset_epoch),
        }


def extract_client_ip(request: Request, *, trust_proxy_headers: bool) -> str:
    """Resolve client IP safely without trusting spoofable headers by default."""
    if trust_proxy_headers:
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            candidate = xff.split(",", maxsplit=1)[0].strip()
            try:
                return str(ipaddress.ip_address(candidate))
            except ValueError:
                pass
        real_ip = request.headers.get("x-real-ip", "").strip()
        if real_ip:
            try:
                return str(ipaddress.ip_address(real_ip))
            except ValueError:
                pass

    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _resolve_optional_redis(request: Request) -> Redis | None:
    override = request.app.dependency_overrides.get(get_redis_client)
    if override is not None:
        return cast(Redis | None, override())
    return cast(Redis | None, getattr(request.app.state, "redis", None))


async def evaluate_sliding_window(
    redis: Redis | None,
    *,
    key: str,
    limit: int,
    window_seconds: int,
    now_ms: int | None = None,
) -> RateLimitResult:
    """Atomically evaluate sliding-window ZSET rate limit in Redis, failing open on errors."""
    current_ms = now_ms if now_ms is not None else int(time.time() * 1000)
    window_ms = max(1, window_seconds) * 1000
    fallback_reset = (current_ms + window_ms + 999) // 1000

    if redis is None:
        logger.warning("Redis client absent in rate limiter; failing open for key=%s", key)
        return RateLimitResult(
            allowed=True,
            limit=limit,
            remaining=limit,
            reset_epoch=fallback_reset,
            degraded=True,
        )

    member = f"{current_ms}:{uuid4().hex}"
    try:
        script = redis.register_script(_SLIDING_WINDOW_LUA)
        raw_res: Any = await script(
            keys=[key],
            args=[str(current_ms), str(window_ms), str(limit), member],
        )
        allowed = int(raw_res[0]) == 1
        remaining = max(0, int(raw_res[1]))
        reset_epoch = int(raw_res[2])
        retry_after = max(0, int(raw_res[3]))
        return RateLimitResult(
            allowed=allowed,
            limit=limit,
            remaining=remaining,
            reset_epoch=reset_epoch,
            retry_after_seconds=retry_after,
            degraded=False,
        )
    except (RedisError, OSError, TypeError, ValueError) as exc:
        logger.warning(
            "Redis rate limiter error on key=%s; failing open cleanly: %s",
            key,
            exc,
        )
        return RateLimitResult(
            allowed=True,
            limit=limit,
            remaining=limit,
            reset_epoch=fallback_reset,
            degraded=True,
        )


async def _enforce_tier(
    request: Request,
    *,
    settings: Settings,
    tier: str,
    subject: str,
    limit: int,
) -> None:
    if not settings.rate_limit_enabled:
        return

    redis = _resolve_optional_redis(request)
    key = f"taravya:rl:v1:{tier}:{subject}"
    result = await evaluate_sliding_window(
        redis,
        key=key,
        limit=limit,
        window_seconds=settings.rate_limit_window_seconds,
    )
    if result.degraded and settings.env in {"production", "staging"} and tier in {"auth", "write"}:
        raise ExternalServiceError(
            "Request protection is temporarily unavailable. Please try again shortly.",
            code="RATE_LIMIT_UNAVAILABLE",
            status_code=503,
            is_transient=True,
        )
    headers = result.to_headers()
    request.state.rate_limit_headers = headers

    if not result.allowed:
        raise RateLimitExceededError(
            f"Rate limit exceeded for '{tier}' tier ({limit} requests per "
            f"{settings.rate_limit_window_seconds}s).",
            retry_after_seconds=result.retry_after_seconds,
            rate_limit_headers=headers,
            details={
                "tier": tier,
                "limit": limit,
                "window_seconds": settings.rate_limit_window_seconds,
            },
        )


async def enforce_auth_rate_limit(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> None:
    """Enforce strict IP-based sliding-window limit on unauthenticated auth endpoints."""
    client_ip = extract_client_ip(
        request,
        trust_proxy_headers=settings.trust_proxy_headers,
    )
    await _enforce_tier(
        request,
        settings=settings,
        tier="auth",
        subject=f"ip:{client_ip}",
        limit=settings.rate_limit_auth_requests,
    )


async def enforce_write_rate_limit(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> None:
    """Enforce per-user sliding-window limit on mutating/chart-compute endpoints."""
    await _enforce_tier(
        request,
        settings=settings,
        tier="write",
        subject=f"u:{current_user.id}",
        limit=settings.rate_limit_write_requests,
    )


async def enforce_read_rate_limit(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> None:
    """Enforce generous per-user sliding-window limit on authenticated GET endpoints."""
    await _enforce_tier(
        request,
        settings=settings,
        tier="read",
        subject=f"u:{current_user.id}",
        limit=settings.rate_limit_read_requests,
    )
