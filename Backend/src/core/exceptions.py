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
