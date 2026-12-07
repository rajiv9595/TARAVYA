"""Explicit astronomical types, enums, and value objects."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from src.astro_engine.core.exceptions import InvalidAstroConfigError


def normalize_degrees(angle: float) -> float:
    """Normalize an ecliptic angle into ``[0.0, 360.0)`` degrees."""
    if not math.isfinite(angle):
        raise InvalidAstroConfigError(f"Angle must be finite, got {angle!r}")
    normalized = angle % 360.0
    if normalized == 360.0:
        return 0.0
    return normalized


class Ayanamsa(StrEnum):
    """Supported zodiac/ayanamsa calculation modes (explicit; never defaulted)."""

    LAHIRI = "lahiri"
    LAHIRI_ICRC = "lahiri_icrc"
    LAHIRI_1940 = "lahiri_1940"
    LAHIRI_VP285 = "lahiri_vp285"
    KRISHNAMURTI = "krishnamurti"
    KRISHNAMURTI_VP291 = "krishnamurti_vp291"
    RAMAN = "raman"
    FAGAN_BRADLEY = "fagan_bradley"
    YUKTESHWAR = "yukteshwar"
    TRUE_CITRA = "true_citra"
    TRUE_REVATI = "true_revati"
    TROPICAL = "tropical"

    @property
    def is_sidereal(self) -> bool:
        """Return True for sidereal ayanamsa systems, False for Tropical."""
        return self != Ayanamsa.TROPICAL


class HouseSystem(StrEnum):
    """Supported house systems mapped to Swiss Ephemeris 1-byte identifiers."""

    WHOLE_SIGN = "whole_sign"
    PLACIDUS = "placidus"
    EQUAL = "equal"
    PORPHYRY = "porphyry"
    KOCH = "koch"
    CAMPANUS = "campanus"
    REGIOMONTANUS = "regiomontanus"
    VEHLOW_EQUAL = "vehlow_equal"

    @property
    def swe_code(self) -> bytes:
        """Return the Swiss Ephemeris 1-byte house system identifier."""
        return _HOUSE_SYSTEM_CODES[self]


_HOUSE_SYSTEM_CODES: dict[HouseSystem, bytes] = {
    HouseSystem.WHOLE_SIGN: b"W",
    HouseSystem.PLACIDUS: b"P",
    HouseSystem.EQUAL: b"E",
    HouseSystem.PORPHYRY: b"O",
    HouseSystem.KOCH: b"K",
    HouseSystem.CAMPANUS: b"C",
    HouseSystem.REGIOMONTANUS: b"R",
    HouseSystem.VEHLOW_EQUAL: b"V",
}


class NodeType(StrEnum):
    """Lunar node calculation method (Mean vs True Rahu/Ketu)."""

    MEAN = "mean"
    TRUE = "true"


class SunriseConvention(StrEnum):
    """Explicit sunrise/sunset solar limb and atmospheric refraction convention."""

    HINDU_GEOMETRIC = "hindu_geometric"
    CENTER_NO_REFRACTION = "center_no_refraction"
    CENTER_WITH_REFRACTION = "center_with_refraction"
    APPARENT_UPPER_LIMB = "apparent_upper_limb"


class RiseSetEvent(StrEnum):
    """Horizon transit event type."""

    RISE = "rise"
    SET = "set"


class PlanetBody(StrEnum):
    """Celestial bodies supported by the core calculation wrapper."""

    SUN = "sun"
    MOON = "moon"
    MARS = "mars"
    MERCURY = "mercury"
    JUPITER = "jupiter"
    VENUS = "venus"
    SATURN = "saturn"
    RAHU = "rahu"
    KETU = "ketu"
    URANUS = "uranus"
    NEPTUNE = "neptune"
    PLUTO = "pluto"
    CHIRON = "chiron"


@dataclass(frozen=True, slots=True)
class GeoLocation:
    """Validated WGS84 geographic coordinates."""

    latitude: float
    longitude: float
    elevation_m: float = 0.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.latitude) or not (-90.0 <= self.latitude <= 90.0):
            raise InvalidAstroConfigError(
                f"Latitude must be within [-90.0, 90.0], got {self.latitude!r}"
            )
        if not math.isfinite(self.longitude) or not (-180.0 <= self.longitude <= 180.0):
            raise InvalidAstroConfigError(
                f"Longitude must be within [-180.0, 180.0], got {self.longitude!r}"
            )
        if not math.isfinite(self.elevation_m) or not (-500.0 <= self.elevation_m <= 10000.0):
            raise InvalidAstroConfigError(
                f"Elevation must be within [-500.0, 10000.0] meters, got {self.elevation_m!r}"
            )


@dataclass(frozen=True, slots=True)
class ChartCalculationSettings:
    """Explicit astronomical calculation settings (no hidden defaults)."""

    ayanamsa: Ayanamsa
    house_system: HouseSystem
    node_type: NodeType


@dataclass(frozen=True, slots=True)
class JulianDayInfo:
    """Julian Day representations for Universal Time and Terrestrial Time."""

    jd_ut: float
    jd_tt: float
    delta_t_days: float


@dataclass(frozen=True, slots=True)
class PlanetPosition:
    """Ecliptic coordinates and motion state for a celestial body."""

    body: PlanetBody
    longitude: float
    latitude: float
    distance_au: float
    speed_longitude: float
    speed_latitude: float
    speed_distance: float
    is_retrograde: bool
    ayanamsa: Ayanamsa


@dataclass(frozen=True, slots=True)
class EquatorialPosition:
    """Geocentric equatorial coordinates (Right Ascension and Declination)."""

    body: PlanetBody
    right_ascension_deg: float
    declination_deg: float
    distance_au: float


@dataclass(frozen=True, slots=True)
class HouseCuspsResult:
    """Calculated house cusps and cardinal angles (all normalized to [0, 360))."""

    house_system: HouseSystem
    ayanamsa: Ayanamsa
    cusps: tuple[float, ...]
    ascendant: float
    midheaven: float
    armc: float
    vertex: float
    equatorial_ascendant: float
