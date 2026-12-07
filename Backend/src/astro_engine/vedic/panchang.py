"""Vedic Panchang: Swiss Ephemeris sunrise/sunset, sunrise-anchored Vara, Tithi, Nakshatra, Yoga, Karana."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final
from zoneinfo import ZoneInfo

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.julian import jd_ut_to_datetime_utc
from src.astro_engine.core.types import (
    Ayanamsa,
    GeoLocation,
    NodeType,
    PlanetBody,
    RiseSetEvent,
    SunriseConvention,
    normalize_degrees,
)
from src.astro_engine.vedic.almanac import PanchangAlmanac, compute_panchang_almanac
from src.astro_engine.vedic.constants import (
    NakshatraMeta,
    nakshatra_and_pada_from_longitude,
)


class Paksha(StrEnum):
    """Lunar fortnight."""

    SHUKLA = "shukla"
    KRISHNA = "krishna"


class Vara(StrEnum):
    """Vedic weekdays anchored to local sunrise."""

    RAVIVARA = "ravivara"
    SOMAVARA = "somavara"
    MANGALAVARA = "mangalavara"
    BUDHAVARA = "budhavara"
    GURUVARA = "guruvara"
    SHUKRAVARA = "shukravara"
    SHANIVARA = "shanivara"


# Python datetime.weekday() -> 0=Monday .. 6=Sunday
_PYTHON_WEEKDAY_TO_VARA: Final[tuple[Vara, ...]] = (
    Vara.SOMAVARA,
    Vara.MANGALAVARA,
    Vara.BUDHAVARA,
    Vara.GURUVARA,
    Vara.SHUKRAVARA,
    Vara.SHANIVARA,
    Vara.RAVIVARA,
)

VARA_LORDS: Final[dict[Vara, PlanetBody]] = {
    Vara.RAVIVARA: PlanetBody.SUN,
    Vara.SOMAVARA: PlanetBody.MOON,
    Vara.MANGALAVARA: PlanetBody.MARS,
    Vara.BUDHAVARA: PlanetBody.MERCURY,
    Vara.GURUVARA: PlanetBody.JUPITER,
    Vara.SHUKRAVARA: PlanetBody.VENUS,
    Vara.SHANIVARA: PlanetBody.SATURN,
}

# Chaldean order of planetary Horas starting from the day lord at sunrise.
_CHALDEAN_HORA_ORDER: Final[tuple[PlanetBody, ...]] = (
    PlanetBody.SUN,
    PlanetBody.VENUS,
    PlanetBody.MERCURY,
    PlanetBody.MOON,
    PlanetBody.SATURN,
    PlanetBody.JUPITER,
    PlanetBody.MARS,
)

TITHI_NAMES: Final[tuple[str, ...]] = (
    "Pratipada",
    "Dwitiya",
    "Tritiya",
    "Chaturthi",
    "Panchami",
    "Shashthi",
    "Saptami",
    "Ashtami",
    "Navami",
    "Dashami",
    "Ekadashi",
    "Dwadashi",
    "Trayodashi",
    "Chaturdashi",
    "Purnima",
    "Pratipada",
    "Dwitiya",
    "Tritiya",
    "Chaturthi",
    "Panchami",
    "Shashthi",
    "Saptami",
    "Ashtami",
    "Navami",
    "Dashami",
    "Ekadashi",
    "Dwadashi",
    "Trayodashi",
    "Chaturdashi",
    "Amavasya",
)

YOGA_NAMES: Final[tuple[str, ...]] = (
    "Vishkumbha",
    "Priti",
    "Ayushman",
    "Saubhagya",
    "Shobhana",
    "Atiganda",
    "Sukarma",
    "Dhriti",
    "Shula",
    "Ganda",
    "Vriddhi",
    "Dhruva",
    "Vyaghata",
    "Harshana",
    "Vajra",
    "Siddhi",
    "Vyatipata",
    "Variyan",
    "Parigha",
    "Shiva",
    "Siddha",
    "Sadhya",
    "Shubha",
    "Shukla",
    "Brahma",
    "Indra",
    "Vaidhriti",
)

MOVABLE_KARANA_NAMES: Final[tuple[str, ...]] = (
    "Bava",
    "Balava",
    "Kaulava",
    "Taitila",
    "Garaja",
    "Vanija",
    "Vishti",
)


@dataclass(frozen=True, slots=True)
class TithiInfo:
    """Lunar Tithi (1..30) and Paksha."""

    number: int
    name: str
    paksha: Paksha
    elapsed_percent: float
    remaining_percent: float


@dataclass(frozen=True, slots=True)
class YogaInfo:
    """Nitya Yoga (1..27)."""

    number: int
    name: str
    elapsed_percent: float
    remaining_percent: float


@dataclass(frozen=True, slots=True)
class KaranaInfo:
    """Half-tithi Karana (1..60 across 11 Karana types)."""

    half_tithi_number: int
    name: str
    is_fixed: bool
    elapsed_percent: float


@dataclass(frozen=True, slots=True)
class PanchangResult:
    """Complete Vedic Panchang anchored to local sunrise/sunset."""

    sunrise_jd_ut: float
    sunset_jd_ut: float
    next_sunrise_jd_ut: float
    sunrise_utc: datetime
    sunset_utc: datetime
    is_daytime: bool
    vara: Vara
    vara_lord: PlanetBody
    hora_index: int
    hora_lord: PlanetBody
    tithi: TithiInfo
    nakshatra: NakshatraMeta
    nakshatra_pada: int
    nakshatra_elapsed_percent: float
    yoga: YogaInfo
    karana: KaranaInfo
    almanac: PanchangAlmanac | None = None


def compute_tithi(sun_lon: float, moon_lon: float) -> TithiInfo:
    """Compute Tithi (1..30) from Sun and Moon ecliptic longitudes."""
    diff = normalize_degrees(moon_lon - sun_lon)
    idx = min(int(diff // 12.0), 29)
    elapsed_pct = ((diff - idx * 12.0) / 12.0) * 100.0
    paksha = Paksha.SHUKLA if idx < 15 else Paksha.KRISHNA
    return TithiInfo(
        number=idx + 1,
        name=TITHI_NAMES[idx],
        paksha=paksha,
        elapsed_percent=elapsed_pct,
        remaining_percent=100.0 - elapsed_pct,
    )


def compute_yoga(sidereal_sun_lon: float, sidereal_moon_lon: float) -> YogaInfo:
    """Compute Nitya Yoga (1..27) from sidereal Sun + Moon longitudes."""
    total = normalize_degrees(sidereal_sun_lon + sidereal_moon_lon)
    exact_pos = (total * 3.0) / 40.0
    idx = min(int(exact_pos), 26)
    elapsed_pct = (exact_pos - idx) * 100.0
    return YogaInfo(
        number=idx + 1,
        name=YOGA_NAMES[idx],
        elapsed_percent=elapsed_pct,
        remaining_percent=100.0 - elapsed_pct,
    )


def compute_karana(sun_lon: float, moon_lon: float) -> KaranaInfo:
    """Compute half-tithi Karana (1..60)."""
    diff = normalize_degrees(moon_lon - sun_lon)
    idx = min(int(diff // 6.0), 59)
    elapsed_pct = ((diff - idx * 6.0) / 6.0) * 100.0
    if idx == 0:
        name, is_fixed = "Kimstughna", True
    elif idx <= 56:
        name, is_fixed = MOVABLE_KARANA_NAMES[(idx - 1) % 7], False
    elif idx == 57:
        name, is_fixed = "Shakuni", True
    elif idx == 58:
        name, is_fixed = "Chatushpada", True
    else:
        name, is_fixed = "Naga", True

    return KaranaInfo(
        half_tithi_number=idx + 1,
        name=name,
        is_fixed=is_fixed,
        elapsed_percent=elapsed_pct,
    )


def _find_bracketing_sunrises_and_sunset(
    jd_ut: float,
    location: GeoLocation,
    *,
    sunrise_convention: SunriseConvention,
    engine: EphemerisEngine,
) -> tuple[float, float, float]:
    """Return ``(active_sunrise_jd, sunset_jd, next_sunrise_jd)`` enclosing ``jd_ut``."""
    # Start 32 hours prior so even mid-night births before sunrise find the active Vedic sunrise.
    search_start = jd_ut - (32.0 / 24.0)
    sunrise_candidate = engine.calculate_rise_trans_ut(
        search_start,
        PlanetBody.SUN,
        location,
        event=RiseSetEvent.RISE,
        sunrise_convention=sunrise_convention,
    )
    active_sunrise = sunrise_candidate
    for _ in range(4):
        next_sunrise = engine.calculate_rise_trans_ut(
            active_sunrise + 0.05,
            PlanetBody.SUN,
            location,
            event=RiseSetEvent.RISE,
            sunrise_convention=sunrise_convention,
        )
        if active_sunrise <= jd_ut < next_sunrise:
            break
        active_sunrise = next_sunrise
    else:
        raise InvalidAstroConfigError(f"Could not bracket sunrise around JD {jd_ut} at {location}")

    sunset_jd = engine.calculate_rise_trans_ut(
        active_sunrise + 0.01,
        PlanetBody.SUN,
        location,
        event=RiseSetEvent.SET,
        sunrise_convention=sunrise_convention,
    )
    return active_sunrise, sunset_jd, next_sunrise


def calculate_panchang(
    jd_ut: float,
    location: GeoLocation,
    *,
    iana_timezone: str,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    sunrise_convention: SunriseConvention,
    engine: EphemerisEngine,
    include_almanac: bool = False,
) -> PanchangResult:
    """Compute exact sunrise-anchored Panchang at ``jd_ut`` and ``location``."""
    if not ayanamsa.is_sidereal:
        raise InvalidAstroConfigError("Vedic Panchang requires sidereal ayanamsa")

    sun_pos = engine.calculate_planet_position(
        jd_ut,
        PlanetBody.SUN,
        ayanamsa=ayanamsa,
        node_type=node_type,
    )
    moon_pos = engine.calculate_planet_position(
        jd_ut,
        PlanetBody.MOON,
        ayanamsa=ayanamsa,
        node_type=node_type,
    )

    sunrise_jd, sunset_jd, next_sunrise_jd = _find_bracketing_sunrises_and_sunset(
        jd_ut,
        location,
        sunrise_convention=sunrise_convention,
        engine=engine,
    )

    sunrise_utc = jd_ut_to_datetime_utc(sunrise_jd)
    sunset_utc = jd_ut_to_datetime_utc(sunset_jd)
    local_sunrise_date = sunrise_utc.astimezone(ZoneInfo(iana_timezone)).date()
    vara = _PYTHON_WEEKDAY_TO_VARA[local_sunrise_date.weekday()]
    vara_lord = VARA_LORDS[vara]

    is_daytime = sunrise_jd <= jd_ut < sunset_jd
    if is_daytime:
        day_len = sunset_jd - sunrise_jd
        hora_idx = min(int(((jd_ut - sunrise_jd) / day_len) * 12.0), 11)
    else:
        night_len = next_sunrise_jd - sunset_jd
        hora_idx = 12 + min(int(((jd_ut - sunset_jd) / night_len) * 12.0), 11)

    start_idx = _CHALDEAN_HORA_ORDER.index(vara_lord)
    hora_lord = _CHALDEAN_HORA_ORDER[(start_idx + hora_idx) % 7]

    nak, pada, nak_elapsed = nakshatra_and_pada_from_longitude(moon_pos.longitude)
    # Sunday=0 .. Saturday=6 matches classical Panchang tables.
    sun_weekday_idx = (local_sunrise_date.weekday() + 1) % 7

    almanac = (
        compute_panchang_almanac(
            jd_ut,
            location,
            sunrise_jd=sunrise_jd,
            sunset_jd=sunset_jd,
            next_sunrise_jd=next_sunrise_jd,
            iana_timezone=iana_timezone,
            sun_weekday_idx=sun_weekday_idx,
            vara_lord=vara_lord,
            ayanamsa=ayanamsa,
            node_type=node_type,
            sunrise_convention=sunrise_convention,
            engine=engine,
            tithi_names=TITHI_NAMES,
            yoga_names=YOGA_NAMES,
        )
        if include_almanac
        else None
    )

    return PanchangResult(
        sunrise_jd_ut=sunrise_jd,
        sunset_jd_ut=sunset_jd,
        next_sunrise_jd_ut=next_sunrise_jd,
        sunrise_utc=sunrise_utc,
        sunset_utc=sunset_utc,
        is_daytime=is_daytime,
        vara=vara,
        vara_lord=vara_lord,
        hora_index=hora_idx + 1,
        hora_lord=hora_lord,
        tithi=compute_tithi(sun_pos.longitude, moon_pos.longitude),
        nakshatra=nak,
        nakshatra_pada=pada,
        nakshatra_elapsed_percent=nak_elapsed * 100.0,
        yoga=compute_yoga(sun_pos.longitude, moon_pos.longitude),
        karana=compute_karana(sun_pos.longitude, moon_pos.longitude),
        almanac=almanac,
    )
