"""Global exception-to-HTTP mapping returning structured JSON error envelopes."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request

from src.api.schemas.common import ErrorDetail, ErrorEnvelope
from src.astro_engine.core.exceptions import (
    AmbiguousLocalTimeError,
    AstroEngineError,
    CircumpolarSunError,
    EphemerisCalculationError,
    EphemerisFallbackError,
    EphemerisFileError,
    EphemerisRangeError,
    HouseCalculationError,
    InvalidAstroConfigError,
    NonExistentLocalTimeError,
    TimezoneResolutionError,
)
from src.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    CacheConnectionError,
    ConflictError,
    DatabaseConnectionError,
    ExternalServiceError,
    IdempotencyInProgressError,
    NotFoundError,
    RateLimitExceededError,
    TaravyaError,
    ValidationDomainError,
    WebhookAuthError,
)
from src.core.logging import get_correlation_id

logger = logging.getLogger("taravya.errors")


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    envelope = ErrorEnvelope(
        error=ErrorDetail(
            code=code,
            message=message,
            details=details or {},
            correlation_id=get_correlation_id(),
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=envelope.model_dump(mode="json"),
        headers=headers,
    )


async def handle_astro_engine_error(_request: Request, exc: Exception) -> JSONResponse:
    """Map pure ``AstroEngineError`` domain exceptions to explicit HTTP statuses."""
    if isinstance(exc, AmbiguousLocalTimeError):
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="AMBIGUOUS_LOCAL_TIME",
            message=str(exc),
        )
    if isinstance(exc, NonExistentLocalTimeError):
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="NON_EXISTENT_LOCAL_TIME",
            message=str(exc),
        )
    if isinstance(exc, TimezoneResolutionError):
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="TIMEZONE_RESOLUTION_FAILED",
            message=str(exc),
        )
    if isinstance(exc, HouseCalculationError):
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="HOUSE_CALCULATION_ERROR",
            message=str(exc),
        )
    if isinstance(exc, CircumpolarSunError):
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="CIRCUMPOLAR_SUN_ERROR",
            message=str(exc),
        )
    if isinstance(exc, EphemerisRangeError):
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="EPHEMERIS_RANGE_ERROR",
            message=str(exc),
        )
    if isinstance(exc, InvalidAstroConfigError):
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="INVALID_ASTRO_CONFIG",
            message=str(exc),
        )
    if isinstance(exc, EphemerisFileError | EphemerisFallbackError | EphemerisCalculationError):
        logger.error("Ephemeris failure: %s", exc)
        return _error_response(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="EPHEMERIS_UNAVAILABLE",
            message="Astronomical ephemeris service error.",
        )
    return _error_response(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        code="ASTRO_ENGINE_ERROR",
        message=str(exc),
    )


async def handle_taravya_error(_request: Request, exc: Exception) -> JSONResponse:
    """Map infrastructure and service ``TaravyaError`` subclasses to HTTP statuses."""
    if not isinstance(exc, TaravyaError):
        return await handle_unexpected_error(_request, exc)

    if isinstance(exc, NotFoundError):
        return _error_response(
            status_code=status.HTTP_404_NOT_FOUND,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )
    if isinstance(exc, IdempotencyInProgressError):
        return _error_response(
            status_code=status.HTTP_409_CONFLICT,
            code=exc.code,
            message=exc.message,
            details=exc.details,
            headers={"Retry-After": "1"},
        )
    if isinstance(exc, ConflictError):
        return _error_response(
            status_code=status.HTTP_409_CONFLICT,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )
    if isinstance(exc, ValidationDomainError):
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )
    if isinstance(exc, AuthenticationError):
        return _error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
            headers=exc.headers,
        )
    if isinstance(exc, AuthorizationError):
        return _error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )
    if isinstance(exc, RateLimitExceededError):
        return _error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
            headers=exc.headers,
        )
    if isinstance(exc, WebhookAuthError):
        return _error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )
    if isinstance(exc, ExternalServiceError):
        return _error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )
    if isinstance(exc, DatabaseConnectionError | CacheConnectionError):
        return _error_response(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )
    return _error_response(
        status_code=status.HTTP_400_BAD_REQUEST,
        code=exc.code,
        message=exc.message,
        details=exc.details,
    )


async def handle_validation_error(_request: Request, exc: Exception) -> JSONResponse:
    """Normalize FastAPI request validation errors into ``ErrorEnvelope``."""
    raw_errors = list(exc.errors()) if isinstance(exc, RequestValidationError) else []
    sanitized_errors = jsonable_encoder(raw_errors, custom_encoder={BaseException: str})
    return _error_response(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        code="REQUEST_VALIDATION_ERROR",
        message="Request validation failed.",
        details={"errors": sanitized_errors},
    )


async def handle_http_exception(_request: Request, exc: Exception) -> JSONResponse:
    """Normalize Starlette/FastAPI HTTP exceptions into ``ErrorEnvelope``."""
    if isinstance(exc, StarletteHTTPException):
        return _error_response(
            status_code=exc.status_code,
            code=f"HTTP_{exc.status_code}",
            message=str(exc.detail),
            headers=dict(exc.headers) if exc.headers else None,
        )
    return await handle_unexpected_error(_request, exc)


async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
    """Catch-all handler ensuring internal tracebacks never leak to API clients."""
    logger.exception("Unhandled application error: %s", exc)
    return _error_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="INTERNAL_SERVER_ERROR",
        message="An unexpected internal error occurred.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register all global FastAPI exception handlers."""
    app.add_exception_handler(AstroEngineError, handle_astro_engine_error)
    app.add_exception_handler(TaravyaError, handle_taravya_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
    app.add_exception_handler(Exception, handle_unexpected_error)
