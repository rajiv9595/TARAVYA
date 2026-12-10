"""Deterministic 6-layer Sumuhurtam search orchestrator & 4-tier verdict engine."""

from __future__ import annotations

from dataclasses import dataclass, replace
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
    EclipseBlackoutRecord,
    MacroCalendarAudit,
    MuhurtaDailyOverview,
    MuhurtaDateVerdict,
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
    _OPENING_DEFECT_YOGA_MINUTES,
    build_auspicious_highlights,
    classify_priest_tier,
    classify_window_verdict_with_bhanga,
    detect_abujha_muhurta,
    evaluate_bala_traya,
    evaluate_lagna_shuddhi_layer,
    evaluate_macro_calendar_layer,
    evaluate_mahadosha_layer,
    evaluate_micro_boosters_layer,
    evaluate_panchanga_shuddhi_layer,
    evaluate_partner_compatibility,
    summarize_plain_avoid_reasons,
    tithi_class_from_number,
)
from src.astro_engine.muhurta.methodology import (
    OccasionPolicy,
    build_methodology_stamp,
    collect_applied_provenance_and_conflicts,
    get_methodology_profile,
    resolve_occasion_policy,
)
from src.astro_engine.muhurta.slicer import (
    CandidateSlice,
    carve_abhijit_fallback_slices,
    slice_day_candidate_windows,
)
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
    Paksha,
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


def build_eclipse_records(
    *,
    start_jd_ut: float,
    end_jd_ut: float,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
) -> tuple[EclipseBlackoutRecord, ...]:
    """Query global eclipses across ``[start - 186d, end + 4d]`` and resolve Nakshatra."""
    instants = engine.find_eclipses_between(start_jd_ut - 186.0, end_jd_ut + 4.0)
    records: list[EclipseBlackoutRecord] = []
    for item in instants:
        body = PlanetBody.MOON if item.kind == "lunar" else PlanetBody.SUN
        lon = engine.calculate_planet_position(
            item.max_jd_ut, body, ayanamsa=ayanamsa, node_type=node_type
        ).longitude
        nak_meta, _, _ = nakshatra_and_pada_from_longitude(lon)
        records.append(
            EclipseBlackoutRecord(
                kind=item.kind,
                max_jd_ut=item.max_jd_ut,
                nakshatra_number=nak_meta.number,
                nakshatra_name=nak_meta.name,
            )
        )
    return tuple(records)


def assess_planetary_balatva_vriddhatva(
    *,
    jd_ut: float,
    sun_lon: float,
    jup_lon: float,
    ven_lon: float,
    ven_retro: bool,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
) -> tuple[bool, bool, bool, bool]:
    """Detect 3-day Balatva (post-exit infancy) & Vriddhatva (pre-combustion decline)."""

    def _planet_state(
        body: PlanetBody,
        cur_lon: float,
        is_retro_now: bool,
    ) -> tuple[bool, bool]:
        cur_orb = _DEFAULT_ORBS.orb_for(body, is_retrograde=is_retro_now) or 11.0
        cur_dist = circular_distance_deg(cur_lon, sun_lon)
        if cur_dist <= cur_orb or cur_dist > cur_orb + 7.5:
            return False, False

        past_jd = jd_ut - 3.0
        p_past = engine.calculate_planet_position(
            past_jd, body, ayanamsa=ayanamsa, node_type=node_type
        )
        s_past = engine.calculate_planet_position(
            past_jd, PlanetBody.SUN, ayanamsa=ayanamsa, node_type=node_type
        )
        orb_past = _DEFAULT_ORBS.orb_for(body, is_retrograde=p_past.is_retrograde) or cur_orb
        balatva = circular_distance_deg(p_past.longitude, s_past.longitude) <= orb_past

        fut_jd = jd_ut + 3.0
        p_fut = engine.calculate_planet_position(
            fut_jd, body, ayanamsa=ayanamsa, node_type=node_type
        )
        s_fut = engine.calculate_planet_position(
            fut_jd, PlanetBody.SUN, ayanamsa=ayanamsa, node_type=node_type
        )
        orb_fut = _DEFAULT_ORBS.orb_for(body, is_retrograde=p_fut.is_retrograde) or cur_orb
        vriddhatva = circular_distance_deg(p_fut.longitude, s_fut.longitude) <= orb_fut
        return balatva, vriddhatva

    g_bal, g_vrid = _planet_state(PlanetBody.JUPITER, jup_lon, False)
    v_bal, v_vrid = _planet_state(PlanetBody.VENUS, ven_lon, ven_retro)
    return g_bal, g_vrid, v_bal, v_vrid


def _find_last_sankranti_jd(
    jd_ut: float,
    *,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
    cache: dict[int, float],
) -> float:
    """Locate the most recent Solar Sankranti (sign ingress) ``<= jd_ut`` for Land day counts."""

    def sun_lon(t: float) -> float:
        return engine.calculate_planet_position(
            t, PlanetBody.SUN, ayanamsa=ayanamsa, node_type=node_type
        ).longitude

    cur_lon = sun_lon(jd_ut)
    sign_idx = sign_index_from_longitude(cur_lon)
    if sign_idx in cache and 0.0 <= (jd_ut - cache[sign_idx]) <= 34.0:
        return cache[sign_idx]

    target_deg = float(sign_idx * 30)
    t_pos = jd_ut
    t_neg = jd_ut - 1.0
    for step in range(1, 18):
        probe = jd_ut - step * 2.0
        if wrap_signed_degrees(sun_lon(probe) - target_deg) < 0.0:
            t_neg = probe
            t_pos = min(jd_ut, probe + 2.0)
            break

    sankranti_jd = bisect_root(
        lambda t: wrap_signed_degrees(sun_lon(t) - target_deg),
        t_neg,
        t_pos,
        tol_x=1e-5,
    )
    cache[sign_idx] = sankranti_jd
    return sankranti_jd


def _macro_at_instant(
    *,
    jd_ut: float,
    local_date: date,
    rule: MuhurtaEventRule,
    config: MuhurtaSearchConfig,
    engine: EphemerisEngine,
    cache: list[_SynodicBracket],
    eclipses: tuple[EclipseBlackoutRecord, ...] = (),
    policy: OccasionPolicy | None = None,
) -> tuple[MacroCalendarAudit, TithiInfo, float, int, str, YogaInfo, KaranaInfo]:
    raw_pos = {
        body: engine.calculate_planet_position(
            jd_ut,
            body,
            ayanamsa=config.ayanamsa,
            node_type=config.node_type,
        )
        for body in VEDIC_NINE_PLANETS
    }
    planet_longitudes = {body: raw_pos[body].longitude for body in VEDIC_NINE_PLANETS}
    planet_speeds = {body: raw_pos[body].speed_longitude for body in VEDIC_NINE_PLANETS}
    sun_p = raw_pos[PlanetBody.SUN]
    moon_p = raw_pos[PlanetBody.MOON]
    jup_p = raw_pos[PlanetBody.JUPITER]
    ven_p = raw_pos[PlanetBody.VENUS]
    tithi = compute_tithi(sun_p.longitude, moon_p.longitude)
    nak, _, _ = nakshatra_and_pada_from_longitude(moon_p.longitude)
    yoga = compute_yoga(sun_p.longitude, moon_p.longitude)
    karana = compute_karana(sun_p.longitude, moon_p.longitude)
    lunar_info = _light_lunar_info_at(
        jd_ut,
        local_date=local_date,
        tithi_number=tithi.number,
        ayanamsa=config.ayanamsa,
        node_type=config.node_type,
        engine=engine,
        cache=cache,
    )
    g_bal, g_vrid, v_bal, v_vrid = assess_planetary_balatva_vriddhatva(
        jd_ut=jd_ut,
        sun_lon=sun_p.longitude,
        jup_lon=jup_p.longitude,
        ven_lon=ven_p.longitude,
        ven_retro=ven_p.is_retrograde,
        ayanamsa=config.ayanamsa,
        node_type=config.node_type,
        engine=engine,
    )
    macro = evaluate_macro_calendar_layer(
        rule=rule,
        lunar_info=lunar_info,
        tithi_number=tithi.number,
        sun_longitude=sun_p.longitude,
        jupiter_longitude=jup_p.longitude,
        venus_longitude=ven_p.longitude,
        venus_is_retrograde=ven_p.is_retrograde,
        moon_nakshatra_number=nak.number,
        jd_ut=jd_ut,
        eclipses=eclipses,
        guru_balatva=g_bal,
        guru_vriddhatva=g_vrid,
        shukra_balatva=v_bal,
        shukra_vriddhatva=v_vrid,
        strictness_mode=config.strictness_mode,
        house_entry_type=config.house_entry_type,
        planet_longitudes=planet_longitudes,
        planet_speeds=planet_speeds,
        methodology_id=config.methodology_id,
        policy=policy,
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
    eclipses: tuple[EclipseBlackoutRecord, ...] = (),
    policy: OccasionPolicy | None = None,
) -> tuple[bool, MacroCalendarAudit, tuple[str, ...], _SunriseLimbs]:
    """Determine if a fatal blocker holds across the ENTIRE ``[sunrise, next_sunrise)`` span.

    Guard 4 compliance: Never skips a day when Tithi, Nakshatra, Moon Rashi, or Macro state
    transitions mid-day out of an adverse state, or when Shukla Chandrashtama Parihara can apply.
    """
    eff_policy = policy or resolve_occasion_policy(
        rule.event_type,
        methodology_id=config.methodology_id,
        strictness_mode=config.strictness_mode,
    )
    eff_strict = (
        eff_policy.strict_purohita_escalations or config.strictness_mode == "strict_purohita"
    )
    strict_amanta = get_methodology_profile(config.methodology_id).strict_amanta_festivals
    macro_sr, tithi_sr_info, moon_sr, nak_sr, nak_sr_name, yoga_sr, karana_sr = _macro_at_instant(
        jd_ut=day_panchang.sunrise_jd_ut + 1e-4,
        local_date=local_date,
        rule=rule,
        config=config,
        engine=engine,
        cache=cache,
        eclipses=eclipses,
        policy=eff_policy,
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
        config=config,
        engine=engine,
        cache=cache,
        eclipses=eclipses,
        policy=eff_policy,
    )
    tithi_sr = tithi_sr_info.number
    tithi_nsr = tithi_nsr_info.number

    reasons: list[str] = []

    if day_panchang.vara in eff_policy.blocked_varas:
        vara_label = VARA_DISPLAY_NAMES[day_panchang.vara]
        reasons.append(f"Inauspicious weekday ({vara_label}) blocked for {rule.sanskrit_name}")

    # Only skip for Macro if fatal Macro blockers hold at BOTH sunrise and next_sunrise.
    if macro_sr.fatal_reasons and macro_nsr.fatal_reasons:
        reasons.extend(macro_sr.fatal_reasons)

    # Constant-day Tithi check (respecting Ugadi / Bali Pratipada Prathama waiver & Purnima Marriage ban).
    if tithi_sr == tithi_nsr:
        tc = tithi_class_from_number(tithi_sr)
        abujha_sr = detect_abujha_muhurta(
            amanta_masa=macro_sr.amanta_masa,
            purnimanta_masa=macro_sr.purnimanta_masa,
            tithi_number=tithi_sr,
            is_adhika_masa=macro_sr.is_adhika_masa,
            is_morning_half=True,
            strict_amanta=strict_amanta,
        )
        prathama_waived = tithi_sr == 1 and abujha_sr in ("Ugadi / Gudi Padwa", "Bali Pratipada")
        purnima_excluded = eff_policy.exclude_purnima_tithi and tithi_sr == 15
        if (
            purnima_excluded
            or tc in rule.blocked_tithi_classes
            or (tithi_sr in rule.blocked_tithis and not prathama_waived)
        ):
            reasons.append(f"Full-day blocked Tithi ({tc.value})")
        elif tithi_sr == 23 and rule.allow_krishna_ashtami_caution and eff_strict:
            reasons.append("Full-day Krishna Ashtami (Tithi 23 rejected in Strict Purohita mode)")

    # Constant-day Nakshatra check (event suitability & Tarabala).
    if nak_sr == nak_nsr:
        if nak_sr not in rule.allowed_nakshatras:
            reasons.append(f"Full-day unsuitable Nakshatra (#{nak_sr})")
        for partner in partners:
            c_res = evaluate_partner_compatibility(
                natal=partner,
                muhurta_moon_longitude=moon_sr,
                muhurta_lagna_rashi=None,
                event_type=rule.event_type,
                strictness_mode=config.strictness_mode,
                methodology_id=config.methodology_id,
                policy=eff_policy,
            )
            for msg in c_res.fatal_reasons:
                if "Tarabala" in msg or "Janma Tara" in msg:
                    reasons.append(msg)

    # Constant-day Moon Rashi check (Chandrashtama & Sagraha Chandra all day).
    moon_rashi_sr = rashi_from_longitude(moon_sr)
    if moon_rashi_sr == rashi_from_longitude(moon_nsr):
        may_apply_shukla_parihara = (
            eff_policy.chandrashtama_allow_bhanga
            and not eff_strict
            and (tithi_sr_info.paksha == Paksha.SHUKLA or tithi_nsr_info.paksha == Paksha.SHUKLA)
        )
        for partner in partners:
            c_res = evaluate_partner_compatibility(
                natal=partner,
                muhurta_moon_longitude=moon_sr,
                muhurta_lagna_rashi=None,
                event_type=rule.event_type,
                strictness_mode=config.strictness_mode,
                methodology_id=config.methodology_id,
                policy=eff_policy,
            )
            for msg in c_res.fatal_reasons:
                if ("Chandrashtama" in msg and not may_apply_shukla_parihara) or (
                    "Chandrabala " in msg
                ):
                    reasons.append(msg)

        if not eff_policy.demote_secondary_to_stage4:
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


def _detect_avama_tithi(almanac: PanchangAlmanac, next_sunrise_jd: float) -> bool:
    """Return True if 3 Tithis touch the Vedic day (Avama / Kshaya Tithi day)."""
    return bool(
        almanac.next_tithi_window is not None
        and almanac.next_tithi_window.end_jd_ut < next_sunrise_jd - 1e-4
    )


def _yoga_timing_info(
    mid_jd: float, yoga_number: int, yoga_name: str, almanac: PanchangAlmanac
) -> tuple[float | None, float | None, bool]:
    """Compute ``(elapsed_minutes, duration_minutes, past_opening_cutoff)`` at ``mid_jd``."""
    elapsed: float | None = None
    duration: float | None = None
    for span in (almanac.yoga_window, almanac.next_yoga_window):
        if span is not None and span.index_number == yoga_number:
            elapsed = max(0.0, (mid_jd - span.start_jd_ut) * 1440.0)
            duration = max(1.0, (span.end_jd_ut - span.start_jd_ut) * 1440.0)
            break
    if (
        elapsed is None
        and almanac.next_yoga_window is not None
        and mid_jd >= almanac.next_yoga_window.end_jd_ut
    ):
        elapsed = max(0.0, (mid_jd - almanac.next_yoga_window.end_jd_ut) * 1440.0)

    past_cutoff = False
    if elapsed is not None:
        if yoga_name == "Parigha":
            half_dur = (duration * 0.5) if duration is not None else 720.0
            past_cutoff = elapsed > half_dur + 1e-6
        elif yoga_name in _OPENING_DEFECT_YOGA_MINUTES:
            past_cutoff = elapsed > _OPENING_DEFECT_YOGA_MINUTES[yoga_name] + 1e-6
    return elapsed, duration, past_cutoff


def _evaluate_candidate_slice(
    *,
    cand: CandidateSlice,
    local_date: date,
    vara: Vara,
    sunrise_jd_ut: float,
    sunset_jd_ut: float,
    almanac: PanchangAlmanac,
    rule: MuhurtaEventRule,
    partners: tuple[NatalCompatibilityInput, ...],
    location: GeoLocation,
    tz: ZoneInfo,
    config: MuhurtaSearchConfig,
    engine: EphemerisEngine,
    eclipses: tuple[EclipseBlackoutRecord, ...] = (),
    is_avama_tithi: bool = False,
    last_sankranti_cache: dict[int, float] | None = None,
    force_snapshot: bool = False,
    policy: OccasionPolicy | None = None,
) -> MuhurtaWindow:
    eff_policy = policy or resolve_occasion_policy(
        rule.event_type,
        methodology_id=config.methodology_id,
        strictness_mode=config.strictness_mode,
    )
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
    planet_speeds = {body: raw_positions[body].speed_longitude for body in VEDIC_NINE_PLANETS}
    sun_lon = planet_longitudes[PlanetBody.SUN]
    moon_lon = planet_longitudes[PlanetBody.MOON]
    jup_lon = planet_longitudes[PlanetBody.JUPITER]
    ven_lon = planet_longitudes[PlanetBody.VENUS]
    ven_retro = raw_positions[PlanetBody.VENUS].is_retrograde

    combust_map: dict[PlanetBody, bool] = {}
    for body in VEDIC_NINE_PLANETS:
        pos = raw_positions[body]
        orb = _DEFAULT_ORBS.orb_for(body, is_retrograde=pos.is_retrograde)
        combust_map[body] = (
            (circular_distance_deg(pos.longitude, sun_lon) <= orb) if orb is not None else False
        )

    tithi_info = compute_tithi(sun_lon, moon_lon)
    nak_meta, _, _ = nakshatra_and_pada_from_longitude(moon_lon)
    yoga_info = compute_yoga(sun_lon, moon_lon)
    karana_info = compute_karana(sun_lon, moon_lon)
    moon_rashi = rashi_from_longitude(moon_lon)
    period: Literal["day", "night"] = "day" if mid_jd < sunset_jd_ut else "night"
    is_morning_half = (
        cand.solar_midday_jd is not None and sunrise_jd_ut <= mid_jd < cand.solar_midday_jd
    )

    sun_dec = engine.calculate_equatorial_position(
        mid_jd, PlanetBody.SUN, node_type=config.node_type
    ).declination_deg
    moon_dec = engine.calculate_equatorial_position(
        mid_jd, PlanetBody.MOON, node_type=config.node_type
    ).declination_deg

    g_bal, g_vrid, v_bal, v_vrid = assess_planetary_balatva_vriddhatva(
        jd_ut=mid_jd,
        sun_lon=sun_lon,
        jup_lon=jup_lon,
        ven_lon=ven_lon,
        ven_retro=ven_retro,
        ayanamsa=config.ayanamsa,
        node_type=config.node_type,
        engine=engine,
    )

    macro_audit = evaluate_macro_calendar_layer(
        rule=rule,
        lunar_info=almanac.lunar_calendar,
        tithi_number=tithi_info.number,
        sun_longitude=sun_lon,
        jupiter_longitude=jup_lon,
        venus_longitude=ven_lon,
        venus_is_retrograde=ven_retro,
        moon_nakshatra_number=nak_meta.number,
        jd_ut=mid_jd,
        eclipses=eclipses,
        guru_balatva=g_bal,
        guru_vriddhatva=g_vrid,
        shukra_balatva=v_bal,
        shukra_vriddhatva=v_vrid,
        strictness_mode=config.strictness_mode,
        house_entry_type=config.house_entry_type,
        planet_longitudes=planet_longitudes,
        planet_speeds=planet_speeds,
        planet_combust_map=combust_map,
        lagna_rashi=lagna_rashi,
        methodology_id=config.methodology_id,
        policy=eff_policy,
    )
    yoga_elapsed_min, yoga_dur_min, past_yoga_cutoff = _yoga_timing_info(
        mid_jd, yoga_info.number, yoga_info.name, almanac
    )
    days_since_sk: int | None = None
    if rule.event_type == MuhurtaEventType.LAND_PROPERTY:
        sk_cache = last_sankranti_cache if last_sankranti_cache is not None else {}
        last_sk_jd = _find_last_sankranti_jd(
            mid_jd,
            ayanamsa=config.ayanamsa,
            node_type=config.node_type,
            engine=engine,
            cache=sk_cache,
        )
        days_since_sk = int(max(0.0, mid_jd - last_sk_jd)) + 1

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
        moon_rashi=moon_rashi,
        moon_longitude=moon_lon,
        sun_longitude=sun_lon,
        amanta_masa=almanac.lunar_calendar.amanta_masa,
        purnimanta_masa=almanac.lunar_calendar.purnimanta_masa,
        is_adhika_masa=almanac.lunar_calendar.is_adhika_masa,
        is_morning_half=is_morning_half,
        yoga_elapsed_minutes=yoga_elapsed_min,
        yoga_duration_minutes=yoga_dur_min,
        is_avama_tithi=is_avama_tithi,
        strictness_mode=config.strictness_mode,
        planet_longitudes=planet_longitudes,
        days_since_sankranti=days_since_sk,
        methodology_id=config.methodology_id,
        policy=eff_policy,
    )
    compat_audits = tuple(
        evaluate_partner_compatibility(
            natal=partner,
            muhurta_moon_longitude=moon_lon,
            paksha=tithi_info.paksha,
            muhurta_lagna_rashi=lagna_rashi,
            jupiter_longitude=jup_lon,
            sun_longitude=sun_lon,
            event_type=rule.event_type,
            strictness_mode=config.strictness_mode,
            methodology_id=config.methodology_id,
            policy=eff_policy,
        )
        for partner in partners
    )
    bala_traya_summary, bala_traya_fatal, bala_traya_caution = evaluate_bala_traya(
        rule=rule,
        compatibilities=compat_audits,
        primary_partner_role=config.primary_partner_role,
    )
    lagna_audit = evaluate_lagna_shuddhi_layer(
        rule=rule,
        lagna_longitude=lagna_lon,
        planet_longitudes=planet_longitudes,
        vara=vara,
        tithi_number=tithi_info.number,
        nakshatra_number=nak_meta.number,
        amanta_masa=almanac.lunar_calendar.amanta_masa,
        sun_longitude=sun_lon,
        moon_longitude=moon_lon,
        planet_combust_map=combust_map,
        planet_speeds=planet_speeds,
        door_facing=config.door_facing,
        strictness_mode=config.strictness_mode,
        methodology_id=config.methodology_id,
        policy=eff_policy,
    )
    mahadosha_audit = evaluate_mahadosha_layer(
        lagna_longitude=lagna_lon,
        planet_longitudes=planet_longitudes,
        eclipse_nakshatra_taint=macro_audit.eclipse_nakshatra_taint,
        eclipse_blackout=macro_audit.eclipse_blackout,
        vara=vara,
        yoga_name=yoga_info.name,
        period=period,
        equatorial_declinations={
            PlanetBody.SUN: sun_dec,
            PlanetBody.MOON: moon_dec,
        },
        udayasta_shuddhi_ok=lagna_audit.udayasta_shuddhi_ok,
        sankranti_min_dist_days=cand.sankranti_min_dist_days,
        in_tithi_gandanta=cand.in_tithi_gandanta,
        lagna_tyajya_band=cand.lagna_tyajya_band or lagna_audit.lagna_tyajya_band,
        past_yoga_opening_cutoff=past_yoga_cutoff,
        demote_secondary_to_stage4=eff_policy.demote_secondary_to_stage4,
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

    verdict, cautions, disqualifiers, all_boosters, dosha_bhangas = (
        classify_window_verdict_with_bhanga(
            macro=macro_audit,
            panchanga=panchanga_audit,
            compatibilities=compat_audits,
            lagna=lagna_audit,
            mahadosha=mahadosha_audit,
            boosters=boosters_audit,
            timing_blockers=cand.timing_blockers,
            rule=rule,
            bala_traya_fatal=bala_traya_fatal,
            bala_traya_caution=bala_traya_caution,
            planet_longitudes=planet_longitudes,
            midpoint_jd=mid_jd,
            solar_midday_jd=cand.solar_midday_jd,
            strictness_mode=config.strictness_mode,
            methodology_id=config.methodology_id,
            policy=eff_policy,
            gulika_kalam_overlap=cand.gulika_kalam_overlap,
        )
    )

    start_utc = jd_ut_to_datetime_utc(cand.start_jd)
    end_utc = jd_ut_to_datetime_utc(cand.end_jd)
    mid_utc = jd_ut_to_datetime_utc(mid_jd)

    # Skip extra start/end ascendant and Kundli snapshot calculations on slices omitted from output.
    omit_from_output = (not force_snapshot) and (
        (verdict == MuhurtaVerdict.NOT_CONSIDERABLE and not config.include_rejected_windows)
        or (verdict == MuhurtaVerdict.CAUTION and not config.include_caution_windows)
    )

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
            snaps.append(
                MuhurtaPlanetSnapshot(
                    body=body,
                    rashi=p_sign,
                    whole_sign_house=whole_sign_house(p_sign, lagna_rashi),
                    degree_in_sign=round(degree_in_sign(pos.longitude), 4),
                    nakshatra_name=p_nak.name,
                    pada=p_pada,
                    is_retrograde=pos.is_retrograde,
                    is_combust=combust_map[body],
                )
            )
        planet_snaps = tuple(snaps)

    primary_paryaya = compat_audits[0].tarabala_paryaya if compat_audits else None
    prov_ids, conflict_notes = collect_applied_provenance_and_conflicts(
        policy=eff_policy,
        has_partners=bool(compat_audits),
        pitru_or_adhika_active=(macro_audit.is_pitru_paksha or macro_audit.is_adhika_masa),
        gulika_kalam_overlap=cand.gulika_kalam_overlap,
        h8_benefic_caution_applied=lagna_audit.h8_benefic_caution_applied,
        h8_malefic_aspect_unprotected=lagna_audit.h8_malefic_aspect_unprotected,
        dosha_bhanga_codes=tuple(db.code for db in dosha_bhangas),
    )
    priest_tier = classify_priest_tier(
        verdict=verdict,
        rule=rule,
        panchanga=panchanga_audit,
        lagna=lagna_audit,
        boosters=boosters_audit,
        cautions=cautions,
        dosha_bhangas=dosha_bhangas,
        bala_traya=bala_traya_summary,
        gulika_kalam_overlap=cand.gulika_kalam_overlap,
        is_abhijit_fallback=False,
    )
    highlights = build_auspicious_highlights(
        rule=rule,
        panchanga=panchanga_audit,
        lagna=lagna_audit,
        boosters=boosters_audit,
    )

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
            bala_traya=bala_traya_summary,
            dosha_bhangas=dosha_bhangas,
        ),
        kundli_snapshot=MuhurtaKundliSnapshot(
            midpoint_utc=mid_utc,
            ayanamsa_deg=round(aya_deg, 6),
            d1_lagna_rashi=lagna_rashi,
            d1_lagna_longitude=round(lagna_lon, 6),
            d9_lagna_rashi=d9_lagna_rashi,
            planets=planet_snaps,
        ),
        tarabala_paryaya=primary_paryaya,
        bala_traya=bala_traya_summary,
        bhadra_vasa=panchanga_audit.bhadra_vasa,
        special_yogas=panchanga_audit.special_yogas,
        mahadosha_flags=mahadosha_audit.mahadosha_flags,
        dosha_bhangas=dosha_bhangas,
        gulika_kalam_overlap=cand.gulika_kalam_overlap,
        applied_rule_provenance_ids=prov_ids,
        conflict_resolutions=conflict_notes,
        priest_tier=priest_tier,
        auspicious_highlights=highlights,
    )


def _curate_top_windows(
    ranked_windows: tuple[MuhurtaWindow, ...],
    *,
    max_items: int = 5,
) -> tuple[MuhurtaWindow, ...]:
    """Select up to 3-5 non-overlapping top windows prioritizing day diversity."""
    valid = [w for w in ranked_windows if w.verdict != MuhurtaVerdict.NOT_CONSIDERABLE]
    if not valid:
        return ()

    selected: list[MuhurtaWindow] = []
    by_day: dict[date, list[MuhurtaWindow]] = {}

    def _overlaps_existing(cand: MuhurtaWindow) -> bool:
        for existing in by_day.get(cand.local_date, ()):
            if min(cand.end_utc, existing.end_utc) > max(cand.start_utc, existing.start_utc):
                return True
        return False

    # Pass 1: At most 1 flagship slot per distinct day.
    for win in valid:
        if len(selected) >= max_items:
            break
        if win.local_date in by_day:
            continue
        selected.append(win)
        by_day.setdefault(win.local_date, []).append(win)

    # Pass 2: Fill remaining slots up to max_items with at most 2 non-overlapping windows per day.
    if len(selected) < max_items:
        for win in valid:
            if len(selected) >= max_items:
                break
            if any(s.start_utc == win.start_utc and s.end_utc == win.end_utc for s in selected):
                continue
            if len(by_day.get(win.local_date, ())) >= 2:
                continue
            if _overlaps_existing(win):
                continue
            selected.append(win)
            by_day.setdefault(win.local_date, []).append(win)

    return tuple(replace(w, curated_rank=idx + 1) for idx, w in enumerate(selected))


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
    if runtime_cfg.mode == "check_date" and from_date != to_date:
        raise ValueError(
            f"check_date mode requires from_date == to_date, got {from_date}..{to_date}"
        )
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

    first_noon = local_to_utc(
        from_date,
        time(12, 0),
        zone_name,
        ambiguity_policy=DstAmbiguityPolicy.EARLIER,
    )
    last_noon = local_to_utc(
        to_date,
        time(12, 0),
        zone_name,
        ambiguity_policy=DstAmbiguityPolicy.EARLIER,
    )
    first_jd = engine.compute_julian_day_info(first_noon.utc_datetime).jd_ut
    last_jd = engine.compute_julian_day_info(last_noon.utc_datetime).jd_ut
    eclipse_records = build_eclipse_records(
        start_jd_ut=first_jd - 1.0,
        end_jd_ut=last_jd + 2.0,
        ayanamsa=runtime_cfg.ayanamsa,
        node_type=runtime_cfg.node_type,
        engine=engine,
    )

    synodic_cache: list[_SynodicBracket] = []
    last_sankranti_cache: dict[int, float] = {}
    all_returned_windows: list[MuhurtaWindow] = []
    daily_overviews: list[MuhurtaDailyOverview] = []
    all_raw_reject_reasons: list[str] = []
    all_raw_macro_flags: list[str] = []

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

        rule = MUHURTA_EVENT_RULES[event_type]
        eff_policy = resolve_occasion_policy(
            event_type,
            methodology_id=runtime_cfg.methodology_id,
            strictness_mode=runtime_cfg.strictness_mode,
        )
        skip_day, macro_sr, full_day_reasons, sr_limbs = _check_full_day_blockers(
            day_panchang=day_panchang,
            local_date=cur_date,
            rule=rule,
            partners=partners,
            config=runtime_cfg,
            engine=engine,
            cache=synodic_cache,
            eclipses=eclipse_records,
            policy=eff_policy,
        )

        if skip_day:
            all_raw_reject_reasons.extend(full_day_reasons)
            all_raw_macro_flags.extend(macro_sr.active_flags)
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
        avama_flag = _detect_avama_tithi(almanac, day_panchang.next_sunrise_jd_ut)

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
            allow_h8_benefic_caution=eff_policy.allow_h8_benefic_caution,
            hard_exclude_gulika_kalam=eff_policy.hard_exclude_gulika_kalam,
        )

        day_evaluated = [
            _evaluate_candidate_slice(
                cand=cand,
                local_date=cur_date,
                vara=day_panchang.vara,
                sunrise_jd_ut=day_panchang.sunrise_jd_ut,
                sunset_jd_ut=day_panchang.sunset_jd_ut,
                almanac=almanac,
                rule=rule,
                partners=partners,
                location=location,
                tz=tz,
                config=runtime_cfg,
                engine=engine,
                eclipses=eclipse_records,
                is_avama_tithi=avama_flag,
                last_sankranti_cache=last_sankranti_cache,
                policy=eff_policy,
            )
            for cand in candidates
        ]

        day_most = [w for w in day_evaluated if w.verdict == MuhurtaVerdict.MOST_FAVOURABLE]
        day_fav = [w for w in day_evaluated if w.verdict == MuhurtaVerdict.FAVOURABLE]
        day_caut = [w for w in day_evaluated if w.verdict == MuhurtaVerdict.CAUTION]
        day_rej = [w for w in day_evaluated if w.verdict == MuhurtaVerdict.NOT_CONSIDERABLE]

        # Gap 6: Standalone Abhijit Muhurtam fallback when Layers 1-3 pass yet zero valid standard windows remain.
        if rule.allow_abhijit_fallback and not (day_most or day_fav or day_caut):
            ab_slices = carve_abhijit_fallback_slices(
                sunrise_jd=day_panchang.sunrise_jd_ut,
                sunset_jd=day_panchang.sunset_jd_ut,
                almanac=almanac,
                location=location,
                ayanamsa=runtime_cfg.ayanamsa,
                node_type=runtime_cfg.node_type,
                engine=engine,
                min_window_minutes=runtime_cfg.min_window_minutes,
                hard_exclude_gulika_kalam=eff_policy.hard_exclude_gulika_kalam,
            )
            for ab_cand in ab_slices:
                ab_win = _evaluate_candidate_slice(
                    cand=ab_cand,
                    local_date=cur_date,
                    vara=day_panchang.vara,
                    sunrise_jd_ut=day_panchang.sunrise_jd_ut,
                    sunset_jd_ut=day_panchang.sunset_jd_ut,
                    almanac=almanac,
                    rule=rule,
                    partners=partners,
                    location=location,
                    tz=tz,
                    config=runtime_cfg,
                    engine=engine,
                    eclipses=eclipse_records,
                    is_avama_tithi=avama_flag,
                    last_sankranti_cache=last_sankranti_cache,
                    force_snapshot=True,
                    policy=eff_policy,
                )
                sc = ab_win.scorecard
                l1 = sc.layer_1_macro
                l2 = sc.layer_2_panchanga
                l3 = sc.layer_3_compatibility
                l4 = sc.layer_4_lagna
                l5 = sc.layer_5_mahadosha
                layer_123_ok = (
                    not l1.fatal_reasons
                    and not l1.eclipse_blackout
                    and not l2.fatal_reasons
                    and not any(
                        c.tara_status == "rejected"
                        or c.is_ashtama_lagna_from_natal_lagna
                        or c.is_ashtama_lagna_from_natal_moon
                        or (
                            c.chandrabala_status == "rejected"
                            and (
                                not eff_policy.chandrashtama_allow_bhanga
                                or eff_policy.strict_purohita_escalations
                                or not any(
                                    db.code == "DB_WAXING_BENEFIC_D9_CHANDRASHTAMA"
                                    for db in ab_win.dosha_bhangas
                                )
                            )
                        )
                        for c in l3
                    )
                    and not l5.sankranti_16_ghati
                    and not l5.tithi_gandanta
                    and not l5.moon_gandanta
                    and not l5.mahapata_dosha
                    and (
                        eff_policy.demote_secondary_to_stage4
                        or (
                            not l5.sagraha_chandra
                            and not l5.krura_samyuta
                            and not l5.ekargala_dosha
                        )
                    )
                )
                if not layer_123_ok:
                    continue
                h8_clean_or_ben = (not l4.eighth_house_planets) or l4.h8_benefic_caution_applied
                if ab_win.verdict in (
                    MuhurtaVerdict.MOST_FAVOURABLE,
                    MuhurtaVerdict.FAVOURABLE,
                ):
                    ab_verdict = (
                        MuhurtaVerdict.FAVOURABLE
                        if not l4.eighth_house_planets
                        else MuhurtaVerdict.CAUTION
                    )
                elif ab_win.verdict == MuhurtaVerdict.CAUTION:
                    ab_verdict = MuhurtaVerdict.CAUTION
                else:
                    ab_verdict = (
                        MuhurtaVerdict.FAVOURABLE
                        if (
                            not l4.eighth_house_planets
                            and h8_clean_or_ben
                            and not ab_win.cautions
                            and not l4.fatal_reasons
                        )
                        else MuhurtaVerdict.CAUTION
                    )
                ab_notes = tuple(
                    dict.fromkeys(
                        (
                            *ab_win.cautions,
                            *(r for r in l4.fatal_reasons if ab_verdict == MuhurtaVerdict.CAUTION),
                        )
                    )
                )
                ab_boosters = tuple(
                    dict.fromkeys(("Standalone Abhijit Muhurtam Fallback", *ab_win.boosters))
                )
                patched_win = replace(
                    ab_win,
                    verdict=ab_verdict,
                    is_abhijit_fallback=True,
                    priest_tier="shubha",
                    cautions=ab_notes,
                    disqualifiers=(),
                    boosters=ab_boosters,
                )
                if patched_win.verdict == MuhurtaVerdict.FAVOURABLE:
                    day_fav.append(patched_win)
                else:
                    day_caut.append(patched_win)
                day_evaluated.append(patched_win)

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
            all_raw_reject_reasons.extend(collected_disq)
            all_raw_macro_flags.extend(macro_sr.active_flags)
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

    ranked_windows_list = sorted(
        all_returned_windows,
        key=lambda w: (
            0 if w.priest_tier == "uttama" else (1 if w.priest_tier == "shubha" else 2),
            _VERDICT_PRIORITY[w.verdict],
            0 if w.scorecard.layer_2_panchanga.kalasha_chakra_ok is True else 1,
            0 if w.pushkara_navamsha.is_active else 1,
            len(w.cautions),
            -len(w.boosters),
            -w.duration_minutes,
            w.start_utc,
        ),
    )
    curated_windows = _curate_top_windows(tuple(ranked_windows_list), max_items=5)
    curated_rank_map = {(c.start_utc, c.end_utc): c.curated_rank for c in curated_windows}
    ranked_windows = tuple(
        replace(w, curated_rank=curated_rank_map[(w.start_utc, w.end_utc)])
        if (w.start_utc, w.end_utc) in curated_rank_map
        else w
        for w in ranked_windows_list
    )

    valid_windows = [w for w in ranked_windows if w.verdict != MuhurtaVerdict.NOT_CONSIDERABLE]
    date_verdict: MuhurtaDateVerdict | None = None
    avoid_reasons_plain: tuple[str, ...] = ()
    nearest_good_window: MuhurtaWindow | None = None
    if runtime_cfg.mode == "check_date":
        if valid_windows:
            date_verdict = "good_date"
        else:
            date_verdict = "avoid_date"
            avoid_reasons_plain = summarize_plain_avoid_reasons(
                raw_reasons=tuple(dict.fromkeys(all_raw_reject_reasons)),
                macro_flags=tuple(dict.fromkeys(all_raw_macro_flags)),
            )
            probe_cfg = replace(
                runtime_cfg,
                mode="find_best",
                include_rejected_windows=False,
                include_caution_windows=True,
            )
            for forward_offset in range(1, 31):
                probe_date = from_date + timedelta(days=forward_offset)
                probe_res = find_sumuhurtam(
                    event_type=event_type,
                    from_date=probe_date,
                    to_date=probe_date,
                    location=location,
                    iana_timezone=zone_name,
                    config=probe_cfg,
                    primary_natal=primary_natal,
                    secondary_natal=secondary_natal,
                    engine=engine,
                )
                probe_valid = [
                    pw for pw in probe_res.windows if pw.verdict != MuhurtaVerdict.NOT_CONSIDERABLE
                ]
                if probe_valid:
                    nearest_good_window = probe_valid[0]
                    break
    elif not valid_windows:
        avoid_reasons_plain = summarize_plain_avoid_reasons(
            raw_reasons=tuple(dict.fromkeys(all_raw_reject_reasons)),
            macro_flags=tuple(dict.fromkeys(all_raw_macro_flags)),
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
    stamp = build_methodology_stamp(
        methodology_id=runtime_cfg.methodology_id,
        ayanamsa=runtime_cfg.ayanamsa,
        latitude=location.latitude,
        longitude=location.longitude,
        iana_timezone=zone_name,
        engine_version=ENGINE_VERSION,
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
        windows=ranked_windows,
        methodology_id=stamp.methodology_id,
        methodology_version=stamp.methodology_version,
        calendar_system=stamp.calendar_system,
        observer_latitude=stamp.observer_latitude,
        observer_longitude=stamp.observer_longitude,
        mode=runtime_cfg.mode,
        date_verdict=date_verdict,
        avoid_reasons_plain=avoid_reasons_plain,
        nearest_good_window=nearest_good_window,
        curated_windows=curated_windows,
    )
