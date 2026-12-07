"""KP Ruling Planets (Day Lord + Moon/Lagna Sign, Star, Sub lords)."""

from __future__ import annotations

from dataclasses import dataclass

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.types import (
    Ayanamsa,
    GeoLocation,
    NodeType,
    PlanetBody,
    SunriseConvention,
)
from src.astro_engine.kp.cusps import KPCuspInfo, KPPlanetPlacement
from src.astro_engine.kp.sublords import KPLordHierarchy
from src.astro_engine.vedic.panchang import Vara, calculate_panchang


@dataclass(frozen=True, slots=True)
class KPRulingPlanets:
    """KP Ruling Planets at the moment of birth or horary judgment."""

    vara: Vara
    day_lord: PlanetBody
    lagna_lords: KPLordHierarchy
    moon_lords: KPLordHierarchy
    ordered_ruling_planets: tuple[PlanetBody, ...]


def calculate_kp_ruling_planets(
    jd_ut: float,
    location: GeoLocation,
    *,
    iana_timezone: str,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    sunrise_convention: SunriseConvention,
    cusp_1: KPCuspInfo,
    moon_placement: KPPlanetPlacement,
    engine: EphemerisEngine,
) -> KPRulingPlanets:
    """Compute sunrise-anchored Day Lord and Lagna/Moon Sign, Star, and Sub lords."""
    panchang = calculate_panchang(
        jd_ut,
        location,
        iana_timezone=iana_timezone,
        ayanamsa=ayanamsa,
        node_type=node_type,
        sunrise_convention=sunrise_convention,
        engine=engine,
    )
    lagna_lords = cusp_1.lords
    moon_lords = moon_placement.lords

    # Standard KP Ruling Planet order: Lagna (Sub, Star, Sign), Moon (Sub, Star, Sign), Day Lord.
    raw_sequence = (
        lagna_lords.sub_lord,
        lagna_lords.star_lord,
        lagna_lords.sign_lord,
        moon_lords.sub_lord,
        moon_lords.star_lord,
        moon_lords.sign_lord,
        panchang.vara_lord,
    )
    deduped: list[PlanetBody] = []
    for p in raw_sequence:
        if p not in deduped:
            deduped.append(p)

    return KPRulingPlanets(
        vara=panchang.vara,
        day_lord=panchang.vara_lord,
        lagna_lords=lagna_lords,
        moon_lords=moon_lords,
        ordered_ruling_planets=tuple(deduped),
    )
