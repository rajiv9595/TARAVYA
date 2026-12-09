"""Exact Swiss Ephemeris Lagna root-finding and Panchang/Kalam interval slicing."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.houses import calculate_houses
from src.astro_engine.core.julian import jd_ut_to_datetime_utc
from src.astro_engine.core.root_finding import (
    bisect_root,
    find_signed_angle_crossing,
    wrap_signed_degrees,
)
from src.astro_engine.core.types import Ayanamsa, GeoLocation, HouseSystem, NodeType, PlanetBody
from src.astro_engine.muhurta.layers import (
    GANDANTA_ARC_DEG,
    PUSHKARA_BHAGA_DEGREES,
    PUSHKARA_BHAGA_ORB_DEG,
    PUSHKARA_NAVAMSHA_ARCS,
    RASI_VISHA_GHATIKA_BANDS,
    SIXTEEN_GHATI_DAYS,
    TITHI_GANDANTA_MINUTES,
)
from src.astro_engine.vedic.almanac import PanchangAlmanac, TimeWindow
from src.astro_engine.vedic.constants import Rashi, sign_index_from_longitude

_NON_MALEFIC_H8_BENEFICS = frozenset({PlanetBody.JUPITER, PlanetBody.VENUS, PlanetBody.MERCURY})

_BOUNDARY_EPS_DAYS = 1e-6  # ~0.086 seconds
_TITHI_GANDANTA_DAYS = TITHI_GANDANTA_MINUTES / 1440.0
_PURNA_TITHIS = frozenset({5, 10, 15, 20, 25, 30})
_NANDA_TITHIS = frozenset({1, 6, 11, 16, 21, 26})
_OPENING_DEFECT_YOGA_DAYS = {
    "Vishkambha": 72.0 / 1440.0,
    "Atiganda": 144.0 / 1440.0,
    "Shula": 120.0 / 1440.0,
    "Ganda": 144.0 / 1440.0,
    "Vyaghata": 216.0 / 1440.0,
    "Vajra": 72.0 / 1440.0,
}


@dataclass(frozen=True, slots=True)
class LagnaSignSpan:
    """Exact contiguous interval ``[start_jd, end_jd)`` where sidereal Lagna stays in ``rashi``."""

    rashi: Rashi
    start_jd: float
    end_jd: float


@dataclass(frozen=True, slots=True)
class BlockedTimeInterval:
    """Inauspicious Kalam / Durmuhurtam / Varjyam interval with human-readable label."""

    label: str
    start_jd: float
    end_jd: float


@dataclass(frozen=True, slots=True)
class PushkaraBhagaSpan:
    """Exact ``+/- 40'`` Pushkara Bhaga interval within a day."""

    rashi: Rashi
    exact_deg: float
    start_jd: float
    end_jd: float
    start_utc: datetime
    end_utc: datetime


@dataclass(frozen=True, slots=True)
class CandidateSlice:
    """Bounded, non-overlapping candidate window carved from astronomical boundaries."""

    start_jd: float
    end_jd: float
    midpoint_jd: float
    lagna_rashi: Rashi
    timing_blockers: tuple[str, ...]
    pushkara_bhaga_span: PushkaraBhagaSpan | None
    in_tithi_gandanta: bool = False
    lagna_tyajya_band: str | None = None
    sankranti_min_dist_days: float | None = None
    solar_midday_jd: float | None = None
    gulika_kalam_overlap: bool = False


def find_lagna_sign_spans(
    *,
    start_jd: float,
    end_jd: float,
    location: GeoLocation,
    ayanamsa: Ayanamsa,
    engine: EphemerisEngine,
) -> tuple[LagnaSignSpan, ...]:
    """Partition ``[start_jd, end_jd)`` at exact sidereal Rashi Ascendant ingress instants."""

    def asc_deg(jd: float) -> float:
        return calculate_houses(
            jd,
            location,
            house_system=HouseSystem.WHOLE_SIGN,
            ayanamsa=ayanamsa,
            engine=engine,
        ).ascendant

    steps = max(36, int((end_jd - start_jd) * 36.0) + 1)
    dt = (end_jd - start_jd) / steps

    crossings: list[tuple[float, Rashi]] = []
    cur_t = start_jd
    prev_asc = asc_deg(cur_t)
    prev_sign_idx = sign_index_from_longitude(prev_asc)
    first_sign_idx = prev_sign_idx

    t_a = cur_t
    sign_a = prev_sign_idx
    for step in range(steps):
        t_b = end_jd if step == steps - 1 else start_jd + (step + 1) * dt
        sign_b = sign_index_from_longitude(asc_deg(t_b))
        if sign_a != sign_b:
            # Handle consecutive forward sign transitions inside one coarse step cleanly.
            diff_signs = (sign_b - sign_a) % 12
            search_start = t_a
            for offset in range(1, diff_signs + 1):
                next_idx = (sign_a + offset) % 12
                target_deg = float(next_idx * 30)
                hit = find_signed_angle_crossing(
                    asc_deg,
                    search_start,
                    t_b + 1e-7,
                    target_deg,
                    tol_days=1e-5,
                )
                if hit is not None:
                    c_jd, _ = hit
                    if start_jd + _BOUNDARY_EPS_DAYS < c_jd < end_jd - _BOUNDARY_EPS_DAYS:
                        crossings.append((c_jd, Rashi(next_idx + 1)))
                        search_start = min(t_b, c_jd + _BOUNDARY_EPS_DAYS)
        t_a = t_b
        sign_a = sign_b

    spans: list[LagnaSignSpan] = []
    prev_t = start_jd
    prev_rashi = Rashi(first_sign_idx + 1)
    for c_jd, next_rashi in crossings:
        if c_jd - prev_t > _BOUNDARY_EPS_DAYS:
            spans.append(LagnaSignSpan(rashi=prev_rashi, start_jd=prev_t, end_jd=c_jd))
            prev_t = c_jd
        prev_rashi = next_rashi
    if end_jd - prev_t > _BOUNDARY_EPS_DAYS:
        spans.append(LagnaSignSpan(rashi=prev_rashi, start_jd=prev_t, end_jd=end_jd))
    return tuple(spans)


def _solve_lagna_degree_in_span(
    span: LagnaSignSpan,
    target_deg_in_sign: float,
    asc_deg_fn: Callable[[float], float],
    *,
    p0: float,
    p1: float,
    lo: float,
    hi: float,
    sign_base_deg: float,
) -> float | None:
    if abs(target_deg_in_sign - p0) <= 1e-4:
        return span.start_jd
    if abs(p1 - target_deg_in_sign) <= 1e-4:
        return span.end_jd
    if p0 > target_deg_in_sign or target_deg_in_sign > p1:
        return None

    def fn(t: float) -> float:
        return wrap_signed_degrees(asc_deg_fn(t) - sign_base_deg) - target_deg_in_sign

    # Shrink bracket around the linear interpolation estimate to avoid ~20 slow bisections.
    if p1 > p0 + 1e-6:
        t_est = lo + ((target_deg_in_sign - p0) / (p1 - p0)) * (hi - lo)
        half_win = 0.004  # ~5.8 minutes around linear estimate
        narrow_lo = max(lo, t_est - half_win)
        narrow_hi = min(hi, t_est + half_win)
        if narrow_lo < narrow_hi and fn(narrow_lo) <= 0.0 <= fn(narrow_hi):
            lo, hi = narrow_lo, narrow_hi

    return bisect_root(
        fn,
        lo,
        hi,
        tol_x=1e-5,
        max_iter=20,
    )


def _collect_lagna_sub_cuts(
    *,
    lagna_spans: tuple[LagnaSignSpan, ...],
    location: GeoLocation,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
    require_shuddha_saptama: bool,
    include_rejected_windows: bool,
    allow_h8_benefic_caution: bool = False,
) -> tuple[list[float], list[PushkaraBhagaSpan], list[tuple[float, float, str]]]:
    def asc_deg(jd: float) -> float:
        return calculate_houses(
            jd,
            location,
            house_system=HouseSystem.WHOLE_SIGN,
            ayanamsa=ayanamsa,
            engine=engine,
        ).ascendant

    cuts: list[float] = []
    bhaga_spans: list[PushkaraBhagaSpan] = []
    visha_intervals: list[tuple[float, float, str]] = []

    for span in lagna_spans:
        cuts.extend((span.start_jd, span.end_jd))
        lo = span.start_jd + _BOUNDARY_EPS_DAYS
        hi = span.end_jd - _BOUNDARY_EPS_DAYS
        if lo >= hi:
            continue

        # Fast-path guard: if all slow/non-Moon planets block 8th (or 7th for Marriage) across the
        # entire Lagna span [lo, hi], skip expensive Pushkara/Gandanta sub-bisections when omitted.
        if not include_rejected_windows:
            eighth_idx = (int(span.rashi) + 6) % 12  # 0-based index of 8th Rashi
            seventh_idx = (int(span.rashi) + 5) % 12  # 0-based index of 7th Rashi
            always_blocked = False
            for body in (
                PlanetBody.SUN,
                PlanetBody.MARS,
                PlanetBody.MERCURY,
                PlanetBody.JUPITER,
                PlanetBody.VENUS,
                PlanetBody.SATURN,
                PlanetBody.RAHU,
                PlanetBody.KETU,
            ):
                s_lo = sign_index_from_longitude(
                    engine.calculate_planet_position(
                        lo, body, ayanamsa=ayanamsa, node_type=node_type
                    ).longitude
                )
                s_hi = sign_index_from_longitude(
                    engine.calculate_planet_position(
                        hi, body, ayanamsa=ayanamsa, node_type=node_type
                    ).longitude
                )
                if s_lo == s_hi and (
                    (
                        s_lo == eighth_idx
                        and not (allow_h8_benefic_caution and body in _NON_MALEFIC_H8_BENEFICS)
                    )
                    or (require_shuddha_saptama and s_lo == seventh_idx)
                ):
                    always_blocked = True
                    break
            if always_blocked:
                continue

        sign_base_deg = float((int(span.rashi) - 1) * 30)
        p0 = wrap_signed_degrees(asc_deg(lo) - sign_base_deg)
        p1 = wrap_signed_degrees(asc_deg(hi) - sign_base_deg)
        if p1 < 0.0:
            p1 += 30.0
        if p0 < -5.0 or p0 > p1:
            continue

        # Slice canonical Rasi Visha Ghatika (3-degree Lagna Tyajya bands across 12 signs).
        v_start_deg, v_end_deg = RASI_VISHA_GHATIKA_BANDS[span.rashi]
        vs_jd = _solve_lagna_degree_in_span(
            span, v_start_deg, asc_deg, p0=p0, p1=p1, lo=lo, hi=hi, sign_base_deg=sign_base_deg
        )
        ve_jd = _solve_lagna_degree_in_span(
            span, v_end_deg, asc_deg, p0=p0, p1=p1, lo=lo, hi=hi, sign_base_deg=sign_base_deg
        )
        if vs_jd is not None:
            cuts.append(vs_jd)
        if ve_jd is not None:
            cuts.append(ve_jd)
        if vs_jd is None and ve_jd is not None and p0 <= v_end_deg:
            vs_jd = span.start_jd
        elif ve_jd is None and vs_jd is not None and p1 >= v_start_deg:
            ve_jd = span.end_jd
        elif vs_jd is None and ve_jd is None and p0 >= v_start_deg and p1 <= v_end_deg:
            vs_jd = span.start_jd
            ve_jd = span.end_jd
        if vs_jd is not None and ve_jd is not None and ve_jd > vs_jd + _BOUNDARY_EPS_DAYS:
            s_d = int(v_start_deg)
            s_m = round((v_start_deg - s_d) * 60.0)
            e_d = int(v_end_deg)
            e_m = round((v_end_deg - e_d) * 60.0)
            visha_intervals.append((vs_jd, ve_jd, f"{s_d}°{s_m:02d}'-{e_d}°{e_m:02d}'"))

        # Slice exact Gandanta boundaries (3°20' entry/exit) so clean Lagna portions survive.
        # Fire rashis = 1, 5, 9; Water rashis = 4, 8, 12.
        if int(span.rashi) in (1, 5, 9):
            g_exit = _solve_lagna_degree_in_span(
                span,
                GANDANTA_ARC_DEG,
                asc_deg,
                p0=p0,
                p1=p1,
                lo=lo,
                hi=hi,
                sign_base_deg=sign_base_deg,
            )
            if g_exit is not None:
                cuts.append(g_exit)
        if int(span.rashi) in (4, 8, 12):
            g_enter = _solve_lagna_degree_in_span(
                span,
                30.0 - GANDANTA_ARC_DEG,
                asc_deg,
                p0=p0,
                p1=p1,
                lo=lo,
                hi=hi,
                sign_base_deg=sign_base_deg,
            )
            if g_enter is not None:
                cuts.append(g_enter)

        # Slice canonical Pushkara Navamsha arcs for micro-window pinpointing.
        for arc_start, arc_end, _ in PUSHKARA_NAVAMSHA_ARCS[span.rashi]:
            s_jd = _solve_lagna_degree_in_span(
                span, arc_start, asc_deg, p0=p0, p1=p1, lo=lo, hi=hi, sign_base_deg=sign_base_deg
            )
            e_jd = _solve_lagna_degree_in_span(
                span, arc_end, asc_deg, p0=p0, p1=p1, lo=lo, hi=hi, sign_base_deg=sign_base_deg
            )
            if s_jd is not None:
                cuts.append(s_jd)
            if e_jd is not None:
                cuts.append(e_jd)

        # Compute exact Pushkara Bhaga peak spans without fragmenting below min_window_minutes.
        bhaga_deg = PUSHKARA_BHAGA_DEGREES[span.rashi]
        b_start_deg = max(0.0, bhaga_deg - PUSHKARA_BHAGA_ORB_DEG)
        b_end_deg = min(30.0, bhaga_deg + PUSHKARA_BHAGA_ORB_DEG)
        bs_jd = _solve_lagna_degree_in_span(
            span, b_start_deg, asc_deg, p0=p0, p1=p1, lo=lo, hi=hi, sign_base_deg=sign_base_deg
        )
        be_jd = _solve_lagna_degree_in_span(
            span, b_end_deg, asc_deg, p0=p0, p1=p1, lo=lo, hi=hi, sign_base_deg=sign_base_deg
        )
        if bs_jd is None and be_jd is not None and p0 <= b_end_deg:
            bs_jd = span.start_jd
        elif be_jd is None and bs_jd is not None and p1 >= b_start_deg:
            be_jd = span.end_jd
        if bs_jd is not None and be_jd is not None and be_jd > bs_jd + _BOUNDARY_EPS_DAYS:
            bhaga_spans.append(
                PushkaraBhagaSpan(
                    rashi=span.rashi,
                    exact_deg=bhaga_deg,
                    start_jd=bs_jd,
                    end_jd=be_jd,
                    start_utc=jd_ut_to_datetime_utc(bs_jd),
                    end_utc=jd_ut_to_datetime_utc(be_jd),
                )
            )

    return cuts, bhaga_spans, visha_intervals


def _dedup_sorted_cuts(raw_cuts: list[float], *, min_jd: float, max_jd: float) -> list[float]:
    clamped = sorted(
        c for c in raw_cuts if min_jd - _BOUNDARY_EPS_DAYS <= c <= max_jd + _BOUNDARY_EPS_DAYS
    )
    merged: list[float] = [min_jd]
    for point in clamped:
        bounded = min(max(point, min_jd), max_jd)
        if bounded - merged[-1] > _BOUNDARY_EPS_DAYS:
            merged.append(bounded)
    if max_jd - merged[-1] > _BOUNDARY_EPS_DAYS:
        merged.append(max_jd)
    else:
        merged[-1] = max_jd
    return merged


def _build_blocked_intervals(
    almanac: PanchangAlmanac,
    *,
    hard_exclude_gulika_kalam: bool = True,
) -> tuple[list[BlockedTimeInterval], TimeWindow | None]:
    blocked: list[BlockedTimeInterval] = [
        BlockedTimeInterval(
            "Rahu Kalam", almanac.rahu_kalam.start_jd_ut, almanac.rahu_kalam.end_jd_ut
        ),
        BlockedTimeInterval(
            "Yamagandam", almanac.yamagandam.start_jd_ut, almanac.yamagandam.end_jd_ut
        ),
    ]
    advisory_gulika: TimeWindow | None = None
    if hard_exclude_gulika_kalam:
        blocked.append(
            BlockedTimeInterval(
                "Gulika Kalam", almanac.gulika_kalam.start_jd_ut, almanac.gulika_kalam.end_jd_ut
            )
        )
    else:
        advisory_gulika = almanac.gulika_kalam
    for d in almanac.durmuhurtam:
        blocked.append(
            BlockedTimeInterval(
                f"Durmuhurtam ({d.period.title()} #{d.muhurta_index})",
                d.start_jd_ut,
                d.end_jd_ut,
            )
        )
    for v in almanac.varjyam:
        blocked.append(
            BlockedTimeInterval(
                f"Varjyam ({v.nakshatra_name})",
                v.start_jd_ut,
                v.end_jd_ut,
            )
        )
    return blocked, advisory_gulika


def _additional_karana_cuts(
    *,
    start_after_jd: float,
    limit_jd: float,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
) -> list[float]:
    """Find any 3rd Karana transition inside `[sunrise, next_sunrise)` (~6 deg elongation)."""
    if start_after_jd >= limit_jd - _BOUNDARY_EPS_DAYS:
        return []

    def diff_deg(t: float) -> float:
        sun_l = engine.calculate_planet_position(
            t, PlanetBody.SUN, ayanamsa=ayanamsa, node_type=node_type
        ).longitude
        moon_l = engine.calculate_planet_position(
            t, PlanetBody.MOON, ayanamsa=ayanamsa, node_type=node_type
        ).longitude
        return (moon_l - sun_l) % 360.0

    cuts: list[float] = []
    cur = start_after_jd + 1e-4
    while cur < limit_jd - 1e-4:
        cur_angle = diff_deg(cur)
        idx = min(int(cur_angle // 6.0), 59)
        next_target = ((idx + 1) % 60) * 6.0
        step_limit = min(limit_jd, cur + 0.75)
        if wrap_signed_degrees(diff_deg(step_limit) - next_target) < 0.0:
            break
        hit = find_signed_angle_crossing(diff_deg, cur, step_limit, next_target, tol_days=1e-6)
        if hit is None or hit[0] >= limit_jd - _BOUNDARY_EPS_DAYS:
            break
        cuts.append(hit[0])
        cur = hit[0] + 1e-4
    return cuts


def _moon_rashi_ingress_cuts(
    *,
    start_jd: float,
    end_jd: float,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
) -> list[float]:
    """Return exact Moon Rashi ingress instants inside ``[start_jd, end_jd)`` if any."""

    def moon_lon(jd: float) -> float:
        return engine.calculate_planet_position(
            jd, PlanetBody.MOON, ayanamsa=ayanamsa, node_type=node_type
        ).longitude

    s0 = sign_index_from_longitude(moon_lon(start_jd))
    s1 = sign_index_from_longitude(moon_lon(end_jd))
    if s0 == s1:
        return []
    next_sign = (s0 + 1) % 12
    hit = find_signed_angle_crossing(
        moon_lon,
        start_jd,
        end_jd,
        float(next_sign * 30),
        tol_days=1e-6,
    )
    if hit is None:
        return []
    return [hit[0]]


def _surya_sankramana_instants(
    *,
    start_jd: float,
    end_jd: float,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
) -> tuple[float, ...]:
    """Return exact solar Rashi ingress instants within ``+-16 Ghatis`` of ``[start_jd, end_jd]``."""
    pad = SIXTEEN_GHATI_DAYS + 0.05
    lo = start_jd - pad
    hi = end_jd + pad

    def sun_lon(jd: float) -> float:
        return engine.calculate_planet_position(
            jd, PlanetBody.SUN, ayanamsa=ayanamsa, node_type=node_type
        ).longitude

    s0 = sign_index_from_longitude(sun_lon(lo))
    s1 = sign_index_from_longitude(sun_lon(hi))
    if s0 == s1:
        return ()
    target_deg = float(((s0 + 1) % 12) * 30)
    hit = find_signed_angle_crossing(sun_lon, lo, hi, target_deg, tol_days=1e-6)
    if hit is None:
        return ()
    return (hit[0],)


def slice_day_candidate_windows(
    *,
    sunrise_jd: float,
    sunset_jd: float,
    next_sunrise_jd: float,
    almanac: PanchangAlmanac,
    location: GeoLocation,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
    min_window_minutes: int,
    daytime_only: bool,
    include_rejected_windows: bool,
    require_shuddha_saptama: bool = False,
    allow_h8_benefic_caution: bool = False,
    hard_exclude_gulika_kalam: bool = True,
) -> tuple[CandidateSlice, ...]:
    """Slice a single Vedic day ``[sunrise_jd, next_sunrise_jd)`` into clean non-overlapping cuts."""
    lagna_spans = find_lagna_sign_spans(
        start_jd=sunrise_jd,
        end_jd=next_sunrise_jd,
        location=location,
        ayanamsa=ayanamsa,
        engine=engine,
    )
    lagna_cuts, bhaga_spans, visha_intervals = _collect_lagna_sub_cuts(
        lagna_spans=lagna_spans,
        location=location,
        ayanamsa=ayanamsa,
        node_type=node_type,
        engine=engine,
        require_shuddha_saptama=require_shuddha_saptama,
        include_rejected_windows=include_rejected_windows,
        allow_h8_benefic_caution=allow_h8_benefic_caution,
    )
    blocked, advisory_gulika = _build_blocked_intervals(
        almanac, hard_exclude_gulika_kalam=hard_exclude_gulika_kalam
    )

    cuts: list[float] = [sunrise_jd, sunset_jd, next_sunrise_jd, *lagna_cuts]
    tithi_gandanta_intervals: list[tuple[float, float]] = []

    # Add intra-day Panchang limb transitions, opening-Ghati Yoga arcs, & Tithi Gandanta cuts.
    for span in (
        almanac.tithi_window,
        almanac.next_tithi_window,
    ):
        if span is not None:
            cuts.extend((span.start_jd_ut, span.end_jd_ut))
            if span.index_number in _PURNA_TITHIS:
                tg_start = span.end_jd_ut - _TITHI_GANDANTA_DAYS
                cuts.append(tg_start)
                tithi_gandanta_intervals.append((tg_start, span.end_jd_ut))
            if span.index_number in _NANDA_TITHIS:
                tg_end = span.start_jd_ut + _TITHI_GANDANTA_DAYS
                cuts.append(tg_end)
                tithi_gandanta_intervals.append((span.start_jd_ut, tg_end))

    for span in (
        almanac.nakshatra_window,
        almanac.next_nakshatra_window,
        almanac.karana_window,
        almanac.next_karana_window,
    ):
        if span is not None:
            cuts.extend((span.start_jd_ut, span.end_jd_ut))

    for y_span in (almanac.yoga_window, almanac.next_yoga_window):
        if y_span is not None:
            cuts.extend((y_span.start_jd_ut, y_span.end_jd_ut))
            if y_span.name == "Parigha":
                cuts.append(0.5 * (y_span.start_jd_ut + y_span.end_jd_ut))
            else:
                cutoff_days = _OPENING_DEFECT_YOGA_DAYS.get(y_span.name)
                if cutoff_days is not None:
                    arc_cut = min(y_span.end_jd_ut, y_span.start_jd_ut + cutoff_days)
                    cuts.append(arc_cut)

    solar_midday_jd = 0.5 * (sunrise_jd + sunset_jd)
    if almanac.lunar_calendar.amanta_masa == "Kartika" and (
        almanac.tithi_window.index_number == 1
        or (almanac.next_tithi_window is not None and almanac.next_tithi_window.index_number == 1)
    ):
        cuts.append(solar_midday_jd)

    sankranti_instants = _surya_sankramana_instants(
        start_jd=sunrise_jd,
        end_jd=next_sunrise_jd,
        ayanamsa=ayanamsa,
        node_type=node_type,
        engine=engine,
    )
    for sk_jd in sankranti_instants:
        cuts.extend((sk_jd - SIXTEEN_GHATI_DAYS, sk_jd + SIXTEEN_GHATI_DAYS))

    if almanac.next_karana_window is not None:
        cuts.extend(
            _additional_karana_cuts(
                start_after_jd=almanac.next_karana_window.end_jd_ut,
                limit_jd=next_sunrise_jd,
                ayanamsa=ayanamsa,
                node_type=node_type,
                engine=engine,
            )
        )

    cuts.extend(
        _moon_rashi_ingress_cuts(
            start_jd=sunrise_jd,
            end_jd=next_sunrise_jd,
            ayanamsa=ayanamsa,
            node_type=node_type,
            engine=engine,
        )
    )

    # Split at Abhijit Muhurta if active & not Wednesday.
    if not almanac.abhijit_muhurta.is_avoided_on_wednesday:
        cuts.extend((almanac.abhijit_muhurta.start_jd_ut, almanac.abhijit_muhurta.end_jd_ut))

    for blk in blocked:
        cuts.extend((blk.start_jd, blk.end_jd))
    if advisory_gulika is not None:
        cuts.extend((advisory_gulika.start_jd_ut, advisory_gulika.end_jd_ut))

    sorted_cuts = _dedup_sorted_cuts(cuts, min_jd=sunrise_jd, max_jd=next_sunrise_jd)
    min_days = min_window_minutes / 1440.0

    candidates: list[CandidateSlice] = []
    for idx in range(len(sorted_cuts) - 1):
        a = sorted_cuts[idx]
        b = sorted_cuts[idx + 1]
        if (b - a) + 1e-9 < min_days:
            continue
        mid = 0.5 * (a + b)
        if daytime_only and mid >= sunset_jd:
            continue

        slice_blockers = tuple(
            item.label
            for item in blocked
            if min(b, item.end_jd) - max(a, item.start_jd) > _BOUNDARY_EPS_DAYS
        )
        if slice_blockers and not include_rejected_windows:
            continue

        in_tithi_gandanta = any(
            min(b, tg_end) - max(a, tg_start) > _BOUNDARY_EPS_DAYS
            for tg_start, tg_end in tithi_gandanta_intervals
        )
        if in_tithi_gandanta and not include_rejected_windows:
            continue

        visha_band: str | None = None
        for vs, ve, band_label in visha_intervals:
            if min(b, ve) - max(a, vs) > _BOUNDARY_EPS_DAYS:
                visha_band = band_label
                break
        if visha_band is not None and not include_rejected_windows:
            continue

        sankranti_min_dist = (
            min(abs(mid - sk) for sk in sankranti_instants) if sankranti_instants else None
        )

        lagna_rashi = lagna_spans[0].rashi
        for l_span in lagna_spans:
            if l_span.start_jd <= mid < l_span.end_jd:
                lagna_rashi = l_span.rashi
                break

        matching_bhaga: PushkaraBhagaSpan | None = None
        for bh in bhaga_spans:
            if min(b, bh.end_jd) - max(a, bh.start_jd) > _BOUNDARY_EPS_DAYS:
                matching_bhaga = bh
                break

        gulika_overlap = bool(
            advisory_gulika is not None
            and min(b, advisory_gulika.end_jd_ut) - max(a, advisory_gulika.start_jd_ut)
            > _BOUNDARY_EPS_DAYS
        )

        candidates.append(
            CandidateSlice(
                start_jd=a,
                end_jd=b,
                midpoint_jd=mid,
                lagna_rashi=lagna_rashi,
                timing_blockers=slice_blockers,
                pushkara_bhaga_span=matching_bhaga,
                in_tithi_gandanta=in_tithi_gandanta,
                lagna_tyajya_band=visha_band,
                sankranti_min_dist_days=sankranti_min_dist,
                solar_midday_jd=solar_midday_jd,
                gulika_kalam_overlap=gulika_overlap,
            )
        )

    return tuple(candidates)


def carve_abhijit_fallback_slices(
    *,
    sunrise_jd: float,
    sunset_jd: float,
    almanac: PanchangAlmanac,
    location: GeoLocation,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
    min_window_minutes: int,
    hard_exclude_gulika_kalam: bool = True,
) -> tuple[CandidateSlice, ...]:
    """Carve standalone Abhijit Muhurtam (~48m solar noon) subtracting Kalams/Durmuhurtam/Varjyam."""
    if almanac.abhijit_muhurta.is_avoided_on_wednesday:
        return ()

    ab_start = almanac.abhijit_muhurta.start_jd_ut
    ab_end = almanac.abhijit_muhurta.end_jd_ut
    if ab_end <= ab_start:
        return ()

    blocked, advisory_gulika = _build_blocked_intervals(
        almanac, hard_exclude_gulika_kalam=hard_exclude_gulika_kalam
    )
    lagna_spans = find_lagna_sign_spans(
        start_jd=ab_start,
        end_jd=ab_end,
        location=location,
        ayanamsa=ayanamsa,
        engine=engine,
    )
    cuts: list[float] = [ab_start, ab_end]
    for span in lagna_spans:
        cuts.extend((span.start_jd, span.end_jd))
    for blk in blocked:
        cuts.extend((blk.start_jd, blk.end_jd))
    if advisory_gulika is not None:
        cuts.extend((advisory_gulika.start_jd_ut, advisory_gulika.end_jd_ut))
    tithi_gandanta_intervals: list[tuple[float, float]] = []
    for t_span in (almanac.tithi_window, almanac.next_tithi_window):
        if t_span is not None:
            if t_span.index_number in _PURNA_TITHIS:
                tg_start = t_span.end_jd_ut - _TITHI_GANDANTA_DAYS
                cuts.append(tg_start)
                tithi_gandanta_intervals.append((tg_start, t_span.end_jd_ut))
            if t_span.index_number in _NANDA_TITHIS:
                tg_end = t_span.start_jd_ut + _TITHI_GANDANTA_DAYS
                cuts.append(tg_end)
                tithi_gandanta_intervals.append((t_span.start_jd_ut, tg_end))
    sankranti_instants = _surya_sankramana_instants(
        start_jd=ab_start,
        end_jd=ab_end,
        ayanamsa=ayanamsa,
        node_type=node_type,
        engine=engine,
    )
    sorted_cuts = _dedup_sorted_cuts(cuts, min_jd=ab_start, max_jd=ab_end)
    min_days = min_window_minutes / 1440.0
    solar_midday_jd = 0.5 * (sunrise_jd + sunset_jd)

    out: list[CandidateSlice] = []
    for idx in range(len(sorted_cuts) - 1):
        a = sorted_cuts[idx]
        b = sorted_cuts[idx + 1]
        if (b - a) + 1e-9 < min_days:
            continue
        mid = 0.5 * (a + b)
        if any(
            min(b, item.end_jd) - max(a, item.start_jd) > _BOUNDARY_EPS_DAYS for item in blocked
        ):
            continue
        if any(
            min(b, tg_end) - max(a, tg_start) > _BOUNDARY_EPS_DAYS
            for tg_start, tg_end in tithi_gandanta_intervals
        ):
            continue
        lagna_rashi = lagna_spans[0].rashi
        for l_span in lagna_spans:
            if l_span.start_jd <= mid < l_span.end_jd:
                lagna_rashi = l_span.rashi
                break
        sankranti_dist = (
            min(abs(mid - sk) for sk in sankranti_instants) if sankranti_instants else None
        )
        gulika_overlap = bool(
            advisory_gulika is not None
            and min(b, advisory_gulika.end_jd_ut) - max(a, advisory_gulika.start_jd_ut)
            > _BOUNDARY_EPS_DAYS
        )
        out.append(
            CandidateSlice(
                start_jd=a,
                end_jd=b,
                midpoint_jd=mid,
                lagna_rashi=lagna_rashi,
                timing_blockers=(),
                pushkara_bhaga_span=None,
                in_tithi_gandanta=False,
                lagna_tyajya_band=None,
                sankranti_min_dist_days=sankranti_dist,
                solar_midday_jd=solar_midday_jd,
                gulika_kalam_overlap=gulika_overlap,
            )
        )
    return tuple(out)
