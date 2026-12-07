"""Correlation ID and structured JSON access-logging middleware."""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Awaitable, Callable
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from src.core.logging import correlation_context

logger = logging.getLogger("taravya.http")

_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,128}$")


def _extract_correlation_id(request: Request) -> str:
    candidate = request.headers.get("x-request-id", "").strip()
    if candidate and _SAFE_REQUEST_ID_RE.match(candidate):
        return candidate
    return uuid4().hex


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Bind ``X-Request-ID`` into ``contextvars`` logging and emit timing logs."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = _extract_correlation_id(request)
        start = time.perf_counter()

        with correlation_context(request_id) as cid:
            response = await call_next(request)
            rl_headers = getattr(request.state, "rate_limit_headers", None)
            if isinstance(rl_headers, dict):
                for header_name, header_val in rl_headers.items():
                    response.headers.setdefault(str(header_name), str(header_val))
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            response.headers["X-Request-ID"] = cid
            logger.info(
                "%s %s -> %d (%.2f ms)",
                request.method,
                request.url.path,
                response.status_code,
                duration_ms,
                extra={
                    "http_method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
            return response
