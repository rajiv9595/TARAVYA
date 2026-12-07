"""Typed infrastructure and application domain exceptions."""

from __future__ import annotations

from typing import Any


class TaravyaError(Exception):
    """Base structured exception for TARAVYA backend layers."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "TARAVYA_ERROR",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}


class ConfigurationError(TaravyaError):
    """Raised on invalid or missing runtime configuration."""


class DatabaseConnectionError(TaravyaError):
    """Raised when PostgreSQL connectivity or query execution fails."""


class CacheConnectionError(TaravyaError):
    """Raised when Redis connectivity or cache operations fail."""


class SecurityError(TaravyaError):
    """Raised on signature verification or cryptographic validation failures."""


class AuthenticationError(SecurityError):
    """Raised when Bearer JWT authentication or refresh token validation fails (HTTP 401)."""

    def __init__(
        self,
        message: str = "Authentication credentials were invalid or missing.",
        *,
        code: str = "AUTHENTICATION_FAILED",
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message, code=code, details=details)
        self.status_code = 401
        self.headers = headers if headers is not None else {"WWW-Authenticate": "Bearer"}


class AuthorizationError(SecurityError):
    """Raised when an authenticated principal lacks permissions for an operation (HTTP 403)."""

    def __init__(
        self,
        message: str = "You do not have permission to perform this action.",
        *,
        code: str = "FORBIDDEN",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, details=details)
        self.status_code = 403


class RateLimitExceededError(TaravyaError):
    """Raised when Redis sliding-window rate limits are exhausted (HTTP 429)."""

    def __init__(
        self,
        message: str = "Too many requests; please retry after the rate-limit window resets.",
        *,
        code: str = "RATE_LIMIT_EXCEEDED",
        retry_after_seconds: int = 1,
        rate_limit_headers: dict[str, str] | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, details=details)
        self.status_code = 429
        self.retry_after_seconds = max(1, int(retry_after_seconds))
        headers = dict(rate_limit_headers or {})
        headers["Retry-After"] = str(self.retry_after_seconds)
        self.headers = headers


class NotFoundError(TaravyaError):
    """Raised when a requested database entity does not exist."""


class ConflictError(TaravyaError):
    """Raised on state conflict, optimistic locking, or immutability violations."""


class ImmutableRecordError(ConflictError):
    """Raised when attempting to mutate an immutable record such as a birth profile."""


class IdempotencyConflictError(ConflictError):
    """Raised when an Idempotency-Key is reused with a different request payload."""


class IdempotencyInProgressError(ConflictError):
    """Raised when a matching in-flight idempotent request has not yet completed."""


class ValidationDomainError(TaravyaError):
    """Raised when a domain input fails business/timezone/coordinate validation."""


class ArtifactNotFoundError(NotFoundError):
    """Raised when a generated report artifact does not exist in storage."""


class JobNotReadyError(ConflictError):
    """Raised when attempting to download an incomplete background job artifact."""


class WebhookAuthError(SecurityError):
    """Raised on missing, malformed, or invalid webhook signatures/tokens."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 401,
        code: str = "WEBHOOK_AUTH_FAILED",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, details=details)
        self.status_code = status_code


class ExternalServiceError(TaravyaError):
    """Raised when an external API request (e.g., Meta Graph API) fails."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "EXTERNAL_SERVICE_ERROR",
        status_code: int = 502,
        is_transient: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, details=details)
        self.status_code = status_code
        self.is_transient = is_transient


class CircuitBreakerOpenError(ExternalServiceError):
    """Raised immediately when a downstream dependency circuit breaker is OPEN."""

    def __init__(
        self,
        message: str = "Downstream service circuit breaker is OPEN",
        *,
        code: str = "CIRCUIT_BREAKER_OPEN",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            code=code,
            status_code=503,
            is_transient=True,
            details=details,
        )
