"""Pydantic v2 schemas for inbound webhook acknowledgments."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class MetaWebhookAckResponse(BaseModel):
    """Structured acknowledgment returned by ``POST /api/v1/webhooks/meta``."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["accepted"] = "accepted"
    provider: Literal["meta"] = "meta"
    received_count: int = Field(ge=1)
    duplicate_count: int = Field(ge=0)
    enqueued_count: int = Field(ge=0)
    event_ids: list[str]
