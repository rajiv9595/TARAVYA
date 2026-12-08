"""Pydantic v2 request schemas for AI-Readiness endpoints (Varshaphal, Prashna, Doshas)."""

from __future__ import annotations

from datetime import date, time
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.astro_engine.core.timezone import DstAmbiguityPolicy
from src.astro_engine.core.types import Ayanamsa, NodeType
from src.astro_engine.vedic.config import NodeDignityRule


class VarshaphalRequest(BaseModel):
    """Tajika Annual Solar Return request anchored to an owned BirthProfile."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID
    varsha_year: int = Field(ge=1800, le=2399)
    varsha_latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    varsha_longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    iana_timezone: str | None = Field(default=None, min_length=1, max_length=64)
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI
    node_type: NodeType = NodeType.MEAN

    @model_validator(mode="after")
    def _validate_location_pair(self) -> VarshaphalRequest:
        if (self.varsha_latitude is None) != (self.varsha_longitude is None):
            raise ValueError(
                "Provide both varsha_latitude and varsha_longitude together, or omit both"
            )
        return self


class PrashnaRequest(BaseModel):
    """Prashna (Vedic Horary + optional KP 1-249 Horary) query request."""

    model_config = ConfigDict(extra="forbid")

    local_date: date | None = None
    local_time: time | None = None
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    iana_timezone: str | None = Field(default=None, min_length=1, max_length=64)
    dst_ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE
    ayanamsa: Ayanamsa = Ayanamsa.KRISHNAMURTI
    node_type: NodeType = NodeType.MEAN
    kp_horary_number: int | None = Field(default=None, ge=1, le=249)

    @field_validator("local_time")
    @classmethod
    def _validate_naive_local_time(cls, value: time | None) -> time | None:
        if value is not None and value.tzinfo is not None:
            raise ValueError("local_time must be timezone-naive wall-clock local time")
        return value

    @model_validator(mode="after")
    def _validate_moment_pair(self) -> PrashnaRequest:
        if self.local_time is not None and self.local_date is None:
            raise ValueError("Provide local_date when specifying local_time")
        return self


class DoshasAndRemediesRequest(BaseModel):
    """Profile-scoped Dosha Detector, Special Points & Safe Remedy Matrix request."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI
    node_type: NodeType = NodeType.MEAN
    node_dignity_rule: NodeDignityRule = NodeDignityRule.TAURUS_SCORPIO_EXALTATION
