"""Pydantic v2 request and response schemas for Kundli PDF report jobs."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.api.schemas.charts import VedicChartRequest


class KundliReportRequest(VedicChartRequest):
    """Request schema for asynchronous Kundli PDF report generation."""


class JobAcceptedResponse(BaseModel):
    """HTTP 202 response returned when a background report job is enqueued or replayed."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    job_type: str
    status: str
    profile_id: UUID | None
    correlation_id: str | None = None
    status_url: str
    download_url: str
    created_at: datetime


class JobStatusResponse(BaseModel):
    """Polling status response for ``GET /api/v1/jobs/{job_id}``."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    job_type: str
    status: str
    profile_id: UUID | None
    correlation_id: str | None = None
    attempts: int = Field(ge=0)
    max_attempts: int = Field(ge=1)
    result_metadata: dict[str, Any] | None = None
    error_message: str | None = None
    download_url: str | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
