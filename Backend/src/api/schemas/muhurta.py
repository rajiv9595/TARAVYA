"""Pydantic v2 request and response schemas for Muhurta Shastra search & Patrika PDF APIs."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.astro_engine.core.types import Ayanamsa
from src.astro_engine.muhurta.engine import MAX_SEARCH_DAYS
from src.astro_engine.muhurta.events import (
    DoorFacingDirection,
    HouseEntryType,
    MethodologyId,
    MuhurtaDateVerdict,
    MuhurtaEventType,
    MuhurtaSearchMode,
    MuhurtaStrictnessMode,
)

PatrikaScript = Literal["en", "te", "hi", "sa"]
PatrikaChartStyle = Literal["north", "south"]


class MuhurtaSearchRequest(BaseModel):
    """Authenticated Sumuhurtam 6-layer electional search request."""

    model_config = ConfigDict(extra="forbid")

    event_type: MuhurtaEventType
    from_date: date
    to_date: date
    profile_id: UUID | None = None
    secondary_profile_id: UUID | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    iana_timezone: str | None = Field(default=None, min_length=1, max_length=64)
    location_name: str | None = Field(default=None, max_length=120)
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI
    daytime_only: bool = False
    min_window_minutes: int = Field(default=10, ge=1, le=240)
    include_caution_windows: bool = True
    include_rejected_windows: bool = False
    primary_partner_role: Literal["bride", "groom"] = "bride"
    strictness_mode: MuhurtaStrictnessMode = "standard"
    methodology_id: MethodologyId = "telugu_amanta_purohita_v1"
    house_entry_type: HouseEntryType = "nutan"
    door_facing: DoorFacingDirection | None = None
    mode: MuhurtaSearchMode = "find_best"

    @model_validator(mode="after")
    def _validate_request(self) -> MuhurtaSearchRequest:
        if self.from_date > self.to_date:
            raise ValueError("from_date must be <= to_date")
        if self.mode == "check_date" and self.from_date != self.to_date:
            raise ValueError("check_date mode requires from_date == to_date")
        total_days = (self.to_date - self.from_date).days + 1
        if total_days > MAX_SEARCH_DAYS:
            raise ValueError(f"Muhurta search range cannot exceed {MAX_SEARCH_DAYS} days")
        if not self.ayanamsa.is_sidereal:
            raise ValueError("Muhurta calculation requires a sidereal ayanamsa")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both latitude and longitude together, or omit both")
        if self.profile_id is None and self.latitude is None:
            raise ValueError("Provide either profile_id or explicit latitude/longitude")
        if self.secondary_profile_id is not None and self.profile_id is None:
            raise ValueError("Provide primary profile_id when specifying secondary_profile_id")
        if (
            self.profile_id is not None
            and self.secondary_profile_id is not None
            and self.profile_id == self.secondary_profile_id
        ):
            raise ValueError("primary profile_id and secondary_profile_id must be distinct")
        return self


class PatrikaPdfRequest(BaseModel):
    """Request to render a ceremonial Turmeric-Cornered Sumuhurtam Patrika PDF."""

    model_config = ConfigDict(extra="forbid")

    event_type: MuhurtaEventType
    start_utc: datetime
    end_utc: datetime
    profile_id: UUID | None = None
    secondary_profile_id: UUID | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    iana_timezone: str | None = Field(default=None, min_length=1, max_length=64)
    location_name: str | None = Field(default=None, max_length=120)
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI
    script: PatrikaScript = "en"
    chart_style: PatrikaChartStyle = "south"
    primary_partner_role: Literal["bride", "groom"] = "bride"
    strictness_mode: MuhurtaStrictnessMode = "standard"
    methodology_id: MethodologyId = "telugu_amanta_purohita_v1"
    house_entry_type: HouseEntryType = "nutan"
    door_facing: DoorFacingDirection | None = None

    @model_validator(mode="after")
    def _validate_patrika(self) -> PatrikaPdfRequest:
        if self.start_utc.tzinfo is None or self.end_utc.tzinfo is None:
            raise ValueError("start_utc and end_utc must be timezone-aware ISO-8601 timestamps")
        if self.end_utc <= self.start_utc:
            raise ValueError("end_utc must be strictly after start_utc")
        if (self.end_utc - self.start_utc).total_seconds() > 86400:
            raise ValueError("Patrika window span cannot exceed 24 hours")
        if not self.ayanamsa.is_sidereal:
            raise ValueError("Patrika PDF requires a sidereal ayanamsa")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both latitude and longitude together, or omit both")
        if self.profile_id is None and self.latitude is None:
            raise ValueError("Provide either profile_id or explicit latitude/longitude")
        if self.secondary_profile_id is not None and self.profile_id is None:
            raise ValueError("Provide primary profile_id when specifying secondary_profile_id")
        if (
            self.profile_id is not None
            and self.secondary_profile_id is not None
            and self.profile_id == self.secondary_profile_id
        ):
            raise ValueError("primary profile_id and secondary_profile_id must be distinct")
        return self


class MuhurtaDateRangeSchema(BaseModel):
    """Normalized search window date range metadata."""

    model_config = ConfigDict(extra="forbid")

    from_date: date
    to_date: date
    total_days: int


class MuhurtaLocationSchema(BaseModel):
    """Resolved search location & timezone coordinates."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    latitude: float
    longitude: float
    iana_timezone: str


class MuhurtaNativeSummarySchema(BaseModel):
    """Compact natal compatibility identity attached to search response."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID
    name: str
    janma_rashi: str
    janma_nakshatra: str


class MuhurtaSearchResponse(BaseModel):
    """Structured Sumuhurtam search response envelope (``ENGINE_VERSION`` 1.8.0+)."""

    model_config = ConfigDict(extra="forbid")

    engine_version: str
    cache_status: Literal["redis_hit", "computed"]
    etag: str
    computed_at: datetime
    event_type: MuhurtaEventType
    event_title: str
    sanskrit_name: str
    mode: MuhurtaSearchMode = "find_best"
    date_verdict: MuhurtaDateVerdict | None = None
    avoid_reasons_plain: list[str] = Field(default_factory=list)
    nearest_good_window: dict[str, Any] | None = None
    curated_windows: list[dict[str, Any]] = Field(default_factory=list)
    strictness_mode: MuhurtaStrictnessMode = "standard"
    methodology_id: MethodologyId = "telugu_amanta_purohita_v1"
    methodology_version: str = "1.0.0"
    calendar_system: str = "amanta"
    methodology_stamp: dict[str, Any] | None = None
    house_entry_type: HouseEntryType = "nutan"
    door_facing: DoorFacingDirection | None = None
    date_range: MuhurtaDateRangeSchema
    location: MuhurtaLocationSchema
    primary_profile: MuhurtaNativeSummarySchema | None = None
    secondary_profile: MuhurtaNativeSummarySchema | None = None
    summary: dict[str, Any]
    daily_overview: list[dict[str, Any]]
    windows: list[dict[str, Any]]
