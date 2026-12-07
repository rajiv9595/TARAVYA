"""Single-pass Vedic Parashari analysis orchestrator (`VedicChartContext`)."""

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
from src.astro_engine.core.types import GeoLocation, JulianDayInfo, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.vedic.ashtakavarga import AshtakavargaResult, calculate_ashtakavarga
from src.astro_engine.vedic.config import VedicConfig
from src.astro_engine.vedic.constants import CLASSICAL_SEVEN_PLANETS, Rashi, rashi_from_longitude
from src.astro_engine.vedic.dashas import (
    VimshottariTimeline,
    YoginiTimeline,
    calculate_vimshottari_dasha,
    calculate_yogini_dasha,
)
from src.astro_engine.vedic.dignities import (
    CompoundRelation,
    PlanetDignity,
    build_panchadha_maitri_matrix,
    evaluate_all_dignities,
)
from src.astro_engine.vedic.matchmaking import ManglikAssessment, evaluate_manglik_dosha
from src.astro_engine.vedic.panchang import PanchangResult, calculate_panchang
from src.astro_engine.vedic.planets import (
    BhavaBoundaries,
    VedicPlanetState,
    calculate_vedic_planets,
)
from src.astro_engine.vedic.shadbala import ShadbalaResult, calculate_shadbala
from src.astro_engine.vedic.vargas import VargaChart, VargaDivision, build_all_shodashvargas
from src.astro_engine.vedic.yogas import DetectedYoga, evaluate_parashari_yogas


@dataclass(frozen=True, slots=True)
class VedicChartContext:
    """Complete single-pass Vedic Parashari chart computation bundle."""

    engine_version: str
    config: VedicConfig
    config_fingerprint: str
    localized_birth: LocalizedTimestamp
    julian_day: JulianDayInfo
    location: GeoLocation
    ayanamsa_deg: float
    lagna_longitude: float
    lagna_rashi: Rashi
    bhava_boundaries: BhavaBoundaries
    planets: dict[PlanetBody, VedicPlanetState]
    dignities: dict[PlanetBody, PlanetDignity]
    panchadha_maitri: dict[PlanetBody, dict[PlanetBody, CompoundRelation]]
    vargas: dict[VargaDivision, VargaChart]
    panchang: PanchangResult
    vimshottari: VimshottariTimeline
    yogini: YoginiTimeline
    ashtakavarga: AshtakavargaResult
    shadbala: ShadbalaResult
    yogas: tuple[DetectedYoga, ...]
    manglik: ManglikAssessment


def compute_vedic_chart(
    *,
    local_date: date,
    local_time: time,
    location: GeoLocation,
    config: VedicConfig,
    engine: EphemerisEngine,
    iana_timezone: str | None = None,
    dst_ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE,
    vimshottari_max_level: int = 4,
) -> VedicChartContext:
    """Compute a complete, zero-redundancy Vedic Parashari chart bundle."""
    if not config.ayanamsa.is_sidereal:
        raise InvalidAstroConfigError("Vedic Parashari chart requires a sidereal ayanamsa")

    zone = iana_timezone or resolve_iana_timezone(location.latitude, location.longitude)
    localized = local_to_utc(
        local_date,
        local_time,
        zone,
        ambiguity_policy=dst_ambiguity_policy,
    )
    return compute_vedic_chart_from_utc(
        utc_dt=localized.utc_datetime,
        localized_birth=localized,
        location=location,
        config=config,
        engine=engine,
        vimshottari_max_level=vimshottari_max_level,
    )


def compute_vedic_chart_from_utc(
    *,
    utc_dt: datetime,
    localized_birth: LocalizedTimestamp,
    location: GeoLocation,
    config: VedicConfig,
    engine: EphemerisEngine,
    vimshottari_max_level: int = 4,
) -> VedicChartContext:
    """Compute complete Vedic chart directly from a resolved UTC timestamp."""
    if not config.ayanamsa.is_sidereal:
        raise InvalidAstroConfigError("Vedic Parashari chart requires a sidereal ayanamsa")

    jd_info = engine.compute_julian_day_info(utc_dt)
    aya_deg = calculate_ayanamsa_ut(jd_info.jd_ut, ayanamsa=config.ayanamsa, engine=engine)

    lagna_lon, bhava_bounds, planet_states = calculate_vedic_planets(
        jd_info.jd_ut,
        location,
        ayanamsa=config.ayanamsa,
        node_type=config.node_type,
        bhava_system=config.bhava_system,
        combustion_orbs=config.combustion_orbs,
        stationary_thresholds=config.stationary_thresholds,
        graha_yuddha_orb_deg=config.graha_yuddha_orb_deg,
        engine=engine,
    )
    lagna_rashi = rashi_from_longitude(lagna_lon)
    dignities = evaluate_all_dignities(
        planet_states,
        node_dignity_rule=config.node_dignity_rule,
    )
    classical_rashis = {b: planet_states[b].rashi for b in CLASSICAL_SEVEN_PLANETS}
    maitri_matrix = build_panchadha_maitri_matrix(classical_rashis)
    vargas = build_all_shodashvargas(
        lagna_lon,
        planet_states,
        hora_rule=config.hora_rule,
    )
    panchang = calculate_panchang(
        jd_info.jd_ut,
        location,
        iana_timezone=localized_birth.iana_timezone,
        ayanamsa=config.ayanamsa,
        node_type=config.node_type,
        sunrise_convention=config.sunrise_convention,
        engine=engine,
    )
    moon_lon = planet_states[PlanetBody.MOON].longitude
    vimshottari = calculate_vimshottari_dasha(
        jd_info.jd_ut,
        moon_lon,
        year_length=config.dasha_year_length,
        max_level=vimshottari_max_level,
    )
    yogini = calculate_yogini_dasha(
        jd_info.jd_ut,
        moon_lon,
        year_length=config.dasha_year_length,
    )
    ashtakavarga = calculate_ashtakavarga(
        lagna_rashi,
        classical_rashis,
        shodhana_rule=config.shodhana_rule,
    )
    shadbala = calculate_shadbala(
        jd_info.jd_ut,
        jd_info.jd_tt,
        iana_timezone=localized_birth.iana_timezone,
        ayanamsa=config.ayanamsa,
        ayanamsa_offset_deg=aya_deg,
        node_type=config.node_type,
        planet_states=planet_states,
        dignities=dignities,
        varga_charts=vargas,
        bhava_boundaries=bhava_bounds,
        panchang=panchang,
        cheshta_method=config.cheshta_bala_method,
        abda_masa_rule=config.abda_masa_rule,
        engine=engine,
    )
    yogas = evaluate_parashari_yogas(lagna_rashi, planet_states, dignities)
    manglik = evaluate_manglik_dosha(
        lagna_rashi,
        planet_states,
        config=config.manglik_config,
    )

    return VedicChartContext(
        engine_version=ENGINE_VERSION,
        config=config,
        config_fingerprint=config.fingerprint(),
        localized_birth=localized_birth,
        julian_day=jd_info,
        location=location,
        ayanamsa_deg=aya_deg,
        lagna_longitude=lagna_lon,
        lagna_rashi=lagna_rashi,
        bhava_boundaries=bhava_bounds,
        planets=planet_states,
        dignities=dignities,
        panchadha_maitri=maitri_matrix,
        vargas=vargas,
        panchang=panchang,
        vimshottari=vimshottari,
        yogini=yogini,
        ashtakavarga=ashtakavarga,
        shadbala=shadbala,
        yogas=yogas,
        manglik=manglik,
    )
