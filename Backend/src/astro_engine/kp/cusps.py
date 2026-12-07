"""KP Placidus house cusps and planetary house assignments (no polar fallback)."""

from __future__ import annotations

from dataclasses import dataclass

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import HouseCalculationError, InvalidAstroConfigError
from src.astro_engine.core.houses import calculate_houses
from src.astro_engine.core.types import (
    Ayanamsa,
    GeoLocation,
    HouseSystem,
    NodeType,
    PlanetBody,
    normalize_degrees,
)
from src.astro_engine.kp.sublords import KPLordHierarchy, lookup_kp_lords
from src.astro_engine.vedic.constants import VEDIC_NINE_PLANETS


@dataclass(frozen=True, slots=True)
class KPCuspInfo:
    """Single Placidus house cusp with KP Sign/Star/Sub/Sub-Sub lords."""

    house_number: int
    longitude: float
    lords: KPLordHierarchy


@dataclass(frozen=True, slots=True)
class KPPlanetPlacement:
    """Planet placement inside a KP Placidus chart."""

    body: PlanetBody
    longitude: float
    latitude: float
    speed_longitude: float
    is_retrograde: bool
    house: int
    lords: KPLordHierarchy


def _assign_placidus_house(longitude: float, cusp_longitudes: tuple[float, ...]) -> int:
    """Locate ``longitude`` inside directed Placidus cusp arc ``[cusp_i, cusp_{i+1})``."""
    x = normalize_degrees(longitude)
    for idx in range(12):
        start = cusp_longitudes[idx]
        end = cusp_longitudes[(idx + 1) % 12]
        arc_len = (end - start) % 360.0
        if ((x - start) % 360.0) < arc_len:
            return idx + 1
    raise HouseCalculationError(f"Could not assign longitude {longitude} to Placidus cusps")


def calculate_kp_cusps_and_planets(
    jd_ut: float,
    location: GeoLocation,
    *,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
) -> tuple[tuple[KPCuspInfo, ...], dict[PlanetBody, KPPlanetPlacement]]:
    """Compute Placidus cusps and KP planetary placements, failing cleanly at polar latitudes."""
    if not ayanamsa.is_sidereal:
        raise InvalidAstroConfigError("KP cusps require a sidereal ayanamsa")

    houses = calculate_houses(
        jd_ut,
        location,
        house_system=HouseSystem.PLACIDUS,
        ayanamsa=ayanamsa,
        engine=engine,
    )
    cusps = tuple(
        KPCuspInfo(
            house_number=idx + 1,
            longitude=cusp_lon,
            lords=lookup_kp_lords(cusp_lon),
        )
        for idx, cusp_lon in enumerate(houses.cusps)
    )

    placements: dict[PlanetBody, KPPlanetPlacement] = {}
    for body in VEDIC_NINE_PLANETS:
        pos = engine.calculate_planet_position(
            jd_ut,
            body,
            ayanamsa=ayanamsa,
            node_type=node_type,
        )
        placements[body] = KPPlanetPlacement(
            body=body,
            longitude=pos.longitude,
            latitude=pos.latitude,
            speed_longitude=pos.speed_longitude,
            is_retrograde=pos.is_retrograde,
            house=_assign_placidus_house(pos.longitude, houses.cusps),
            lords=lookup_kp_lords(pos.longitude),
        )

    return cusps, placements
