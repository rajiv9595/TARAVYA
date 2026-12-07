"""Pydantic v2 request and response schemas for Geoapify location autocomplete."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LocationAutocompleteRequest(BaseModel):
    """Client autocomplete query forwarded to Geoapify Address Autocomplete."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, max_length=120)
    limit: int = Field(default=8, ge=1, le=10)
    language_code: str = Field(default="en", min_length=2, max_length=16)
    country_code: str | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        pattern=r"^[A-Za-z]{2}$",
    )

    @field_validator("query")
    @classmethod
    def _validate_trimmed_query(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 2:
            raise ValueError("query must contain at least 2 non-whitespace characters")
        return stripped

    @field_validator("language_code")
    @classmethod
    def _normalize_language_code(cls, value: str) -> str:
        stripped = value.strip().lower()
        if len(stripped) < 2:
            raise ValueError("language_code must be at least 2 characters")
        return stripped

    @field_validator("country_code")
    @classmethod
    def _normalize_country_code(cls, value: str | None) -> str | None:
        return value.upper() if value is not None else None


class LocationSuggestion(BaseModel):
    """Normalized location prediction with embedded WGS84 coordinates and IANA timezone."""

    model_config = ConfigDict(extra="forbid")

    place_id: str
    main_text: str
    secondary_text: str
    place_name: str
    formatted_address: str
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    iana_timezone: str
    timezone_fallback_warning: bool = False
    result_type: str | None = None


class LocationAutocompleteResponse(BaseModel):
    """Autocomplete prediction list envelope backed by Redis L1 caching."""

    model_config = ConfigDict(extra="forbid")

    suggestions: list[LocationSuggestion]
    cache_status: Literal["redis_hit", "computed"] = "computed"
