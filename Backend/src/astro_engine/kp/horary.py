"""KP 1-249 Horary engine reusing exact KP-249 Sub-lord table & ARMC Placidus derivation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

from src.astro_engine.core.ayanamsa import calculate_ayanamsa_ut
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.timezone import (
    DstAmbiguityPolicy,
    LocalizedTimestamp,
    local_to_utc,
    resolve_iana_timezone,
)
from src.astro_engine.core.types import GeoLocation, HouseSystem, JulianDayInfo, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.kp.config import KPConfig
from src.astro_engine.kp.cusps import (
    KPCuspInfo,
    KPPlanetPlacement,
    _assign_placidus_house,
)
from src.astro_engine.kp.ruling_planets import KPRulingPlanets, calculate_kp_ruling_planets
from src.astro_engine.kp.significators import KPSignificatorTable, compute_kp_significators
from src.astro_engine.kp.sublords import (
    KP_249_TABLE,
    KPLordHierarchy,
    KPSubDivision249,
    lookup_kp_lords,
)
from src.astro_engine.vedic.constants import VEDIC_NINE_PLANETS, NakshatraMeta, Rashi


@dataclass(frozen=True, slots=True)
class KPHoraryEntrySummary:
    """Serialized-friendly summary of the selected KP-249 table division."""

    number: int
    start_deg: float
    end_deg: float
    rashi: Rashi
    sign_lord: PlanetBody
    nakshatra: NakshatraMeta
    star_lord: PlanetBody
    sub_lord: PlanetBody


@dataclass(frozen=True, slots=True)
class KPHoraryChartContext:
    """Complete KP Horary chart anchored to explicit 1..249 Ascendant + query Placidus cusps."""

    engine_version: str
    horary_number: int
    horary_entry: KPHoraryEntrySummary
    config: KPConfig
    localized_query: LocalizedTimestamp
    julian_day: JulianDayInfo
    location: GeoLocation
    ayanamsa_deg: float
    cusps: tuple[KPCuspInfo, ...]
    planets: dict[PlanetBody, KPPlanetPlacement]
    significators: KPSignificatorTable
    ruling_planets: KPRulingPlanets


def lookup_horary_number_entry(horary_number: int) -> KPSubDivision249:
    """Resolve explicit KP Horary number (1..249) strictly from ``KP_249_TABLE``."""
    if not (1 <= horary_number <= len(KP_249_TABLE)):
        raise InvalidAstroConfigError(
            f"kp_horary_number must be in 1..{len(KP_249_TABLE)}, got {horary_number}"
        )
    return KP_249_TABLE[horary_number - 1]


def compute_kp_horary_chart_from_utc(
    *,
    horary_number: int,
    utc_dt: datetime,
    localized_query: LocalizedTimestamp,
    location: GeoLocation,
    config: KPConfig,
    engine: EphemerisEngine,
) -> KPHoraryChartContext:
    """Compute KP 1-249 Horary chart for explicit ``horary_number`` at query UTC & location."""
    entry = lookup_horary_number_entry(horary_number)
    target_asc_deg = float(entry.start_deg)

    jd_info = engine.compute_julian_day_info(utc_dt)
    aya_deg = calculate_ayanamsa_ut(jd_info.jd_ut, ayanamsa=config.ayanamsa, engine=engine)
    houses = engine.calculate_houses_for_ascendant_ut(
        jd_info.jd_ut,
        location,
        target_ascendant_deg=target_asc_deg,
        house_system=HouseSystem.PLACIDUS,
        ayanamsa=config.ayanamsa,
    )

    # Construct Cusp 1 hierarchy directly from the exact KP-249 Fraction entry to avoid
    # IEEE-754 ULP boundary rounding dropping a fraction of a boundary entry into entry N-1.
    cusp1_lords = KPLordHierarchy(
        longitude=target_asc_deg,
        division_249_number=entry.number,
        rashi=entry.rashi,
        sign_lord=entry.sign_lord,
        nakshatra=entry.nakshatra,
        star_lord=entry.star_lord,
        sub_lord=entry.sub_lord,
        sub_sub_lord=entry.sub_lord,
        division_start_deg=float(entry.start_deg),
        division_end_deg=float(entry.end_deg),
    )
    cusps = (
        KPCuspInfo(house_number=1, longitude=target_asc_deg, lords=cusp1_lords),
        *(
            KPCuspInfo(
                house_number=idx + 1,
                longitude=houses.cusps[idx],
                lords=lookup_kp_lords(houses.cusps[idx]),
            )
            for idx in range(1, 12)
        ),
    )

    placements: dict[PlanetBody, KPPlanetPlacement] = {}
    for body in VEDIC_NINE_PLANETS:
        pos = engine.calculate_planet_position(
            jd_info.jd_ut,
            body,
            ayanamsa=config.ayanamsa,
            node_type=config.node_type,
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

    significators = compute_kp_significators(
        cusps,
        placements,
        node_agent_rule=config.node_agent_rule,
        node_conjunction_orb_deg=config.node_conjunction_orb_deg,
    )
    ruling_planets = calculate_kp_ruling_planets(
        jd_info.jd_ut,
        location,
        iana_timezone=localized_query.iana_timezone,
        ayanamsa=config.ayanamsa,
        node_type=config.node_type,
        sunrise_convention=config.sunrise_convention,
        cusp_1=cusps[0],
        moon_placement=placements[PlanetBody.MOON],
        engine=engine,
    )

    return KPHoraryChartContext(
        engine_version=ENGINE_VERSION,
        horary_number=horary_number,
        horary_entry=KPHoraryEntrySummary(
            number=entry.number,
            start_deg=float(entry.start_deg),
            end_deg=float(entry.end_deg),
            rashi=entry.rashi,
            sign_lord=entry.sign_lord,
            nakshatra=entry.nakshatra,
            star_lord=entry.star_lord,
            sub_lord=entry.sub_lord,
        ),
        config=config,
        localized_query=localized_query,
        julian_day=jd_info,
        location=location,
        ayanamsa_deg=aya_deg,
        cusps=cusps,
        planets=placements,
        significators=significators,
        ruling_planets=ruling_planets,
    )


def compute_kp_horary_chart(
    *,
    horary_number: int,
    local_date: date,
    local_time: time,
    location: GeoLocation,
    config: KPConfig,
    engine: EphemerisEngine,
    iana_timezone: str | None = None,
    dst_ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE,
) -> KPHoraryChartContext:
    """Compute KP 1-249 Horary chart from local query time and coordinates."""
    zone = iana_timezone or resolve_iana_timezone(location.latitude, location.longitude)
    localized = local_to_utc(
        local_date,
        local_time,
        zone,
        ambiguity_policy=dst_ambiguity_policy,
    )
    return compute_kp_horary_chart_from_utc(
        horary_number=horary_number,
        utc_dt=localized.utc_datetime,
        localized_query=localized,
        location=location,
        config=config,
        engine=engine,
    )
