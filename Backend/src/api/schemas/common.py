"""Common API envelope, health, and pagination Pydantic schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class ErrorDetail(BaseModel):
    """Structured error body returned by all exception handlers."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    details: dict[str, Any] = {}
    correlation_id: str | None = None


class ErrorEnvelope(BaseModel):
    """Top-level error response envelope."""

    model_config = ConfigDict(extra="forbid")

    error: ErrorDetail


class DependencyHealth(BaseModel):
    """Health status for an individual backing service."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["up", "down"]
    detail: str | None = None


class HealthLiveResponse(BaseModel):
    """Process liveness response."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"]
    service: str
    engine_version: str
    min_mobile_version: str = "1.0.0"


class HealthReadyResponse(BaseModel):
    """Readiness probe reporting PostgreSQL, Redis, and Swiss Ephemeris status."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ready", "degraded"]
    engine_version: str
    min_mobile_version: str = "1.0.0"
    dependencies: dict[str, DependencyHealth]


class WorkerHealthResponse(BaseModel):
    """Safe worker heartbeat response with no infrastructure details."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["up", "down"]
    engine_version: str
