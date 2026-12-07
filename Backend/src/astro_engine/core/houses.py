"""House cusps and ascendant/MC calculation entry points."""

from __future__ import annotations

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.types import (
    Ayanamsa,
    GeoLocation,
    HouseCuspsResult,
    HouseSystem,
)

__all__ = ["calculate_houses"]


def calculate_houses(
    jd_ut: float,
    location: GeoLocation,
    *,
    house_system: HouseSystem,
    ayanamsa: Ayanamsa,
    engine: EphemerisEngine,
) -> HouseCuspsResult:
    """Calculate normalized house cusps and angles for explicit house/ayanamsa settings."""
    return engine.calculate_houses_ut(
        jd_ut,
        location,
        house_system=house_system,
        ayanamsa=ayanamsa,
    )
