"""Pydantic v2 request schemas for Gochar Transits snapshot & ingress event APIs."""

from __future__ import annotations

from datetime import date, time
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.astro_engine.core.timezone import DstAmbiguityPolicy
from src.astro_engine.core.types import Ayanamsa, NodeType, PlanetBody
from src.astro_engine.transits.events import MAX_TRANSIT_EVENTS_SPAN_DAYS
from src.astro_engine.vedic.constants import VEDIC_NINE_PLANETS


class TransitSnapshotRequest(BaseModel):
    """Profile-scoped Gochar snapshot request with optional target moment & location overrides."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID
    transit_date: date | None = None
    transit_time: time | None = None
    iana_timezone: str | None = Field(default=None, min_length=1, max_length=64)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    dst_ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI
    node_type: NodeType = NodeType.MEAN
    include_western_aspects: bool = True

    @field_validator("transit_time")
    @classmethod
    def _validate_naive_transit_time(cls, value: time | None) -> time | None:
        if value is not None and value.tzinfo is not None:
            raise ValueError("transit_time must be timezone-naive local time")
        return value

    @model_validator(mode="after")
    def _validate_location_and_moment_pairs(self) -> TransitSnapshotRequest:
        if self.transit_time is not None and self.transit_date is None:
            raise ValueError("Provide transit_date when specifying transit_time")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both latitude and longitude together, or omit both")
        return self


class TransitEventsRequest(BaseModel):
    """Universal ephemeris Rashi/Nakshatra ingress & Retrograde station search request."""

    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI
    node_type: NodeType = NodeType.MEAN
    bodies: list[PlanetBody] = Field(
        default_factory=lambda: list(VEDIC_NINE_PLANETS),
        min_length=1,
        max_length=13,
    )
    include_rashi_ingress: bool = True
    include_nakshatra_ingress: bool = True
    include_retrograde_stations: bool = True

    @field_validator("bodies")
    @classmethod
    def _dedupe_bodies(cls, value: list[PlanetBody]) -> list[PlanetBody]:
        seen: set[PlanetBody] = set()
        out: list[PlanetBody] = []
        for item in value:
            if item not in seen:
                seen.add(item)
                out.append(item)
        return out

    @model_validator(mode="after")
    def _validate_date_span(self) -> TransitEventsRequest:
        if self.end_date <= self.start_date:
            raise ValueError("end_date must be strictly after start_date")
        if (self.end_date - self.start_date).days > MAX_TRANSIT_EVENTS_SPAN_DAYS:
            raise ValueError(
                f"Transit event window cannot exceed {MAX_TRANSIT_EVENTS_SPAN_DAYS} days"
            )
        return self
