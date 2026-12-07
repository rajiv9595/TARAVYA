"""Single-pass Jaimini Sutras analysis orchestrator (`JaiminiChartContext`)."""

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
from src.astro_engine.jaimini.aspects import ArgalaEntry, calculate_argala, rashi_drishti_targets
from src.astro_engine.jaimini.config import JaiminiConfig
from src.astro_engine.jaimini.dashas import CharaDashaTimeline, calculate_chara_dasha
from src.astro_engine.jaimini.karakas import CharaKarakasResult, calculate_chara_karakas
from src.astro_engine.jaimini.padas import ArudhaPadasResult, calculate_arudha_padas
from src.astro_engine.vedic.constants import VEDIC_NINE_PLANETS, Rashi, rashi_from_longitude


@dataclass(frozen=True, slots=True)
class JaiminiChartContext:
    """Complete single-pass Jaimini Sutras chart bundle."""

    engine_version: str
    config: JaiminiConfig
    config_fingerprint: str
    localized_birth: LocalizedTimestamp
    julian_day: JulianDayInfo
    location: GeoLocation
    ayanamsa_deg: float
    lagna_longitude: float
    lagna_rashi: Rashi
    planet_longitudes: dict[PlanetBody, float]
    planet_rashis: dict[PlanetBody, Rashi]
    chara_karakas: CharaKarakasResult
    arudha_padas: ArudhaPadasResult
    chara_dasha: CharaDashaTimeline
    rashi_drishti: dict[Rashi, tuple[Rashi, ...]]
    argala_from_lagna: tuple[ArgalaEntry, ...]
    argala_from_karakamsha: tuple[ArgalaEntry, ...]


def compute_jaimini_chart(
    *,
    local_date: date,
    local_time: time,
    location: GeoLocation,
    config: JaiminiConfig,
    engine: EphemerisEngine,
    iana_timezone: str | None = None,
    dst_ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE,
    include_antardasha: bool = True,
) -> JaiminiChartContext:
    """Compute complete Jaimini chart from local birth event and coordinates."""
    if not config.ayanamsa.is_sidereal:
        raise InvalidAstroConfigError("Jaimini chart requires a sidereal ayanamsa")

    zone = iana_timezone or resolve_iana_timezone(location.latitude, location.longitude)
    localized = local_to_utc(
        local_date,
        local_time,
        zone,
        ambiguity_policy=dst_ambiguity_policy,
    )
    return compute_jaimini_chart_from_utc(
        utc_dt=localized.utc_datetime,
        localized_birth=localized,
        location=location,
        config=config,
        engine=engine,
        include_antardasha=include_antardasha,
    )


def compute_jaimini_chart_from_utc(
    *,
    utc_dt: datetime,
    localized_birth: LocalizedTimestamp,
    location: GeoLocation,
    config: JaiminiConfig,
    engine: EphemerisEngine,
    include_antardasha: bool = True,
) -> JaiminiChartContext:
    """Compute complete Jaimini chart directly from a resolved UTC datetime."""
    if not config.ayanamsa.is_sidereal:
        raise InvalidAstroConfigError("Jaimini chart requires a sidereal ayanamsa")

    jd_info = engine.compute_julian_day_info(utc_dt)
    aya_deg = calculate_ayanamsa_ut(jd_info.jd_ut, ayanamsa=config.ayanamsa, engine=engine)
    houses = engine.calculate_houses_ut(
        jd_info.jd_ut,
        location,
        house_system=HouseSystem.WHOLE_SIGN,
        ayanamsa=config.ayanamsa,
    )
    lagna_rashi = rashi_from_longitude(houses.ascendant)

    planet_longitudes: dict[PlanetBody, float] = {}
    planet_rashis: dict[PlanetBody, Rashi] = {}
    for body in VEDIC_NINE_PLANETS:
        pos = engine.calculate_planet_position(
            jd_info.jd_ut,
            body,
            ayanamsa=config.ayanamsa,
            node_type=config.node_type,
        )
        planet_longitudes[body] = pos.longitude
        planet_rashis[body] = rashi_from_longitude(pos.longitude)

    karakas = calculate_chara_karakas(planet_longitudes, scheme=config.karaka_scheme)
    padas = calculate_arudha_padas(
        lagna_rashi,
        planet_longitudes,
        dual_lord_rule=config.arudha_dual_lord_rule,
        exception_rule=config.arudha_exception_rule,
    )
    chara_dasha = calculate_chara_dasha(
        jd_info.jd_ut,
        lagna_rashi,
        planet_longitudes,
        rule=config.chara_dasha_rule,
        year_length=config.dasha_year_length,
        include_antardasha=include_antardasha,
    )
    rashi_drishti = {r: rashi_drishti_targets(r) for r in Rashi}
    argala_lagna = calculate_argala(lagna_rashi, planet_rashis)
    argala_karakamsha = calculate_argala(karakas.karakamsha_rashi, planet_rashis)

    return JaiminiChartContext(
        engine_version=ENGINE_VERSION,
        config=config,
        config_fingerprint=config.fingerprint(),
        localized_birth=localized_birth,
        julian_day=jd_info,
        location=location,
        ayanamsa_deg=aya_deg,
        lagna_longitude=houses.ascendant,
        lagna_rashi=lagna_rashi,
        planet_longitudes=planet_longitudes,
        planet_rashis=planet_rashis,
        chara_karakas=karakas,
        arudha_padas=padas,
        chara_dasha=chara_dasha,
        rashi_drishti=rashi_drishti,
        argala_from_lagna=argala_lagna,
        argala_from_karakamsha=argala_karakamsha,
    )
