"""Combined Vedic Prashna (Horary) and KP 1-249 / Moment Horary chart engine."""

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
from src.astro_engine.core.types import Ayanamsa, GeoLocation, JulianDayInfo, NodeType, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.kp.chart import KPChartContext, compute_kp_chart_from_utc
from src.astro_engine.kp.config import KPConfig
from src.astro_engine.kp.horary import KPHoraryChartContext, compute_kp_horary_chart_from_utc
from src.astro_engine.vedic.config import VedicConfig
from src.astro_engine.vedic.constants import Rashi, rashi_from_longitude
from src.astro_engine.vedic.dashas import (
    VimshottariPeriod,
    active_vimshottari_chain,
    calculate_vimshottari_dasha,
)
from src.astro_engine.vedic.dignities import PlanetDignity, evaluate_all_dignities
from src.astro_engine.vedic.panchang import PanchangResult, calculate_panchang
from src.astro_engine.vedic.planets import (
    BhavaBoundaries,
    VedicPlanetState,
    calculate_vedic_planets,
)
from src.astro_engine.vedic.vargas import VargaChart, VargaDivision, build_varga_chart


@dataclass(frozen=True, slots=True)
class PrashnaResult:
    """Query-moment Vedic Prashna paired with KP Horary (1..249) or Moment KP chart."""

    engine_version: str
    ayanamsa: Ayanamsa
    node_type: NodeType
    kp_horary_number: int | None
    localized_query: LocalizedTimestamp
    julian_day: JulianDayInfo
    location: GeoLocation
    ayanamsa_deg: float
    vedic_lagna_longitude: float
    vedic_lagna_rashi: Rashi
    bhava_boundaries: BhavaBoundaries
    planets: dict[PlanetBody, VedicPlanetState]
    dignities: dict[PlanetBody, PlanetDignity]
    d1: VargaChart
    d9: VargaChart
    panchang: PanchangResult
    active_vimshottari_chain: tuple[VimshottariPeriod, ...]
    kp_horary: KPHoraryChartContext | None
    kp_moment: KPChartContext | None


def compute_prashna_chart_from_utc(
    *,
    utc_dt: datetime,
    localized_query: LocalizedTimestamp,
    location: GeoLocation,
    engine: EphemerisEngine,
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI,
    node_type: NodeType = NodeType.MEAN,
    kp_horary_number: int | None = None,
) -> PrashnaResult:
    """Compute Vedic Prashna + KP Horary (or query-moment KP) from an exact UTC query."""
    if not ayanamsa.is_sidereal:
        raise InvalidAstroConfigError("Vedic/KP Prashna requires a sidereal ayanamsa")

    cfg = VedicConfig.parashari_reference(ayanamsa=ayanamsa, node_type=node_type)
    jd_info = engine.compute_julian_day_info(utc_dt)
    aya_deg = calculate_ayanamsa_ut(jd_info.jd_ut, ayanamsa=ayanamsa, engine=engine)

    lagna_lon, bhava_bounds, planet_states = calculate_vedic_planets(
        jd_info.jd_ut,
        location,
        ayanamsa=ayanamsa,
        node_type=node_type,
        bhava_system=cfg.bhava_system,
        combustion_orbs=cfg.combustion_orbs,
        stationary_thresholds=cfg.stationary_thresholds,
        graha_yuddha_orb_deg=cfg.graha_yuddha_orb_deg,
        engine=engine,
    )
    lagna_rashi = rashi_from_longitude(lagna_lon)
    dignities = evaluate_all_dignities(planet_states, node_dignity_rule=cfg.node_dignity_rule)
    d1 = build_varga_chart(VargaDivision.D1, lagna_lon, planet_states, hora_rule=cfg.hora_rule)
    d9 = build_varga_chart(VargaDivision.D9, lagna_lon, planet_states, hora_rule=cfg.hora_rule)
    panchang = calculate_panchang(
        jd_info.jd_ut,
        location,
        iana_timezone=localized_query.iana_timezone,
        ayanamsa=ayanamsa,
        node_type=node_type,
        sunrise_convention=cfg.sunrise_convention,
        engine=engine,
        include_almanac=True,
    )
    dashas = calculate_vimshottari_dasha(
        jd_info.jd_ut,
        planet_states[PlanetBody.MOON].longitude,
        year_length=cfg.dasha_year_length,
        max_level=3,
    )
    active_chain = active_vimshottari_chain(dashas, jd_info.jd_ut)

    kp_cfg = KPConfig.kp_reference(ayanamsa=ayanamsa, node_type=node_type)
    kp_horary: KPHoraryChartContext | None = None
    kp_moment: KPChartContext | None = None
    if kp_horary_number is not None:
        kp_horary = compute_kp_horary_chart_from_utc(
            horary_number=kp_horary_number,
            utc_dt=utc_dt,
            localized_query=localized_query,
            location=location,
            config=kp_cfg,
            engine=engine,
        )
    else:
        kp_moment = compute_kp_chart_from_utc(
            utc_dt=utc_dt,
            localized_birth=localized_query,
            location=location,
            config=kp_cfg,
            engine=engine,
        )

    return PrashnaResult(
        engine_version=ENGINE_VERSION,
        ayanamsa=ayanamsa,
        node_type=node_type,
        kp_horary_number=kp_horary_number,
        localized_query=localized_query,
        julian_day=jd_info,
        location=location,
        ayanamsa_deg=aya_deg,
        vedic_lagna_longitude=lagna_lon,
        vedic_lagna_rashi=lagna_rashi,
        bhava_boundaries=bhava_bounds,
        planets=planet_states,
        dignities=dignities,
        d1=d1,
        d9=d9,
        panchang=panchang,
        active_vimshottari_chain=active_chain,
        kp_horary=kp_horary,
        kp_moment=kp_moment,
    )


def compute_prashna_chart(
    *,
    local_date: date,
    local_time: time,
    location: GeoLocation,
    engine: EphemerisEngine,
    iana_timezone: str | None = None,
    dst_ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE,
    ayanamsa: Ayanamsa = Ayanamsa.LAHIRI,
    node_type: NodeType = NodeType.MEAN,
    kp_horary_number: int | None = None,
) -> PrashnaResult:
    """Compute Vedic Prashna + KP Horary from query local date/time & coordinates."""
    zone = iana_timezone or resolve_iana_timezone(location.latitude, location.longitude)
    localized = local_to_utc(
        local_date,
        local_time,
        zone,
        ambiguity_policy=dst_ambiguity_policy,
    )
    return compute_prashna_chart_from_utc(
        utc_dt=localized.utc_datetime,
        localized_query=localized,
        location=location,
        engine=engine,
        ayanamsa=ayanamsa,
        node_type=node_type,
        kp_horary_number=kp_horary_number,
    )
