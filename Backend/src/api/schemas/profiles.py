"""Pydantic v2 request and response schemas for ``/api/v1/profiles``."""

from __future__ import annotations

from datetime import date, datetime, time
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.astro_engine.core.timezone import DstAmbiguityPolicy


class ProfileCreateRequest(BaseModel):
    """Input schema for creating an immutable birth profile."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    birth_date: date
    birth_time: time
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    iana_timezone: str | None = Field(default=None, min_length=1, max_length=64)
    dst_ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE
    place_name: str | None = Field(default=None, max_length=255)
    user_id: UUID | None = None

    @field_validator("name")
    @classmethod
    def _validate_name_non_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name must not be blank")
        return stripped

    @field_validator("birth_time")
    @classmethod
    def _validate_naive_local_time(cls, value: time) -> time:
        if value.tzinfo is not None:
            raise ValueError("birth_time must be timezone-naive wall-clock local time")
        return value


class ProfileResponse(BaseModel):
    """Serialized immutable BirthProfile representation."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    user_id: UUID | None
    name: str
    birth_date: date
    birth_time: time
    latitude: float
    longitude: float
    iana_timezone: str
    dst_ambiguity_policy: str
    place_name: str | None
    created_at: datetime


class PaginatedProfilesResponse(BaseModel):
    """Paginated BirthProfile listing."""

    model_config = ConfigDict(extra="forbid")

    items: list[ProfileResponse]
    total: int
    limit: int
    offset: int
