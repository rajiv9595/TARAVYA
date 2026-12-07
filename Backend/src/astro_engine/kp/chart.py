"""Single-pass Krishnamurti Paddhati (KP) chart orchestrator."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

from src.astro_engine.core.ayanamsa import calculate_ayanamsa_ut
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.timezone import (
    DstAmbiguityPolicy,
    LocalizedTimestamp,
    local_to_utc,
    resolve_iana_timezone,
)
from src.astro_engine.core.types import GeoLocation, JulianDayInfo, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.kp.config import KPConfig
from src.astro_engine.kp.cusps import (
    KPCuspInfo,
    KPPlanetPlacement,
    calculate_kp_cusps_and_planets,
)
from src.astro_engine.kp.ruling_planets import KPRulingPlanets, calculate_kp_ruling_planets
from src.astro_engine.kp.significators import KPSignificatorTable, compute_kp_significators


@dataclass(frozen=True, slots=True)
class KPChartContext:
    """Complete single-pass KP chart bundle."""

    engine_version: str
    config: KPConfig
    config_fingerprint: str
    localized_birth: LocalizedTimestamp
    julian_day: JulianDayInfo
    location: GeoLocation
    ayanamsa_deg: float
    cusps: tuple[KPCuspInfo, ...]
    planets: dict[PlanetBody, KPPlanetPlacement]
    significators: KPSignificatorTable
    ruling_planets: KPRulingPlanets


def compute_kp_chart(
    *,
    local_date: date,
    local_time: time,
    location: GeoLocation,
    config: KPConfig,
    engine: EphemerisEngine,
    iana_timezone: str | None = None,
    dst_ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE,
) -> KPChartContext:
    """Compute full KP chart from local birth event and coordinates."""
    zone = iana_timezone or resolve_iana_timezone(location.latitude, location.longitude)
    localized = local_to_utc(
        local_date,
        local_time,
        zone,
        ambiguity_policy=dst_ambiguity_policy,
    )
    return compute_kp_chart_from_utc(
        utc_dt=localized.utc_datetime,
        localized_birth=localized,
        location=location,
        config=config,
        engine=engine,
    )


def compute_kp_chart_from_utc(
    *,
    utc_dt: datetime,
    localized_birth: LocalizedTimestamp,
    location: GeoLocation,
    config: KPConfig,
    engine: EphemerisEngine,
) -> KPChartContext:
    """Compute full KP chart directly from a resolved UTC timestamp."""
    jd_info = engine.compute_julian_day_info(utc_dt)
    aya_deg = calculate_ayanamsa_ut(jd_info.jd_ut, ayanamsa=config.ayanamsa, engine=engine)
    cusps, placements = calculate_kp_cusps_and_planets(
        jd_info.jd_ut,
        location,
        ayanamsa=config.ayanamsa,
        node_type=config.node_type,
        engine=engine,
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
        iana_timezone=localized_birth.iana_timezone,
        ayanamsa=config.ayanamsa,
        node_type=config.node_type,
        sunrise_convention=config.sunrise_convention,
        cusp_1=cusps[0],
        moon_placement=placements[PlanetBody.MOON],
        engine=engine,
    )

    return KPChartContext(
        engine_version=ENGINE_VERSION,
        config=config,
        config_fingerprint=config.fingerprint(),
        localized_birth=localized_birth,
        julian_day=jd_info,
        location=location,
        ayanamsa_deg=aya_deg,
        cusps=cusps,
        planets=placements,
        significators=significators,
        ruling_planets=ruling_planets,
    )
