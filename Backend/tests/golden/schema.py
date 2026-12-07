"""Strict JSON fixture schema for TARAVYA Golden Test charts.

Fixtures must be backed by verified reference software (e.g., Jagannatha Hora)
and MUST NOT contain fabricated or estimated coordinates.
"""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from src.astro_engine.core.timezone import DstAmbiguityPolicy
from src.astro_engine.core.types import Ayanamsa, HouseSystem, NodeType, PlanetBody


class GoldenBirthInput(BaseModel):
    """Raw birth event input for a golden reference chart."""

    model_config = ConfigDict(extra="forbid")

    local_date: date
    local_time: time
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    elevation_m: float = Field(default=0.0, ge=-500.0, le=10000.0)
    iana_timezone: str | None = Field(default=None, min_length=1)
    dst_ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE


class GoldenCalculationConfig(BaseModel):
    """Explicit calculation parameters matching the reference software configuration."""

    model_config = ConfigDict(extra="forbid")

    ayanamsa: Ayanamsa
    house_system: HouseSystem
    node_type: NodeType


class GoldenToleranceConfig(BaseModel):
    """Maximum allowed circular angular drift in arc-seconds."""

    model_config = ConfigDict(extra="forbid")

    planet_longitude_arcsec: float = Field(default=1.0, gt=0.0, le=60.0)
    house_cusp_arcsec: float = Field(default=1.0, gt=0.0, le=60.0)
    ayanamsa_arcsec: float = Field(default=0.5, gt=0.0, le=60.0)
    jd_ut_tolerance_days: float = Field(default=1e-7, gt=0.0, le=1e-4)


class GoldenExpectedOutputs(BaseModel):
    """Reference outputs exported from trusted astrological software."""

    model_config = ConfigDict(extra="forbid")

    utc_datetime: datetime | None = None
    jd_ut: float | None = None
    ayanamsa_deg: float | None = Field(default=None, ge=0.0, lt=360.0)
    ascendant_deg: float | None = Field(default=None, ge=0.0, lt=360.0)
    midheaven_deg: float | None = Field(default=None, ge=0.0, lt=360.0)
    house_cusps_deg: tuple[float, ...] | None = None
    planets_deg: dict[PlanetBody, float] = Field(min_length=1)
    retrograde_planets: list[PlanetBody] | None = None

    @model_validator(mode="after")
    def _validate_angles(self) -> GoldenExpectedOutputs:
        if self.house_cusps_deg is not None:
            if len(self.house_cusps_deg) != 12:
                raise ValueError("house_cusps_deg must contain exactly 12 cusps")
            for idx, cusp in enumerate(self.house_cusps_deg, start=1):
                if not (0.0 <= cusp < 360.0):
                    raise ValueError(f"house cusp {idx} out of [0, 360): {cusp}")
        for body, lon in self.planets_deg.items():
            if not (0.0 <= lon < 360.0):
                raise ValueError(f"planet {body.value} longitude out of [0, 360): {lon}")
        return self


class GoldenChartFixture(BaseModel):
    """Top-level schema for ``tests/golden/fixtures/*.json`` files."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0"]
    fixture_id: str = Field(min_length=1, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    description: str = Field(min_length=5)
    source_reference: str = Field(min_length=3)
    birth: GoldenBirthInput
    config: GoldenCalculationConfig
    tolerances: GoldenToleranceConfig = Field(default_factory=GoldenToleranceConfig)
    expected: GoldenExpectedOutputs
