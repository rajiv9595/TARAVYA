"""Deterministic 6-layer Sumuhurtam search orchestrator & 4-tier verdict engine."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Final, Literal
from zoneinfo import ZoneInfo

from src.astro_engine.core.ayanamsa import calculate_ayanamsa_ut
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.houses import calculate_houses
from src.astro_engine.core.julian import jd_ut_to_datetime_utc
from src.astro_engine.core.root_finding import bisect_root, wrap_signed_degrees
from src.astro_engine.core.timezone import (
    DstAmbiguityPolicy,
    local_to_utc,
    resolve_iana_timezone,
)
from src.astro_engine.core.types import (
    Ayanamsa,
    GeoLocation,
    HouseSystem,
    NodeType,
    PlanetBody,
    normalize_degrees,
)
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.muhurta.events import (
    MUHURTA_EVENT_RULES,
    VARA_DISPLAY_NAMES,
    MacroCalendarAudit,
    MuhurtaDailyOverview,
    MuhurtaEventRule,
    MuhurtaEventType,
    MuhurtaKundliSnapshot,
    MuhurtaPlanetSnapshot,
    MuhurtaScorecard,
    MuhurtaSearchConfig,
    MuhurtaSearchResult,
    MuhurtaSearchSummary,
    MuhurtaVerdict,
    MuhurtaWindow,
    NatalCompatibilityInput,
)
from src.astro_engine.muhurta.layers import (
    classify_window_verdict,
    evaluate_lagna_shuddhi_layer,
    evaluate_macro_calendar_layer,
    evaluate_mahadosha_layer,
    evaluate_micro_boosters_layer,
    evaluate_panchanga_shuddhi_layer,
    evaluate_partner_compatibility,
    tithi_class_from_number,
)
from src.astro_engine.muhurta.slicer import CandidateSlice, slice_day_candidate_windows
from src.astro_engine.vedic.almanac import (
    LunarCalendarInfo,
    PanchangAlmanac,
    compute_panchang_almanac,
)
from src.astro_engine.vedic.config import (
    CombustionOrbs,
    HoraRule,
)
from src.astro_engine.vedic.constants import (
    VEDIC_NINE_PLANETS,
    Rashi,
    circular_distance_deg,
    degree_in_sign,
    nakshatra_and_pada_from_longitude,
    rashi_from_longitude,
    sign_index_from_longitude,
    whole_sign_house,
)
from src.astro_engine.vedic.panchang import (
    TITHI_NAMES,
    YOGA_NAMES,
    KaranaInfo,
    PanchangResult,
    TithiInfo,
    Vara,
    YogaInfo,
    calculate_panchang,
    compute_karana,
    compute_tithi,
    compute_yoga,
)
from src.astro_engine.vedic.vargas import VargaDivision, calculate_varga_sign_and_degree

MAX_SEARCH_DAYS: Final[int] = 60

_VERDICT_PRIORITY: Final[dict[MuhurtaVerdict, int]] = {
    MuhurtaVerdict.MOST_FAVOURABLE: 0,
    MuhurtaVerdict.FAVOURABLE: 1,
    MuhurtaVerdict.CAUTION: 2,
    MuhurtaVerdict.NOT_CONSIDERABLE: 3,
}

_LUNAR_MASA_NAMES: Final[tuple[str, ...]] = (
    "Chaitra",
    "Vaishakha",
    "Jyeshtha",
    "Ashadha",
    "Shravana",
    "Bhadrapada",
    "Ashwin",
    "Kartika",
    "Margashirsha",
    "Pausha",
    "Magha",
    "Phalguna",
)
_RITUS: Final[tuple[str, ...]] = (
    "Vasanta",
    "Grishma",
    "Varsha",
    "Sharad",
    "Hemanta",
    "Shishira",
)
_DEFAULT_ORBS: Final[CombustionOrbs] = CombustionOrbs()


@dataclass(frozen=True, slots=True)
class _SynodicBracket:
    prev_amavasya_jd: float
    next_amavasya_jd: float
    amanta_masa: str
    amanta_idx: int
    is_adhika: bool


def _resolve_synodic_bracket(
    jd_ut: float,
    *,
    tithi_idx: int,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
    cache: list[_SynodicBracket],
) -> _SynodicBracket:
    """Resolve and cache Amavasya boundaries across consecutive days in the same lunar month."""
    for item in cache:
        if item.prev_amavasya_jd - 1e-4 <= jd_ut < item.next_amavasya_jd + 1e-4:
            return item

    def diff_deg(t: float) -> float:
        sun_l = engine.calculate_planet_position(
            t, PlanetBody.SUN, ayanamsa=ayanamsa, node_type=node_type
        ).longitude
        moon_l = engine.calculate_planet_position(
            t, PlanetBody.MOON, ayanamsa=ayanamsa, node_type=node_type
        ).longitude
        return normalize_degrees(moon_l - sun_l)

    approx_prev = jd_ut - (tithi_idx * (29.530588 / 30.0))
    prev_ama = bisect_root(
        lambda t: wrap_signed_degrees(diff_deg(t)),
        approx_prev - 3.0,
        approx_prev + 3.0,
        tol_x=1e-6,
    )
    approx_next = jd_ut + ((30 - tithi_idx) * (29.530588 / 30.0))
    next_ama = bisect_root(
        lambda t: wrap_signed_degrees(diff_deg(t)),
        approx_next - 3.0,
        approx_next + 3.0,
        tol_x=1e-6,
    )

    sun_prev_sign = sign_index_from_longitude(
        engine.calculate_planet_position(
            prev_ama + 1e-4, PlanetBody.SUN, ayanamsa=ayanamsa, node_type=node_type
        ).longitude
    )
    sun_next_sign = sign_index_from_longitude(
        engine.calculate_planet_position(
            next_ama + 1e-4, PlanetBody.SUN, ayanamsa=ayanamsa, node_type=node_type
        ).longitude
    )
    is_adhika = sun_prev_sign == sun_next_sign
    amanta_idx = (sun_prev_sign + 1) % 12
    bracket = _SynodicBracket(
        prev_amavasya_jd=prev_ama,
        next_amavasya_jd=next_ama,
        amanta_masa=_LUNAR_MASA_NAMES[amanta_idx],
        amanta_idx=amanta_idx,
        is_adhika=is_adhika,
    )
    cache.append(bracket)
    return bracket


def _light_lunar_info_at(
    jd_ut: float,
    *,
    local_date: date,
    tithi_number: int,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
    cache: list[_SynodicBracket],
) -> LunarCalendarInfo:
    bracket = _resolve_synodic_bracket(
        jd_ut,
        tithi_idx=tithi_number - 1,
        ayanamsa=ayanamsa,
        node_type=node_type,
        engine=engine,
        cache=cache,
    )
    purnimanta = (
        bracket.amanta_masa
        if tithi_number <= 15
        else _LUNAR_MASA_NAMES[(bracket.amanta_idx + 1) % 12]
    )
    sun_sid = engine.calculate_planet_position(
        jd_ut, PlanetBody.SUN, ayanamsa=ayanamsa, node_type=node_type
    ).longitude
    moon_sid = engine.calculate_planet_position(
        jd_ut, PlanetBody.MOON, ayanamsa=ayanamsa, node_type=node_type
    ).longitude
    sun_trop = engine.calculate_planet_position(
        jd_ut, PlanetBody.SUN, ayanamsa=Ayanamsa.TROPICAL, node_type=node_type
    ).longitude
    ayana: Literal["Uttarayana", "Dakshinayana"] = (
        "Uttarayana" if (sun_trop >= 270.0 or sun_trop < 90.0) else "Dakshinayana"
    )
    chaitra_year = (
        local_date.year - 1
        if (local_date.month <= 2 or (local_date.month <= 4 and bracket.amanta_idx >= 9))
        else local_date.year
    )
    shaka = chaitra_year - 78
    return LunarCalendarInfo(
        amanta_masa=bracket.amanta_masa,
        purnimanta_masa=purnimanta,
        is_adhika_masa=bracket.is_adhika,
        ayana=ayana,
        ritu=_RITUS[bracket.amanta_idx // 2],
        sun_rashi=rashi_from_longitude(sun_sid),
        moon_rashi=rashi_from_longitude(moon_sid),
        shaka_samvat=shaka,
        vikram_samvat=shaka + 135,
        samvatsara="",
    )


def _macro_at_instant(
    *,
    jd_ut: float,
    local_date: date,
    rule: MuhurtaEventRule,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
    cache: list[_SynodicBracket],
) -> tuple[MacroCalendarAudit, TithiInfo, float, int, str, YogaInfo, KaranaInfo]:
    sun_p = engine.calculate_planet_position(
        jd_ut, PlanetBody.SUN, ayanamsa=ayanamsa, node_type=node_type
    )
    moon_p = engine.calculate_planet_position(
        jd_ut, PlanetBody.MOON, ayanamsa=ayanamsa, node_type=node_type
    )
    jup_p = engine.calculate_planet_position(
        jd_ut, PlanetBody.JUPITER, ayanamsa=ayanamsa, node_type=node_type
    )
    ven_p = engine.calculate_planet_position(
        jd_ut, PlanetBody.VENUS, ayanamsa=ayanamsa, node_type=node_type
    )
    tithi = compute_tithi(sun_p.longitude, moon_p.longitude)
    nak, _, _ = nakshatra_and_pada_from_longitude(moon_p.longitude)
    yoga = compute_yoga(sun_p.longitude, moon_p.longitude)
    karana = compute_karana(sun_p.longitude, moon_p.longitude)
    lunar_info = _light_lunar_info_at(
        jd_ut,
        local_date=local_date,
        tithi_number=tithi.number,
        ayanamsa=ayanamsa,
        node_type=node_type,
        engine=engine,
        cache=cache,
    )
    macro = evaluate_macro_calendar_layer(
        rule=rule,
        lunar_info=lunar_info,
        tithi_number=tithi.number,
        sun_longitude=sun_p.longitude,
        jupiter_longitude=jup_p.longitude,
        venus_longitude=ven_p.longitude,
        venus_is_retrograde=ven_p.is_retrograde,
    )
    return macro, tithi, moon_p.longitude, nak.number, nak.name, yoga, karana


@dataclass(frozen=True, slots=True)
class _SunriseLimbs:
    tithi: TithiInfo
    nak_number: int
    nak_name: str
    yoga: YogaInfo
    karana: KaranaInfo


def _check_full_day_blockers(
    *,
    day_panchang: PanchangResult,
    local_date: date,
    rule: MuhurtaEventRule,
    partners: tuple[NatalCompatibilityInput, ...],
    config: MuhurtaSearchConfig,
    engine: EphemerisEngine,
    cache: list[_SynodicBracket],
) -> tuple[bool, MacroCalendarAudit, tuple[str, ...], _SunriseLimbs]:
    """Determine if a fatal blocker holds across the ENTIRE ``[sunrise, next_sunrise)`` span.

    Guard 4 compliance: Never skips a day when Tithi, Nakshatra, Moon Rashi, or Macro state
    transitions mid-day out of an adverse state.
    """
    macro_sr, tithi_sr_info, moon_sr, nak_sr, nak_sr_name, yoga_sr, karana_sr = _macro_at_instant(
        jd_ut=day_panchang.sunrise_jd_ut + 1e-4,
        local_date=local_date,
        rule=rule,
        ayanamsa=config.ayanamsa,
        node_type=config.node_type,
        engine=engine,
        cache=cache,
    )
    sunrise_limbs = _SunriseLimbs(
        tithi=tithi_sr_info,
        nak_number=nak_sr,
        nak_name=nak_sr_name,
        yoga=yoga_sr,
        karana=karana_sr,
    )
    if config.include_rejected_windows:
        return False, macro_sr, (), sunrise_limbs

    macro_nsr, tithi_nsr_info, moon_nsr, nak_nsr, _, _, _ = _macro_at_instant(
        jd_ut=day_panchang.next_sunrise_jd_ut - 1e-4,
        local_date=local_date,
        rule=rule,
        ayanamsa=config.ayanamsa,
        node_type=config.node_type,
        engine=engine,
        cache=cache,
    )
    tithi_sr = tithi_sr_info.number
    tithi_nsr = tithi_nsr_info.number

    reasons: list[str] = []

    if day_panchang.vara in rule.blocked_varas:
        vara_label = VARA_DISPLAY_NAMES[day_panchang.vara]
        reasons.append(f"Inauspicious weekday ({vara_label}) blocked for {rule.sanskrit_name}")

    # Only skip for Macro if fatal Macro blockers hold at BOTH sunrise and next_sunrise.
    if macro_sr.fatal_reasons and macro_nsr.fatal_reasons:
        reasons.extend(macro_sr.fatal_reasons)

    # Constant-day Tithi check.
    if tithi_sr == tithi_nsr:
        tc = tithi_class_from_number(tithi_sr)
        if tc in rule.blocked_tithi_classes or tithi_sr in rule.blocked_tithis:
            reasons.append(f"Full-day blocked Tithi ({tc.value})")

    # Constant-day Nakshatra check (event suitability & Tarabala).
    if nak_sr == nak_nsr:
        if nak_sr not in rule.allowed_nakshatras:
            reasons.append(f"Full-day unsuitable Nakshatra (#{nak_sr})")
        for partner in partners:
            c_res = evaluate_partner_compatibility(
                natal=partner,
                muhurta_moon_longitude=moon_sr,
                muhurta_lagna_rashi=None,
            )
            for msg in c_res.fatal_reasons:
                if "Tarabala" in msg:
                    reasons.append(msg)

    # Constant-day Moon Rashi check (Chandrashtama & Sagraha Chandra all day).
    moon_rashi_sr = rashi_from_longitude(moon_sr)
    if moon_rashi_sr == rashi_from_longitude(moon_nsr):
        for partner in partners:
            c_res = evaluate_partner_compatibility(
                natal=partner,
                muhurta_moon_longitude=moon_sr,
                muhurta_lagna_rashi=None,
            )
            for msg in c_res.fatal_reasons:
                if "Chandrashtama" in msg:
                    reasons.append(msg)

        sr_jd = day_panchang.sunrise_jd_ut + 1e-4
        nsr_jd = day_panchang.next_sunrise_jd_ut - 1e-4
        for mal in (
            PlanetBody.SUN,
            PlanetBody.MARS,
            PlanetBody.SATURN,
            PlanetBody.RAHU,
            PlanetBody.KETU,
        ):
            m_sr = rashi_from_longitude(
                engine.calculate_planet_position(
                    sr_jd, mal, ayanamsa=config.ayanamsa, node_type=config.node_type
                ).longitude
            )
            m_nsr = rashi_from_longitude(
                engine.calculate_planet_position(
                    nsr_jd, mal, ayanamsa=config.ayanamsa, node_type=config.node_type
                ).longitude
            )
            if m_sr == moon_rashi_sr and m_nsr == moon_rashi_sr:
                reasons.append(f"Full-day Sagraha Chandra (Moon conjoined {mal.value.title()})")

    dedup_reasons = tuple(dict.fromkeys(reasons))
    return bool(dedup_reasons), macro_sr, dedup_reasons, sunrise_limbs


def _degree_within_slice_lagna(
    jd_ut: float,
    *,
    lagna_rashi: Rashi,
    location: GeoLocation,
    ayanamsa: Ayanamsa,
    engine: EphemerisEngine,
) -> float:
    asc = calculate_houses(
        jd_ut,
        location,
        house_system=HouseSystem.WHOLE_SIGN,
        ayanamsa=ayanamsa,
        engine=engine,
    ).ascendant
    base = float((int(lagna_rashi) - 1) * 30)
    prog = wrap_signed_degrees(asc - base)
    if prog < 0.0:
        return 0.0 if abs(prog) < 1.0 else min(30.0, prog + 30.0)
    return min(30.0, prog)


def _evaluate_candidate_slice(
    *,
    cand: CandidateSlice,
    local_date: date,
    vara: Vara,
    sunset_jd_ut: float,
    almanac: PanchangAlmanac,
    rule: MuhurtaEventRule,
    partners: tuple[NatalCompatibilityInput, ...],
    location: GeoLocation,
    tz: ZoneInfo,
    config: MuhurtaSearchConfig,
    engine: EphemerisEngine,
) -> MuhurtaWindow:
    mid_jd = cand.midpoint_jd
    lagna_lon = calculate_houses(
        mid_jd,
        location,
        house_system=HouseSystem.WHOLE_SIGN,
        ayanamsa=config.ayanamsa,
        engine=engine,
    ).ascendant
    lagna_rashi = rashi_from_longitude(lagna_lon)
    d9_lagna_rashi, _, _, _ = calculate_varga_sign_and_degree(
        lagna_lon,
        VargaDivision.D9,
        hora_rule=HoraRule.PARASHARI,
    )

    raw_positions = {
        body: engine.calculate_planet_position(
            mid_jd,
            body,
            ayanamsa=config.ayanamsa,
            node_type=config.node_type,
        )
        for body in VEDIC_NINE_PLANETS
    }
    planet_longitudes = {body: raw_positions[body].longitude for body in VEDIC_NINE_PLANETS}
    sun_lon = planet_longitudes[PlanetBody.SUN]
    moon_lon = planet_longitudes[PlanetBody.MOON]
    jup_lon = planet_longitudes[PlanetBody.JUPITER]
    ven_lon = planet_longitudes[PlanetBody.VENUS]
    ven_retro = raw_positions[PlanetBody.VENUS].is_retrograde

    tithi_info = compute_tithi(sun_lon, moon_lon)
    nak_meta, _, _ = nakshatra_and_pada_from_longitude(moon_lon)
    yoga_info = compute_yoga(sun_lon, moon_lon)
    karana_info = compute_karana(sun_lon, moon_lon)

    macro_audit = evaluate_macro_calendar_layer(
        rule=rule,
        lunar_info=almanac.lunar_calendar,
        tithi_number=tithi_info.number,
        sun_longitude=sun_lon,
        jupiter_longitude=jup_lon,
        venus_longitude=ven_lon,
        venus_is_retrograde=ven_retro,
    )
    panchanga_audit = evaluate_panchanga_shuddhi_layer(
        rule=rule,
        vara=vara,
        tithi_number=tithi_info.number,
        tithi_name=tithi_info.name,
        paksha=tithi_info.paksha,
        nakshatra=nak_meta,
        yoga_number=yoga_info.number,
        yoga_name=yoga_info.name,
        karana_name=karana_info.name,
    )
    compat_audits = tuple(
        evaluate_partner_compatibility(
            natal=partner,
            muhurta_moon_longitude=moon_lon,
            muhurta_lagna_rashi=lagna_rashi,
        )
        for partner in partners
    )
    lagna_audit = evaluate_lagna_shuddhi_layer(
        rule=rule,
        lagna_longitude=lagna_lon,
        planet_longitudes=planet_longitudes,
        vara=vara,
        tithi_number=tithi_info.number,
        nakshatra_number=nak_meta.number,
    )
    mahadosha_audit = evaluate_mahadosha_layer(
        lagna_longitude=lagna_lon,
        planet_longitudes=planet_longitudes,
    )
    bhaga_bounds = (
        (cand.pushkara_bhaga_span.start_utc, cand.pushkara_bhaga_span.end_utc)
        if cand.pushkara_bhaga_span is not None
        else None
    )
    boosters_audit = evaluate_micro_boosters_layer(
        rule=rule,
        start_jd=cand.start_jd,
        end_jd=cand.end_jd,
        midpoint_jd=mid_jd,
        lagna_longitude=lagna_lon,
        abhijit_muhurta=almanac.abhijit_muhurta,
        choghadiyas=almanac.choghadiyas,
        horas=almanac.horas,
        pushkara_bhaga_window=bhaga_bounds,
    )

    verdict, cautions, disqualifiers, all_boosters = classify_window_verdict(
        macro=macro_audit,
        panchanga=panchanga_audit,
        compatibilities=compat_audits,
        lagna=lagna_audit,
        mahadosha=mahadosha_audit,
        boosters=boosters_audit,
        timing_blockers=cand.timing_blockers,
    )

    start_utc = jd_ut_to_datetime_utc(cand.start_jd)
    end_utc = jd_ut_to_datetime_utc(cand.end_jd)
    mid_utc = jd_ut_to_datetime_utc(mid_jd)
    period: Literal["day", "night"] = "day" if mid_jd < sunset_jd_ut else "night"

    # Skip extra start/end ascendant and Kundli snapshot calculations on slices omitted from output.
    omit_from_output = (
        verdict == MuhurtaVerdict.NOT_CONSIDERABLE and not config.include_rejected_windows
    ) or (verdict == MuhurtaVerdict.CAUTION and not config.include_caution_windows)

    if omit_from_output:
        aya_deg = 0.0
        start_deg = 0.0
        end_deg = 0.0
        planet_snaps: tuple[MuhurtaPlanetSnapshot, ...] = ()
    else:
        aya_deg = calculate_ayanamsa_ut(mid_jd, ayanamsa=config.ayanamsa, engine=engine)
        start_deg = _degree_within_slice_lagna(
            cand.start_jd + 1e-6,
            lagna_rashi=lagna_rashi,
            location=location,
            ayanamsa=config.ayanamsa,
            engine=engine,
        )
        end_deg = _degree_within_slice_lagna(
            cand.end_jd - 1e-6,
            lagna_rashi=lagna_rashi,
            location=location,
            ayanamsa=config.ayanamsa,
            engine=engine,
        )
        if end_deg < start_deg and abs(30.0 - end_deg) < 1.0:
            end_deg = 30.0

        snaps: list[MuhurtaPlanetSnapshot] = []
        for body in VEDIC_NINE_PLANETS:
            pos = raw_positions[body]
            p_sign = rashi_from_longitude(pos.longitude)
            p_nak, p_pada, _ = nakshatra_and_pada_from_longitude(pos.longitude)
            orb = _DEFAULT_ORBS.orb_for(body, is_retrograde=pos.is_retrograde)
            is_comb = (
                (circular_distance_deg(pos.longitude, sun_lon) <= orb) if orb is not None else False
            )
            snaps.append(
                MuhurtaPlanetSnapshot(
                    body=body,
                    rashi=p_sign,
                    whole_sign_house=whole_sign_house(p_sign, lagna_rashi),
                    degree_in_sign=round(degree_in_sign(pos.longitude), 4),
                    nakshatra_name=p_nak.name,
                    pada=p_pada,
                    is_retrograde=pos.is_retrograde,
                    is_combust=is_comb,
                )
            )
        planet_snaps = tuple(snaps)

    return MuhurtaWindow(
        start_utc=start_utc,
        end_utc=end_utc,
        start_local_iso=start_utc.astimezone(tz).isoformat(),
        end_local_iso=end_utc.astimezone(tz).isoformat(),
        local_date=local_date,
        duration_minutes=round((cand.end_jd - cand.start_jd) * 1440.0, 2),
        period=period,
        verdict=verdict,
        lagna_rashi=lagna_rashi,
        lagna_start_deg_in_sign=round(start_deg, 3),
        lagna_end_deg_in_sign=round(end_deg, 3),
        d9_lagna_rashi=d9_lagna_rashi,
        panchaka_rahita=lagna_audit.panchaka_rahita,
        pushkara_navamsha=boosters_audit.pushkara_navamsha,
        pushkara_bhaga=boosters_audit.pushkara_bhaga,
        cautions=cautions,
        disqualifiers=disqualifiers,
        boosters=all_boosters,
        scorecard=MuhurtaScorecard(
            layer_1_macro=macro_audit,
            layer_2_panchanga=panchanga_audit,
            layer_3_compatibility=compat_audits,
            layer_4_lagna=lagna_audit,
            layer_5_mahadosha=mahadosha_audit,
            layer_6_boosters=boosters_audit,
        ),
        kundli_snapshot=MuhurtaKundliSnapshot(
            midpoint_utc=mid_utc,
            ayanamsa_deg=round(aya_deg, 6),
            d1_lagna_rashi=lagna_rashi,
            d1_lagna_longitude=round(lagna_lon, 6),
            d9_lagna_rashi=d9_lagna_rashi,
            planets=planet_snaps,
        ),
    )


def find_sumuhurtam(
    *,
    event_type: MuhurtaEventType,
    from_date: date,
    to_date: date,
    location: GeoLocation,
    engine: EphemerisEngine,
    iana_timezone: str | None = None,
    config: MuhurtaSearchConfig | None = None,
    primary_natal: NatalCompatibilityInput | None = None,
    secondary_natal: NatalCompatibilityInput | None = None,
) -> MuhurtaSearchResult:
    """Compute ranked Sumuhurtam windows & calendar verdicts across ``[from_date, to_date]``."""
    if from_date > to_date:
        raise ValueError(f"from_date ({from_date}) must be <= to_date ({to_date})")
    total_days = (to_date - from_date).days + 1
    if total_days > MAX_SEARCH_DAYS:
        raise ValueError(
            f"Muhurta search range cannot exceed {MAX_SEARCH_DAYS} days (requested {total_days})"
        )

    runtime_cfg = config or MuhurtaSearchConfig()
    if not runtime_cfg.ayanamsa.is_sidereal:
        raise InvalidAstroConfigError("Muhurta calculation requires a sidereal ayanamsa")
    if runtime_cfg.min_window_minutes < 1:
        raise ValueError(f"min_window_minutes must be >= 1, got {runtime_cfg.min_window_minutes}")

    zone_name = iana_timezone or resolve_iana_timezone(location.latitude, location.longitude)
    tz = ZoneInfo(zone_name)
    rule = MUHURTA_EVENT_RULES[event_type]

    partner_list: list[NatalCompatibilityInput] = []
    if primary_natal is not None:
        partner_list.append(primary_natal)
    if secondary_natal is not None:
        partner_list.append(secondary_natal)
    partners = tuple(partner_list)

    synodic_cache: list[_SynodicBracket] = []
    all_returned_windows: list[MuhurtaWindow] = []
    daily_overviews: list[MuhurtaDailyOverview] = []

    total_not_considerable_windows = 0

    for day_offset in range(total_days):
        cur_date = from_date + timedelta(days=day_offset)
        noon_loc = local_to_utc(
            cur_date,
            time(12, 0),
            zone_name,
            ambiguity_policy=DstAmbiguityPolicy.EARLIER,
        )
        noon_jd = engine.compute_julian_day_info(noon_loc.utc_datetime).jd_ut
        day_panchang = calculate_panchang(
            noon_jd,
            location,
            iana_timezone=zone_name,
            ayanamsa=runtime_cfg.ayanamsa,
            node_type=runtime_cfg.node_type,
            sunrise_convention=runtime_cfg.sunrise_convention,
            engine=engine,
            include_almanac=False,
        )

        skip_day, macro_sr, full_day_reasons, sr_limbs = _check_full_day_blockers(
            day_panchang=day_panchang,
            local_date=cur_date,
            rule=rule,
            partners=partners,
            config=runtime_cfg,
            engine=engine,
            cache=synodic_cache,
        )

        if skip_day:
            daily_overviews.append(
                MuhurtaDailyOverview(
                    local_date=cur_date,
                    best_verdict=MuhurtaVerdict.NOT_CONSIDERABLE,
                    window_count=0,
                    most_favourable_count=0,
                    favourable_count=0,
                    caution_count=0,
                    vara=day_panchang.vara,
                    vara_name=VARA_DISPLAY_NAMES[day_panchang.vara],
                    tithi_number=sr_limbs.tithi.number,
                    tithi_name=sr_limbs.tithi.name,
                    paksha=sr_limbs.tithi.paksha,
                    nakshatra_number=sr_limbs.nak_number,
                    nakshatra_name=sr_limbs.nak_name,
                    yoga_name=sr_limbs.yoga.name,
                    karana_name=sr_limbs.karana.name,
                    macro_flags=macro_sr.active_flags,
                    top_reasons=full_day_reasons[:3],
                )
            )
            continue

        local_sunrise_date = day_panchang.sunrise_utc.astimezone(tz).date()
        sun_weekday_idx = (local_sunrise_date.weekday() + 1) % 7
        almanac = compute_panchang_almanac(
            day_panchang.sunrise_jd_ut + 1e-4,
            location,
            sunrise_jd=day_panchang.sunrise_jd_ut,
            sunset_jd=day_panchang.sunset_jd_ut,
            next_sunrise_jd=day_panchang.next_sunrise_jd_ut,
            iana_timezone=zone_name,
            sun_weekday_idx=sun_weekday_idx,
            vara_lord=day_panchang.vara_lord,
            ayanamsa=runtime_cfg.ayanamsa,
            node_type=runtime_cfg.node_type,
            sunrise_convention=runtime_cfg.sunrise_convention,
            engine=engine,
            tithi_names=TITHI_NAMES,
            yoga_names=YOGA_NAMES,
        )

        candidates = slice_day_candidate_windows(
            sunrise_jd=day_panchang.sunrise_jd_ut,
            sunset_jd=day_panchang.sunset_jd_ut,
            next_sunrise_jd=day_panchang.next_sunrise_jd_ut,
            almanac=almanac,
            location=location,
            ayanamsa=runtime_cfg.ayanamsa,
            node_type=runtime_cfg.node_type,
            engine=engine,
            min_window_minutes=runtime_cfg.min_window_minutes,
            daytime_only=runtime_cfg.daytime_only,
            include_rejected_windows=runtime_cfg.include_rejected_windows,
            require_shuddha_saptama=rule.require_shuddha_saptama,
        )

        day_evaluated = [
            _evaluate_candidate_slice(
                cand=cand,
                local_date=cur_date,
                vara=day_panchang.vara,
                sunset_jd_ut=day_panchang.sunset_jd_ut,
                almanac=almanac,
                rule=rule,
                partners=partners,
                location=location,
                tz=tz,
                config=runtime_cfg,
                engine=engine,
            )
            for cand in candidates
        ]

        day_most = [w for w in day_evaluated if w.verdict == MuhurtaVerdict.MOST_FAVOURABLE]
        day_fav = [w for w in day_evaluated if w.verdict == MuhurtaVerdict.FAVOURABLE]
        day_caut = [w for w in day_evaluated if w.verdict == MuhurtaVerdict.CAUTION]
        day_rej = [w for w in day_evaluated if w.verdict == MuhurtaVerdict.NOT_CONSIDERABLE]
        total_not_considerable_windows += len(day_rej)

        for win in day_evaluated:
            if (
                win.verdict == MuhurtaVerdict.NOT_CONSIDERABLE
                and not runtime_cfg.include_rejected_windows
            ):
                continue
            if win.verdict == MuhurtaVerdict.CAUTION and not runtime_cfg.include_caution_windows:
                continue
            all_returned_windows.append(win)

        if day_most:
            best_v = MuhurtaVerdict.MOST_FAVOURABLE
            top_notes = tuple(dict.fromkeys(b for w in day_most for b in w.boosters))[:3]
        elif day_fav:
            best_v = MuhurtaVerdict.FAVOURABLE
            top_notes = (f"{len(day_fav)} Shuddha Lagna window(s)",)
        elif day_caut:
            best_v = MuhurtaVerdict.CAUTION
            top_notes = tuple(dict.fromkeys(c for w in day_caut for c in w.cautions))[:3]
        else:
            best_v = MuhurtaVerdict.NOT_CONSIDERABLE
            collected_disq = tuple(dict.fromkeys(d for w in day_rej for d in w.disqualifiers))
            top_notes = (
                collected_disq[:3]
                if collected_disq
                else ("All Lagna slices excluded by Rahu Kalam/Varjyam/5-layer filters",)
            )

        day_returned_count = (
            len(day_most)
            + len(day_fav)
            + (len(day_caut) if runtime_cfg.include_caution_windows else 0)
            + (len(day_rej) if runtime_cfg.include_rejected_windows else 0)
        )
        daily_overviews.append(
            MuhurtaDailyOverview(
                local_date=cur_date,
                best_verdict=best_v,
                window_count=day_returned_count,
                most_favourable_count=len(day_most),
                favourable_count=len(day_fav),
                caution_count=len(day_caut),
                vara=day_panchang.vara,
                vara_name=VARA_DISPLAY_NAMES[day_panchang.vara],
                tithi_number=sr_limbs.tithi.number,
                tithi_name=sr_limbs.tithi.name,
                paksha=sr_limbs.tithi.paksha,
                nakshatra_number=sr_limbs.nak_number,
                nakshatra_name=sr_limbs.nak_name,
                yoga_name=sr_limbs.yoga.name,
                karana_name=sr_limbs.karana.name,
                macro_flags=macro_sr.active_flags,
                top_reasons=top_notes,
            )
        )

    ranked_windows = sorted(
        all_returned_windows,
        key=lambda w: (
            _VERDICT_PRIORITY[w.verdict],
            0 if w.pushkara_navamsha.is_active else 1,
            -len(w.boosters),
            w.start_utc,
        ),
    )

    most_wins = sum(1 for w in ranked_windows if w.verdict == MuhurtaVerdict.MOST_FAVOURABLE)
    fav_wins = sum(1 for w in ranked_windows if w.verdict == MuhurtaVerdict.FAVOURABLE)
    caut_wins = sum(1 for w in ranked_windows if w.verdict == MuhurtaVerdict.CAUTION)

    most_days = sum(1 for d in daily_overviews if d.best_verdict == MuhurtaVerdict.MOST_FAVOURABLE)
    fav_days = sum(1 for d in daily_overviews if d.best_verdict == MuhurtaVerdict.FAVOURABLE)
    caut_days = sum(1 for d in daily_overviews if d.best_verdict == MuhurtaVerdict.CAUTION)
    not_days = sum(1 for d in daily_overviews if d.best_verdict == MuhurtaVerdict.NOT_CONSIDERABLE)

    summary = MuhurtaSearchSummary(
        total_days=total_days,
        total_windows=len(ranked_windows),
        most_favourable_windows=most_wins,
        favourable_windows=fav_wins,
        caution_windows=caut_wins,
        not_considerable_windows=total_not_considerable_windows,
        most_favourable_days=most_days,
        favourable_days=fav_days,
        caution_days=caut_days,
        not_considerable_days=not_days,
    )

    return MuhurtaSearchResult(
        engine_version=ENGINE_VERSION,
        event_type=event_type,
        event_rule=rule,
        from_date=from_date,
        to_date=to_date,
        iana_timezone=zone_name,
        config=runtime_cfg,
        summary=summary,
        daily_overview=tuple(daily_overviews),
        windows=tuple(ranked_windows),
    )
