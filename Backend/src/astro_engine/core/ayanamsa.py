"""Ayanamsa calculation entry points."""

from __future__ import annotations

from src.astro_engine.core.ephemeris import EphemerisEngine, get_swisseph_sidm
from src.astro_engine.core.types import Ayanamsa

__all__ = ["calculate_ayanamsa_ut", "get_swisseph_sidm"]


def calculate_ayanamsa_ut(
    jd_ut: float,
    *,
    ayanamsa: Ayanamsa,
    engine: EphemerisEngine,
) -> float:
    """Compute exact sidereal ayanamsa offset in degrees at ``jd_ut``."""
    return engine.calculate_ayanamsa_ut(jd_ut, ayanamsa=ayanamsa)
