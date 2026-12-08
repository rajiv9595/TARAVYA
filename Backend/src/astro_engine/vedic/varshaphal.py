"""Tajika Varshaphal (Annual Solar Return), Panchadhikari, Varsheshwar, Mudda Dasha & Sahams."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final, Literal

from src.astro_engine.core.ayanamsa import calculate_ayanamsa_ut
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.houses import calculate_houses
from src.astro_engine.core.julian import jd_ut_to_datetime_utc
from src.astro_engine.core.root_finding import find_signed_angle_crossing
from src.astro_engine.core.timezone import resolve_iana_timezone
from src.astro_engine.core.types import (
    Ayanamsa,
    GeoLocation,
    HouseSystem,
    NodeType,
    PlanetBody,
    normalize_degrees,
)
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.vedic.chart import VedicChartContext
from src.astro_engine.vedic.constants import (
    CLASSICAL_SEVEN_PLANETS,
    DEBILITATION_DEGREES,
    SIGN_LORDS,
    Rashi,
    circular_distance_deg,
    nakshatra_and_pada_from_longitude,
    rashi_from_longitude,
    whole_sign_house,
)
from src.astro_engine.vedic.dashas import VIMSHOTTARI_CYCLE, VIMSHOTTARI_TOTAL_YEARS
from src.astro_engine.vedic.dignities import (
    CompoundRelation,
    PlanetDignity,
    compute_compound_relation,
    evaluate_all_dignities,
)
from src.astro_engine.vedic.panchang import PanchangResult, calculate_panchang
from src.astro_engine.vedic.planets import VedicPlanetState, calculate_vedic_planets
from src.astro_engine.vedic.vargas import VargaDivision, calculate_varga_sign_and_degree

# Classical Tajika Neelakanthi Tri-Rashi Pati table: (Varsha Lagna, is_daytime) -> PlanetBody.
_TRI_RASHI_PATI: Final[dict[tuple[Rashi, bool], PlanetBody]] = {
    (Rashi.ARIES, True): PlanetBody.SUN,
    (Rashi.ARIES, False): PlanetBody.JUPITER,
    (Rashi.TAURUS, True): PlanetBody.VENUS,
    (Rashi.TAURUS, False): PlanetBody.MOON,
    (Rashi.GEMINI, True): PlanetBody.SATURN,
    (Rashi.GEMINI, False): PlanetBody.MERCURY,
    (Rashi.CANCER, True): PlanetBody.VENUS,
    (Rashi.CANCER, False): PlanetBody.MARS,
    (Rashi.LEO, True): PlanetBody.JUPITER,
    (Rashi.LEO, False): PlanetBody.SUN,
    (Rashi.VIRGO, True): PlanetBody.MOON,
    (Rashi.VIRGO, False): PlanetBody.VENUS,
    (Rashi.LIBRA, True): PlanetBody.MERCURY,
    (Rashi.LIBRA, False): PlanetBody.SATURN,
    (Rashi.SCORPIO, True): PlanetBody.MARS,
    (Rashi.SCORPIO, False): PlanetBody.VENUS,
    (Rashi.SAGITTARIUS, True): PlanetBody.SATURN,
    (Rashi.SAGITTARIUS, False): PlanetBody.SATURN,
    (Rashi.CAPRICORN, True): PlanetBody.MARS,
    (Rashi.CAPRICORN, False): PlanetBody.MARS,
    (Rashi.AQUARIUS, True): PlanetBody.JUPITER,
    (Rashi.AQUARIUS, False): PlanetBody.JUPITER,
    (Rashi.PISCES, True): PlanetBody.MOON,
    (Rashi.PISCES, False): PlanetBody.MARS,
}

# Classical Egyptian/Tajika Bounds (Hadda) in each sign [upper_deg, lord].
_TAJIKA_HADDA_BOUNDS: Final[dict[Rashi, tuple[tuple[float, PlanetBody], ...]]] = {
    Rashi.ARIES: (
        (6.0, PlanetBody.JUPITER),
        (12.0, PlanetBody.VENUS),
        (20.0, PlanetBody.MERCURY),
        (25.0, PlanetBody.MARS),
        (30.0, PlanetBody.SATURN),
    ),
    Rashi.TAURUS: (
        (8.0, PlanetBody.VENUS),
        (14.0, PlanetBody.MERCURY),
        (22.0, PlanetBody.JUPITER),
        (27.0, PlanetBody.SATURN),
        (30.0, PlanetBody.MARS),
    ),
    Rashi.GEMINI: (
        (6.0, PlanetBody.MERCURY),
        (12.0, PlanetBody.JUPITER),
        (17.0, PlanetBody.VENUS),
        (24.0, PlanetBody.MARS),
        (30.0, PlanetBody.SATURN),
    ),
    Rashi.CANCER: (
        (7.0, PlanetBody.MARS),
        (13.0, PlanetBody.VENUS),
        (19.0, PlanetBody.MERCURY),
        (26.0, PlanetBody.JUPITER),
        (30.0, PlanetBody.SATURN),
    ),
    Rashi.LEO: (
        (6.0, PlanetBody.JUPITER),
        (11.0, PlanetBody.VENUS),
        (18.0, PlanetBody.SATURN),
        (24.0, PlanetBody.MERCURY),
        (30.0, PlanetBody.MARS),
    ),
    Rashi.VIRGO: (
        (7.0, PlanetBody.MERCURY),
        (17.0, PlanetBody.VENUS),
        (21.0, PlanetBody.JUPITER),
        (28.0, PlanetBody.MARS),
        (30.0, PlanetBody.SATURN),
    ),
    Rashi.LIBRA: (
        (6.0, PlanetBody.SATURN),
        (14.0, PlanetBody.MERCURY),
        (21.0, PlanetBody.JUPITER),
        (28.0, PlanetBody.VENUS),
        (30.0, PlanetBody.MARS),
    ),
    Rashi.SCORPIO: (
        (7.0, PlanetBody.MARS),
        (11.0, PlanetBody.VENUS),
        (19.0, PlanetBody.MERCURY),
        (24.0, PlanetBody.JUPITER),
        (30.0, PlanetBody.SATURN),
    ),
    Rashi.SAGITTARIUS: (
        (12.0, PlanetBody.JUPITER),
        (17.0, PlanetBody.VENUS),
        (21.0, PlanetBody.MERCURY),
        (26.0, PlanetBody.SATURN),
        (30.0, PlanetBody.MARS),
    ),
    Rashi.CAPRICORN: (
        (7.0, PlanetBody.MERCURY),
        (14.0, PlanetBody.JUPITER),
        (22.0, PlanetBody.VENUS),
        (26.0, PlanetBody.SATURN),
        (30.0, PlanetBody.MARS),
    ),
    Rashi.AQUARIUS: (
        (7.0, PlanetBody.MERCURY),
        (13.0, PlanetBody.VENUS),
        (20.0, PlanetBody.JUPITER),
        (25.0, PlanetBody.MARS),
        (30.0, PlanetBody.SATURN),
    ),
    Rashi.PISCES: (
        (12.0, PlanetBody.VENUS),
        (16.0, PlanetBody.JUPITER),
        (19.0, PlanetBody.MERCURY),
        (28.0, PlanetBody.MARS),
        (30.0, PlanetBody.SATURN),
    ),
}

_DEEPTAMSHA_ORBS: Final[dict[PlanetBody, float]] = {
    PlanetBody.SUN: 15.0,
    PlanetBody.MOON: 12.0,
    PlanetBody.MARS: 8.0,
    PlanetBody.MERCURY: 7.0,
    PlanetBody.JUPITER: 9.0,
    PlanetBody.VENUS: 7.0,
    PlanetBody.SATURN: 9.0,
}

# Relative mean speed ranking (0 = fastest, 6 = slowest) for Tajika Ithasala / Ishrafa.
_TAJIKA_SPEED_RANK: Final[dict[PlanetBody, int]] = {
    PlanetBody.MOON: 0,
    PlanetBody.MERCURY: 1,
    PlanetBody.VENUS: 2,
    PlanetBody.SUN: 3,
    PlanetBody.MARS: 4,
    PlanetBody.JUPITER: 5,
    PlanetBody.SATURN: 6,
}

_RELATION_FRACTION: Final[dict[CompoundRelation, float]] = {
    CompoundRelation.ADHI_MITRA: 0.75,
    CompoundRelation.MITRA: 0.50,
    CompoundRelation.SAMA: 0.375,
    CompoundRelation.SHATRU: 0.25,
    CompoundRelation.ADHI_SHATRU: 0.125,
}

_FRIENDLY_TAJIKA_ASPECT_HOUSES: Final[frozenset[int]] = frozenset({1, 3, 5, 7, 9, 11})
_INIMICAL_TAJIKA_ASPECT_HOUSES: Final[frozenset[int]] = frozenset({4, 10})
_ALL_TAJIKA_ASPECT_HOUSES: Final[frozenset[int]] = frozenset({1, 3, 4, 5, 7, 9, 10, 11})

_VIMSHOTTARI_INDEX: Final[dict[PlanetBody, int]] = {
    body: idx for idx, (body, _) in enumerate(VIMSHOTTARI_CYCLE)
}
_VIMSHOTTARI_YEARS: Final[dict[PlanetBody, float]] = dict(VIMSHOTTARI_CYCLE)


@dataclass(frozen=True, slots=True)
class PanchavargiyaBalaBreakdown:
    """5-fold Tajika Panchavargiya strength on the classical 0.0..20.0 Biswa scale."""

    body: PlanetBody
    kshetra_bala: float
    uchcha_bala: float
    hadda_bala: float
    drekkana_bala: float
    navamsha_bala: float
    total_biswas: float
    hadda_lord: PlanetBody


@dataclass(frozen=True, slots=True)
class PanchadhikariSet:
    """The 5 Tajika Varshaphal office-bearers plus selected Varsheshwar."""

    muntha_lord: PlanetBody
    birth_lagna_lord: PlanetBody
    varsha_lagna_lord: PlanetBody
    tri_rashi_pati: PlanetBody
    din_ratri_pati: PlanetBody
    varsheshwar: PlanetBody
    varsheshwar_biswas: float
    varsheshwar_aspects_lagna: bool
    varsheshwar_house_from_lagna: int
    selection_reason: str


@dataclass(frozen=True, slots=True)
class MuddaDashaPeriod:
    """Single compressed 1-year Mudda Dasha segment inside `[solar_return, next_solar_return)`."""

    index: int
    lord: PlanetBody
    start_jd_ut: float
    end_jd_ut: float
    start_utc: datetime
    end_utc: datetime
    duration_days: float
    is_partial_balance: bool


@dataclass(frozen=True, slots=True)
class TajikaYoga:
    """Detected Tajika planetary aspect yoga (Ithasala, Ishrafa, or Kamboola)."""

    yoga_type: Literal["ithasala", "ishrafa", "kamboola"]
    faster_planet: PlanetBody
    slower_planet: PlanetBody
    house_distance: int
    degree_gap_in_sign: float
    effective_orb_deg: float
    description: str


@dataclass(frozen=True, slots=True)
class SahamPoint:
    """Sensitive Tajika Saham point computed with Day/Night reversal & +30-deg adjustment."""

    code: str
    name: str
    longitude: float
    rashi: Rashi
    degree_in_sign: float
    formula_used: str
    added_30_deg_adjustment: bool


@dataclass(frozen=True, slots=True)
class VarshaphalResult:
    """Complete Annual Solar Return (Tajika Varshaphal) computation bundle."""

    engine_version: str
    ayanamsa: Ayanamsa
    node_type: NodeType
    ayanamsa_deg: float
    birth_year: int
    varsha_year: int
    completed_years: int
    natal_sun_longitude: float
    solar_return_jd_ut: float
    solar_return_utc: datetime
    next_solar_return_jd_ut: float
    next_solar_return_utc: datetime
    solar_year_duration_days: float
    location: GeoLocation
    iana_timezone: str
    is_daytime_return: bool
    varsha_lagna_longitude: float
    varsha_lagna_rashi: Rashi
    muntha_rashi: Rashi
    muntha_house_from_varsha_lagna: int
    planets: dict[PlanetBody, VedicPlanetState]
    dignities: dict[PlanetBody, PlanetDignity]
    panchang: PanchangResult
    panchavargiya_bala: dict[PlanetBody, PanchavargiyaBalaBreakdown]
    panchadhikari: PanchadhikariSet
    mudda_dasha: tuple[MuddaDashaPeriod, ...]
    tajika_yogas: tuple[TajikaYoga, ...]
    sahams: tuple[SahamPoint, ...]


def _find_hadda_lord(rashi: Rashi, deg_in_sign: float) -> PlanetBody:
    for upper_deg, lord in _TAJIKA_HADDA_BOUNDS[rashi]:
        if deg_in_sign < upper_deg:
            return lord
    return _TAJIKA_HADDA_BOUNDS[rashi][-1][1]


def _score_relative_strength(
    body: PlanetBody,
    lord: PlanetBody,
    max_biswas: float,
    classical_rashis: dict[PlanetBody, Rashi],
) -> float:
    if body == lord:
        return max_biswas
    rel = compute_compound_relation(body, lord, classical_rashis)
    return max_biswas * _RELATION_FRACTION[rel]


def _compute_panchavargiya_bala(
    planet_states: dict[PlanetBody, VedicPlanetState],
    *,
    hora_rule: object,
) -> dict[PlanetBody, PanchavargiyaBalaBreakdown]:
    from src.astro_engine.vedic.config import HoraRule

    resolved_hora = hora_rule if isinstance(hora_rule, HoraRule) else HoraRule.PARASHARI
    classical_rashis = {b: planet_states[b].rashi for b in CLASSICAL_SEVEN_PLANETS}
    out: dict[PlanetBody, PanchavargiyaBalaBreakdown] = {}

    for body in CLASSICAL_SEVEN_PLANETS:
        state = planet_states[body]
        sign_lord = SIGN_LORDS[state.rashi]
        kshetra = _score_relative_strength(body, sign_lord, 7.5, classical_rashis)

        dist_from_deb = circular_distance_deg(state.longitude, DEBILITATION_DEGREES[body])
        uchcha = (dist_from_deb / 180.0) * 5.0

        hadda_lord = _find_hadda_lord(state.rashi, state.degree_in_sign)
        hadda = _score_relative_strength(body, hadda_lord, 3.75, classical_rashis)

        d3_sign, _, _, _ = calculate_varga_sign_and_degree(
            state.longitude, VargaDivision.D3, hora_rule=resolved_hora
        )
        drekkana = _score_relative_strength(body, SIGN_LORDS[d3_sign], 2.5, classical_rashis)

        d9_sign, _, _, _ = calculate_varga_sign_and_degree(
            state.longitude, VargaDivision.D9, hora_rule=resolved_hora
        )
        navamsha = _score_relative_strength(body, SIGN_LORDS[d9_sign], 1.25, classical_rashis)

        total = kshetra + uchcha + hadda + drekkana + navamsha
        out[body] = PanchavargiyaBalaBreakdown(
            body=body,
            kshetra_bala=kshetra,
            uchcha_bala=uchcha,
            hadda_bala=hadda,
            drekkana_bala=drekkana,
            navamsha_bala=navamsha,
            total_biswas=total,
            hadda_lord=hadda_lord,
        )
    return out


def _select_varsheshwar(
    *,
    varsha_lagna_rashi: Rashi,
    muntha_lord: PlanetBody,
    birth_lagna_lord: PlanetBody,
    varsha_lagna_lord: PlanetBody,
    tri_rashi_pati: PlanetBody,
    din_ratri_pati: PlanetBody,
    planet_states: dict[PlanetBody, VedicPlanetState],
    panchavargiya: dict[PlanetBody, PanchavargiyaBalaBreakdown],
) -> PanchadhikariSet:
    candidates_in_order = (
        muntha_lord,
        birth_lagna_lord,
        varsha_lagna_lord,
        tri_rashi_pati,
        din_ratri_pati,
    )
    unique_candidates: list[PlanetBody] = []
    for p in candidates_in_order:
        if p not in unique_candidates:
            unique_candidates.append(p)

    distances = {
        p: whole_sign_house(planet_states[p].rashi, varsha_lagna_rashi) for p in unique_candidates
    }
    friendly = [p for p in unique_candidates if distances[p] in _FRIENDLY_TAJIKA_ASPECT_HOUSES]
    inimical = [p for p in unique_candidates if distances[p] in _INIMICAL_TAJIKA_ASPECT_HOUSES]

    if friendly:
        winner = max(
            friendly,
            key=lambda p: (panchavargiya[p].total_biswas, -unique_candidates.index(p)),
        )
        tier_note = "Tajika friendly aspect to Varsha Lagna"
        aspects = True
    elif inimical:
        winner = max(
            inimical,
            key=lambda p: (panchavargiya[p].total_biswas, -unique_candidates.index(p)),
        )
        tier_note = "Tajika square (4/10) aspect to Varsha Lagna"
        aspects = True
    else:
        winner = muntha_lord
        tier_note = "No Panchadhikari aspects Varsha Lagna; Muntha Lord selected by fallback"
        aspects = False

    scores_summary = ", ".join(
        f"{p.value}={panchavargiya[p].total_biswas:.2f}(H{distances[p]})" for p in unique_candidates
    )
    reason = (
        f"Selected {winner.value} ({panchavargiya[winner].total_biswas:.2f}/20 Biswas): "
        f"{tier_note}. Candidates: [{scores_summary}]."
    )
    return PanchadhikariSet(
        muntha_lord=muntha_lord,
        birth_lagna_lord=birth_lagna_lord,
        varsha_lagna_lord=varsha_lagna_lord,
        tri_rashi_pati=tri_rashi_pati,
        din_ratri_pati=din_ratri_pati,
        varsheshwar=winner,
        varsheshwar_biswas=panchavargiya[winner].total_biswas,
        varsheshwar_aspects_lagna=aspects,
        varsheshwar_house_from_lagna=distances[winner],
        selection_reason=reason,
    )


def _find_solar_return_jd_ut(
    target_sun_lon: float,
    approx_jd_ut: float,
    *,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
) -> float:
    def sun_lon(jd: float) -> float:
        return engine.calculate_planet_position(
            jd, PlanetBody.SUN, ayanamsa=ayanamsa, node_type=node_type
        ).longitude

    scan_start = approx_jd_ut - 3.0
    scan_end = approx_jd_ut + 3.0
    step = 0.5
    t0 = scan_start
    while t0 < scan_end:
        t1 = min(t0 + step, scan_end)
        hit = find_signed_angle_crossing(sun_lon, t0, t1, target_sun_lon, tol_days=1e-7)
        if hit is not None:
            return hit[0]
        t0 = t1

    raise InvalidAstroConfigError(
        f"Could not bracket Solar Return around JD {approx_jd_ut:.4f} for Sun={target_sun_lon:.4f}"
    )


def _calculate_mudda_dasha(
    sr_jd: float,
    next_sr_jd: float,
    varsha_moon_lon: float,
) -> tuple[MuddaDashaPeriod, ...]:
    year_days = next_sr_jd - sr_jd
    nak, _, elapsed_frac = nakshatra_and_pada_from_longitude(varsha_moon_lon)
    start_lord = nak.lord
    start_idx = _VIMSHOTTARI_INDEX[start_lord]

    # Exact closed partition summing identically to VIMSHOTTARI_TOTAL_YEARS (= 120.0).
    segments: list[tuple[PlanetBody, float, bool]] = []
    first_years = _VIMSHOTTARI_YEARS[start_lord]
    rem_first = first_years * (1.0 - elapsed_frac)
    segments.append((start_lord, rem_first, elapsed_frac > 1e-6))

    for offset in range(1, 9):
        lord, yrs = VIMSHOTTARI_CYCLE[(start_idx + offset) % 9]
        segments.append((lord, yrs, False))

    if elapsed_frac > 1e-6:
        segments.append((start_lord, first_years * elapsed_frac, True))

    periods: list[MuddaDashaPeriod] = []
    cursor_jd = sr_jd
    total_seg = len(segments)
    for idx, (lord, dasha_years, is_partial) in enumerate(segments, start=1):
        if idx == total_seg:
            end_jd = next_sr_jd
        else:
            dur = year_days * (dasha_years / VIMSHOTTARI_TOTAL_YEARS)
            end_jd = cursor_jd + dur
        periods.append(
            MuddaDashaPeriod(
                index=idx,
                lord=lord,
                start_jd_ut=cursor_jd,
                end_jd_ut=end_jd,
                start_utc=jd_ut_to_datetime_utc(cursor_jd),
                end_utc=jd_ut_to_datetime_utc(end_jd),
                duration_days=end_jd - cursor_jd,
                is_partial_balance=is_partial,
            )
        )
        cursor_jd = end_jd

    return tuple(periods)


def _detect_tajika_yogas(
    planet_states: dict[PlanetBody, VedicPlanetState],
    *,
    varsha_lagna_lord: PlanetBody,
    muntha_lord: PlanetBody,
) -> tuple[TajikaYoga, ...]:
    yogas: list[TajikaYoga] = []
    ithasala_pairs: set[frozenset[PlanetBody]] = set()
    n = len(CLASSICAL_SEVEN_PLANETS)

    for i in range(n):
        for j in range(i + 1, n):
            p_a = CLASSICAL_SEVEN_PLANETS[i]
            p_b = CLASSICAL_SEVEN_PLANETS[j]
            st_a = planet_states[p_a]
            st_b = planet_states[p_b]

            house_dist = whole_sign_house(st_a.rashi, st_b.rashi)
            if house_dist not in _ALL_TAJIKA_ASPECT_HOUSES:
                continue

            eff_orb = 0.5 * (_DEEPTAMSHA_ORBS[p_a] + _DEEPTAMSHA_ORBS[p_b])
            if _TAJIKA_SPEED_RANK[p_a] < _TAJIKA_SPEED_RANK[p_b]:
                faster, st_fast = p_a, st_a
                slower, st_slow = p_b, st_b
            else:
                faster, st_fast = p_b, st_b
                slower, st_slow = p_a, st_a

            gap = st_slow.degree_in_sign - st_fast.degree_in_sign
            abs_gap = abs(gap)
            if abs_gap > eff_orb:
                continue

            # Applying vs separating requires direct faster body approaching slower degree in sign.
            if gap >= 0.0 and not st_fast.is_retrograde:
                ithasala_pairs.add(frozenset({faster, slower}))
                yogas.append(
                    TajikaYoga(
                        yoga_type="ithasala",
                        faster_planet=faster,
                        slower_planet=slower,
                        house_distance=house_dist,
                        degree_gap_in_sign=abs_gap,
                        effective_orb_deg=eff_orb,
                        description=(
                            f"Applying Ithasala between {faster.value.title()} "
                            f"({st_fast.degree_in_sign:.2f}°) and {slower.value.title()} "
                            f"({st_slow.degree_in_sign:.2f}°, orb {eff_orb:.1f}°)"
                        ),
                    )
                )
            elif gap < 0.0 and not st_fast.is_retrograde:
                yogas.append(
                    TajikaYoga(
                        yoga_type="ishrafa",
                        faster_planet=faster,
                        slower_planet=slower,
                        house_distance=house_dist,
                        degree_gap_in_sign=abs_gap,
                        effective_orb_deg=eff_orb,
                        description=(
                            f"Separating Ishrafa between {faster.value.title()} "
                            f"({st_fast.degree_in_sign:.2f}°) and {slower.value.title()} "
                            f"({st_slow.degree_in_sign:.2f}°)"
                        ),
                    )
                )

    # Kamboola Yoga: Moon forms Ithasala with Lagna Lord or Muntha Lord,
    # and Lagna Lord & Muntha Lord link via Ithasala (or share Lordship).
    link_l_m = (varsha_lagna_lord == muntha_lord) or (
        frozenset({varsha_lagna_lord, muntha_lord}) in ithasala_pairs
    )
    moon_linked_to = None
    if PlanetBody.MOON not in (varsha_lagna_lord, muntha_lord):
        if frozenset({PlanetBody.MOON, varsha_lagna_lord}) in ithasala_pairs:
            moon_linked_to = varsha_lagna_lord
        elif frozenset({PlanetBody.MOON, muntha_lord}) in ithasala_pairs:
            moon_linked_to = muntha_lord

    if link_l_m and moon_linked_to is not None:
        yogas.append(
            TajikaYoga(
                yoga_type="kamboola",
                faster_planet=PlanetBody.MOON,
                slower_planet=moon_linked_to,
                house_distance=whole_sign_house(
                    planet_states[PlanetBody.MOON].rashi, planet_states[moon_linked_to].rashi
                ),
                degree_gap_in_sign=abs(
                    planet_states[moon_linked_to].degree_in_sign
                    - planet_states[PlanetBody.MOON].degree_in_sign
                ),
                effective_orb_deg=0.5
                * (_DEEPTAMSHA_ORBS[PlanetBody.MOON] + _DEEPTAMSHA_ORBS[moon_linked_to]),
                description=(
                    f"Kamboola Yoga: Moon in Ithasala with {moon_linked_to.value.title()} "
                    f"connecting Varsha Lagna Lord ({varsha_lagna_lord.value.title()}) and "
                    f"Muntheshwar ({muntha_lord.value.title()})"
                ),
            )
        )

    return tuple(yogas)


def _compute_saham(
    *,
    code: str,
    name: str,
    a_lon: float,
    b_lon: float,
    lagna_lon: float,
    formula_used: str,
) -> SahamPoint:
    raw = normalize_degrees(a_lon - b_lon + lagna_lon)
    # Tajika Neelakanthi adjustment: add +30 deg when Lagna is NOT in forward arc [B -> A].
    arc_b_to_a = (a_lon - b_lon) % 360.0
    arc_b_to_lagna = (lagna_lon - b_lon) % 360.0
    needs_30 = (arc_b_to_lagna > arc_b_to_a) and (arc_b_to_a > 1e-9)
    lon = normalize_degrees(raw + 30.0) if needs_30 else raw
    sign = rashi_from_longitude(lon)
    return SahamPoint(
        code=code,
        name=name,
        longitude=lon,
        rashi=sign,
        degree_in_sign=lon - (int(sign) - 1) * 30.0,
        formula_used=formula_used,
        added_30_deg_adjustment=needs_30,
    )


def _compute_core_sahams(
    *,
    is_daytime: bool,
    lagna_lon: float,
    cusp_2_lon: float,
    planet_states: dict[PlanetBody, VedicPlanetState],
) -> tuple[SahamPoint, ...]:
    sun_lon = planet_states[PlanetBody.SUN].longitude
    moon_lon = planet_states[PlanetBody.MOON].longitude
    mars_lon = planet_states[PlanetBody.MARS].longitude
    mercury_lon = planet_states[PlanetBody.MERCURY].longitude
    venus_lon = planet_states[PlanetBody.VENUS].longitude
    saturn_lon = planet_states[PlanetBody.SATURN].longitude
    lord_2 = SIGN_LORDS[rashi_from_longitude(cusp_2_lon)]
    lord_2_lon = planet_states[lord_2].longitude

    specs: list[tuple[str, str, float, float, str]] = [
        (
            "punya",
            "Punya Saham (Fortune)",
            moon_lon if is_daytime else sun_lon,
            sun_lon if is_daytime else moon_lon,
            "Moon - Sun + Lagna" if is_daytime else "Sun - Moon + Lagna",
        ),
        (
            "vivaha",
            "Vivaha Saham (Marriage)",
            venus_lon if is_daytime else saturn_lon,
            saturn_lon if is_daytime else venus_lon,
            "Venus - Saturn + Lagna" if is_daytime else "Saturn - Venus + Lagna",
        ),
        (
            "karma",
            "Karma Saham (Profession)",
            mars_lon if is_daytime else mercury_lon,
            mercury_lon if is_daytime else mars_lon,
            "Mars - Mercury + Lagna" if is_daytime else "Mercury - Mars + Lagna",
        ),
        (
            "vidya",
            "Vidya Saham (Education)",
            sun_lon if is_daytime else moon_lon,
            moon_lon if is_daytime else sun_lon,
            "Sun - Moon + Lagna" if is_daytime else "Moon - Sun + Lagna",
        ),
        (
            "rajya",
            "Rajya Saham (Authority)",
            saturn_lon if is_daytime else sun_lon,
            sun_lon if is_daytime else saturn_lon,
            "Saturn - Sun + Lagna" if is_daytime else "Sun - Saturn + Lagna",
        ),
        (
            "artha",
            "Artha Saham (Wealth)",
            cusp_2_lon,
            lord_2_lon,
            f"Cusp 2 - {lord_2.value.title()} (2L) + Lagna",
        ),
    ]
    return tuple(
        _compute_saham(
            code=code,
            name=name,
            a_lon=a_lon,
            b_lon=b_lon,
            lagna_lon=lagna_lon,
            formula_used=formula,
        )
        for code, name, a_lon, b_lon, formula in specs
    )


def compute_varshaphal(
    *,
    natal_chart: VedicChartContext,
    varsha_year: int,
    engine: EphemerisEngine,
    varsha_location: GeoLocation | None = None,
    varsha_iana_timezone: str | None = None,
    ayanamsa: Ayanamsa | None = None,
    node_type: NodeType | None = None,
) -> VarshaphalResult:
    """Compute complete Tajika Annual Solar Return (Varshaphal) for ``varsha_year``."""
    eff_aya = ayanamsa or natal_chart.config.ayanamsa
    eff_node = node_type or natal_chart.config.node_type
    if not eff_aya.is_sidereal:
        raise InvalidAstroConfigError("Tajika Varshaphal requires a sidereal ayanamsa")

    birth_year = natal_chart.localized_birth.utc_datetime.year
    if varsha_year < birth_year:
        raise InvalidAstroConfigError(
            f"varsha_year ({varsha_year}) cannot precede birth year ({birth_year})"
        )
    if varsha_year > 2399:
        raise InvalidAstroConfigError(
            f"varsha_year ({varsha_year}) exceeds ephemeris range (max 2399)"
        )

    completed_years = varsha_year - birth_year
    natal_jd = natal_chart.julian_day.jd_ut
    natal_sun_lon = engine.calculate_planet_position(
        natal_jd, PlanetBody.SUN, ayanamsa=eff_aya, node_type=eff_node
    ).longitude

    if completed_years == 0:
        sr_jd = natal_jd
    else:
        sr_jd = _find_solar_return_jd_ut(
            natal_sun_lon,
            natal_jd + completed_years * 365.24219,
            ayanamsa=eff_aya,
            node_type=eff_node,
            engine=engine,
        )

    if varsha_year < 2399:
        next_sr_jd = _find_solar_return_jd_ut(
            natal_sun_lon,
            sr_jd + 365.24219,
            ayanamsa=eff_aya,
            node_type=eff_node,
            engine=engine,
        )
    else:
        next_sr_jd = sr_jd + 365.25

    eff_loc = varsha_location or natal_chart.location
    if varsha_iana_timezone and varsha_iana_timezone.strip():
        eff_tz = varsha_iana_timezone.strip()
    elif varsha_location is None:
        eff_tz = natal_chart.localized_birth.iana_timezone
    else:
        eff_tz = resolve_iana_timezone(eff_loc.latitude, eff_loc.longitude)

    aya_deg = calculate_ayanamsa_ut(sr_jd, ayanamsa=eff_aya, engine=engine)
    cfg = natal_chart.config
    varsha_lagna_lon, _, planet_states = calculate_vedic_planets(
        sr_jd,
        eff_loc,
        ayanamsa=eff_aya,
        node_type=eff_node,
        bhava_system=cfg.bhava_system,
        combustion_orbs=cfg.combustion_orbs,
        stationary_thresholds=cfg.stationary_thresholds,
        graha_yuddha_orb_deg=cfg.graha_yuddha_orb_deg,
        engine=engine,
    )
    varsha_lagna_rashi = rashi_from_longitude(varsha_lagna_lon)
    dignities = evaluate_all_dignities(planet_states, node_dignity_rule=cfg.node_dignity_rule)
    panchang = calculate_panchang(
        sr_jd,
        eff_loc,
        iana_timezone=eff_tz,
        ayanamsa=eff_aya,
        node_type=eff_node,
        sunrise_convention=cfg.sunrise_convention,
        engine=engine,
    )

    muntha_rashi = Rashi(((int(natal_chart.lagna_rashi) - 1 + completed_years) % 12) + 1)
    muntha_house = whole_sign_house(muntha_rashi, varsha_lagna_rashi)
    muntha_lord = SIGN_LORDS[muntha_rashi]
    birth_lagna_lord = SIGN_LORDS[natal_chart.lagna_rashi]
    varsha_lagna_lord = SIGN_LORDS[varsha_lagna_rashi]
    tri_rashi_pati = _TRI_RASHI_PATI[(varsha_lagna_rashi, panchang.is_daytime)]
    din_ratri_pati = (
        SIGN_LORDS[planet_states[PlanetBody.SUN].rashi]
        if panchang.is_daytime
        else SIGN_LORDS[planet_states[PlanetBody.MOON].rashi]
    )

    panchavargiya = _compute_panchavargiya_bala(planet_states, hora_rule=cfg.hora_rule)
    panchadhikari = _select_varsheshwar(
        varsha_lagna_rashi=varsha_lagna_rashi,
        muntha_lord=muntha_lord,
        birth_lagna_lord=birth_lagna_lord,
        varsha_lagna_lord=varsha_lagna_lord,
        tri_rashi_pati=tri_rashi_pati,
        din_ratri_pati=din_ratri_pati,
        planet_states=planet_states,
        panchavargiya=panchavargiya,
    )

    mudda_dasha = _calculate_mudda_dasha(
        sr_jd, next_sr_jd, planet_states[PlanetBody.MOON].longitude
    )
    tajika_yogas = _detect_tajika_yogas(
        planet_states, varsha_lagna_lord=varsha_lagna_lord, muntha_lord=muntha_lord
    )

    placidus = calculate_houses(
        sr_jd, eff_loc, house_system=HouseSystem.PLACIDUS, ayanamsa=eff_aya, engine=engine
    )
    sahams = _compute_core_sahams(
        is_daytime=panchang.is_daytime,
        lagna_lon=varsha_lagna_lon,
        cusp_2_lon=placidus.cusps[1],
        planet_states=planet_states,
    )

    return VarshaphalResult(
        engine_version=ENGINE_VERSION,
        ayanamsa=eff_aya,
        node_type=eff_node,
        ayanamsa_deg=aya_deg,
        birth_year=birth_year,
        varsha_year=varsha_year,
        completed_years=completed_years,
        natal_sun_longitude=natal_sun_lon,
        solar_return_jd_ut=sr_jd,
        solar_return_utc=jd_ut_to_datetime_utc(sr_jd),
        next_solar_return_jd_ut=next_sr_jd,
        next_solar_return_utc=jd_ut_to_datetime_utc(next_sr_jd),
        solar_year_duration_days=next_sr_jd - sr_jd,
        location=eff_loc,
        iana_timezone=eff_tz,
        is_daytime_return=panchang.is_daytime,
        varsha_lagna_longitude=varsha_lagna_lon,
        varsha_lagna_rashi=varsha_lagna_rashi,
        muntha_rashi=muntha_rashi,
        muntha_house_from_varsha_lagna=muntha_house,
        planets=planet_states,
        dignities=dignities,
        panchang=panchang,
        panchavargiya_bala=panchavargiya,
        panchadhikari=panchadhikari,
        mudda_dasha=mudda_dasha,
        tajika_yogas=tajika_yogas,
        sahams=sahams,
    )


def utc_now_jd_delta_note(utc_dt: datetime) -> datetime:
    """Ensure datetime is timezone-aware UTC."""
    return utc_dt if utc_dt.tzinfo is not None else utc_dt.replace(tzinfo=UTC)
