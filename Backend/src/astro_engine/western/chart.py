"""Single-pass Western Tropical natal chart orchestrator."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from enum import StrEnum
from typing import Final

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.timezone import (
    DstAmbiguityPolicy,
    LocalizedTimestamp,
    local_to_utc,
    resolve_iana_timezone,
)
from src.astro_engine.core.types import (
    Ayanamsa,
    GeoLocation,
    HouseCuspsResult,
    JulianDayInfo,
    PlanetBody,
    PlanetPosition,
    normalize_degrees,
)
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.western.aspects import (
    AspectPoint,
    WesternAspect,
    calculate_western_aspects,
)
from src.astro_engine.western.config import WesternConfig


class WesternSign(StrEnum):
    """Tropical zodiac signs."""

    ARIES = "aries"
    TAURUS = "taurus"
    GEMINI = "gemini"
    CANCER = "cancer"
    LEO = "leo"
    VIRGO = "virgo"
    LIBRA = "libra"
    SCORPIO = "scorpio"
    SAGITTARIUS = "sagittarius"
    CAPRICORN = "capricorn"
    AQUARIUS = "aquarius"
    PISCES = "pisces"


class WesternElement(StrEnum):
    """Western classical elements."""

    FIRE = "fire"
    EARTH = "earth"
    AIR = "air"
    WATER = "water"


class WesternModality(StrEnum):
    """Western classical modalities (quadruplicities)."""

    CARDINAL = "cardinal"
    FIXED = "fixed"
    MUTABLE = "mutable"


_SIGN_ORDER: Final[tuple[WesternSign, ...]] = tuple(WesternSign)
_MAIN_TEN_BODIES: Final[tuple[PlanetBody, ...]] = (
    PlanetBody.SUN,
    PlanetBody.MOON,
    PlanetBody.MERCURY,
    PlanetBody.VENUS,
    PlanetBody.MARS,
    PlanetBody.JUPITER,
    PlanetBody.SATURN,
    PlanetBody.URANUS,
    PlanetBody.NEPTUNE,
    PlanetBody.PLUTO,
)


@dataclass(frozen=True, slots=True)
class WesternPlanetPlacement:
    """Tropical planetary coordinates and house placement."""

    body: PlanetBody
    position: PlanetPosition
    sign: WesternSign
    degree_in_sign: float
    house: int
    element: WesternElement
    modality: WesternModality


@dataclass(frozen=True, slots=True)
class WesternChartContext:
    """Complete single-pass Western Tropical chart bundle."""

    engine_version: str
    config: WesternConfig
    config_fingerprint: str
    localized_birth: LocalizedTimestamp
    julian_day: JulianDayInfo
    location: GeoLocation
    houses: HouseCuspsResult
    ascendant_sign: WesternSign
    midheaven_sign: WesternSign
    planets: dict[PlanetBody, WesternPlanetPlacement]
    aspects: tuple[WesternAspect, ...]
    element_counts: dict[WesternElement, int]
    modality_counts: dict[WesternModality, int]


def _sign_attributes(lon: float) -> tuple[WesternSign, float, WesternElement, WesternModality]:
    norm = normalize_degrees(lon)
    idx = min(int(norm // 30.0), 11)
    deg = norm - idx * 30.0
    sign = _SIGN_ORDER[idx]
    elem = (
        WesternElement.FIRE,
        WesternElement.EARTH,
        WesternElement.AIR,
        WesternElement.WATER,
    )[idx % 4]
    mod = (
        WesternModality.CARDINAL,
        WesternModality.FIXED,
        WesternModality.MUTABLE,
    )[idx % 3]
    return sign, deg, elem, mod


def _assign_western_house(lon: float, cusps: tuple[float, ...]) -> int:
    x = normalize_degrees(lon)
    for idx in range(12):
        start = cusps[idx]
        end = cusps[(idx + 1) % 12]
        arc_len = (end - start) % 360.0
        if ((x - start) % 360.0) < arc_len:
            return idx + 1
    return 1


def compute_western_chart(
    *,
    local_date: date,
    local_time: time,
    location: GeoLocation,
    config: WesternConfig,
    engine: EphemerisEngine,
    iana_timezone: str | None = None,
    dst_ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE,
) -> WesternChartContext:
    """Compute complete Western Tropical chart from local birth event and coordinates."""
    zone = iana_timezone or resolve_iana_timezone(location.latitude, location.longitude)
    localized = local_to_utc(
        local_date,
        local_time,
        zone,
        ambiguity_policy=dst_ambiguity_policy,
    )
    return compute_western_chart_from_utc(
        utc_dt=localized.utc_datetime,
        localized_birth=localized,
        location=location,
        config=config,
        engine=engine,
    )


def compute_western_chart_from_utc(
    *,
    utc_dt: datetime,
    localized_birth: LocalizedTimestamp,
    location: GeoLocation,
    config: WesternConfig,
    engine: EphemerisEngine,
) -> WesternChartContext:
    """Compute complete Western Tropical chart directly from resolved UTC datetime."""
    jd_info = engine.compute_julian_day_info(utc_dt)
    houses = engine.calculate_houses_ut(
        jd_info.jd_ut,
        location,
        house_system=config.house_system,
        ayanamsa=Ayanamsa.TROPICAL,
    )

    bodies: list[PlanetBody] = list(_MAIN_TEN_BODIES)
    if config.include_chiron:
        bodies.append(PlanetBody.CHIRON)
    if config.include_lunar_nodes:
        bodies.extend((PlanetBody.RAHU, PlanetBody.KETU))

    placements: dict[PlanetBody, WesternPlanetPlacement] = {}
    aspect_points: list[AspectPoint] = []
    elem_counts: dict[WesternElement, int] = dict.fromkeys(WesternElement, 0)
    mod_counts: dict[WesternModality, int] = dict.fromkeys(WesternModality, 0)

    for body in bodies:
        pos = engine.calculate_planet_position(
            jd_info.jd_ut,
            body,
            ayanamsa=Ayanamsa.TROPICAL,
            node_type=config.node_type,
        )
        sign, deg, elem, mod = _sign_attributes(pos.longitude)
        placements[body] = WesternPlanetPlacement(
            body=body,
            position=pos,
            sign=sign,
            degree_in_sign=deg,
            house=_assign_western_house(pos.longitude, houses.cusps),
            element=elem,
            modality=mod,
        )
        aspect_points.append(AspectPoint(body.value, pos.longitude, pos.speed_longitude))
        if body in _MAIN_TEN_BODIES:
            elem_counts[elem] += 1
            mod_counts[mod] += 1

    if config.include_angles_in_aspects:
        # Natal Ascendant and Midheaven are treated as static chart points (speed = 0.0)
        # so planetary applying/separating direction is determined by planet motion.
        aspect_points.append(AspectPoint("ascendant", houses.ascendant, 0.0))
        aspect_points.append(AspectPoint("midheaven", houses.midheaven, 0.0))

    aspects = calculate_western_aspects(
        tuple(aspect_points),
        aspect_orbs=config.aspect_orbs,
        include_minor_aspects=config.include_minor_aspects,
    )
    asc_sign, _, _, _ = _sign_attributes(houses.ascendant)
    mc_sign, _, _, _ = _sign_attributes(houses.midheaven)

    return WesternChartContext(
        engine_version=ENGINE_VERSION,
        config=config,
        config_fingerprint=config.fingerprint(),
        localized_birth=localized_birth,
        julian_day=jd_info,
        location=location,
        houses=houses,
        ascendant_sign=asc_sign,
        midheaven_sign=mc_sign,
        planets=placements,
        aspects=aspects,
        element_counts=elem_counts,
        modality_counts=mod_counts,
    )
