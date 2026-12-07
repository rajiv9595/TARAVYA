"""Complete 6-fold Parashari Shadbala (Virupas/Rupas) and Ishta/Kashta Phala."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Final
from zoneinfo import ZoneInfo

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.julian import jd_ut_to_datetime_utc
from src.astro_engine.core.types import (
    Ayanamsa,
    NodeType,
    PlanetBody,
    normalize_degrees,
)
from src.astro_engine.vedic.config import AbdaMasaRule, CheshtaBalaMethod
from src.astro_engine.vedic.constants import (
    CLASSICAL_SEVEN_PLANETS,
    DEBILITATION_DEGREES,
    SIGN_LORDS,
    Rashi,
    circular_distance_deg,
)
from src.astro_engine.vedic.dignities import (
    CompoundRelation,
    PlanetDignity,
    compute_compound_relation,
)
from src.astro_engine.vedic.panchang import _PYTHON_WEEKDAY_TO_VARA, VARA_LORDS, PanchangResult
from src.astro_engine.vedic.planets import BhavaBoundaries, VedicPlanetState
from src.astro_engine.vedic.vargas import VargaChart, VargaDivision

SAPTAVARGA_DIVISIONS: Final[tuple[VargaDivision, ...]] = (
    VargaDivision.D1,
    VargaDivision.D2,
    VargaDivision.D3,
    VargaDivision.D7,
    VargaDivision.D9,
    VargaDivision.D12,
    VargaDivision.D30,
)

_COMPOUND_SAPTAVARGA_VIRUPAS: Final[dict[CompoundRelation, float]] = {
    CompoundRelation.ADHI_MITRA: 22.5,
    CompoundRelation.MITRA: 15.0,
    CompoundRelation.SAMA: 7.5,
    CompoundRelation.SHATRU: 3.75,
    CompoundRelation.ADHI_SHATRU: 1.875,
}

NAISARGIKA_BALA_VIRUPAS: Final[dict[PlanetBody, float]] = {
    PlanetBody.SUN: 60.0,
    PlanetBody.MOON: 60.0 * 6.0 / 7.0,
    PlanetBody.VENUS: 60.0 * 5.0 / 7.0,
    PlanetBody.JUPITER: 60.0 * 4.0 / 7.0,
    PlanetBody.MERCURY: 60.0 * 3.0 / 7.0,
    PlanetBody.MARS: 60.0 * 2.0 / 7.0,
    PlanetBody.SATURN: 60.0 * 1.0 / 7.0,
}

MINIMUM_REQUIRED_RUPAS: Final[dict[PlanetBody, float]] = {
    PlanetBody.SUN: 6.5,
    PlanetBody.MOON: 6.0,
    PlanetBody.MARS: 5.0,
    PlanetBody.MERCURY: 7.0,
    PlanetBody.JUPITER: 6.5,
    PlanetBody.VENUS: 5.5,
    PlanetBody.SATURN: 5.0,
}

# J2000.0 tropical mean longitude (deg) and daily mean motion (deg/day) for BPHS Madhyama/Seeghrochha.
_J2000_MEAN_ELEMENTS: Final[dict[PlanetBody, tuple[float, float]]] = {
    PlanetBody.SUN: (280.46646, 0.98564736),
    PlanetBody.MERCURY: (252.250906, 4.09233445),
    PlanetBody.VENUS: (181.979801, 1.60213034),
    PlanetBody.MARS: (355.433000, 0.52403295),
    PlanetBody.JUPITER: (34.351519, 0.08309121),
    PlanetBody.SATURN: (50.077444, 0.03345965),
}

# Typical daily longitudinal speeds (deg/day) for explicit SPEED_RATIO fallback mode.
_MEAN_GEOCENTRIC_SPEED: Final[dict[PlanetBody, float]] = {
    PlanetBody.MARS: 0.524,
    PlanetBody.MERCURY: 1.383,
    PlanetBody.JUPITER: 0.083,
    PlanetBody.VENUS: 1.200,
    PlanetBody.SATURN: 0.033,
}


@dataclass(frozen=True, slots=True)
class SthanaBalaBreakdown:
    """Positional strength sub-components in Virupas."""

    uchcha: float
    saptavargaja: float
    ojhayugma: float
    kendradi: float
    drekkana: float
    total: float


@dataclass(frozen=True, slots=True)
class KalaBalaBreakdown:
    """Temporal strength sub-components in Virupas."""

    nathonnata: float
    paksha: float
    tribhaga: float
    abda: float
    masa: float
    vara: float
    hora: float
    ayana: float
    yuddha: float
    total: float


@dataclass(frozen=True, slots=True)
class PlanetShadbala:
    """Complete 6-fold strength for a classical planet."""

    body: PlanetBody
    sthana: SthanaBalaBreakdown
    dig: float
    kala: KalaBalaBreakdown
    cheshta: float
    naisargika: float
    drik: float
    total_virupas: float
    total_rupas: float
    required_rupas: float
    meets_minimum: bool
    ishta_phala: float
    kashta_phala: float


@dataclass(frozen=True, slots=True)
class ShadbalaResult:
    """Shadbala outputs across all 7 classical planets."""

    cheshta_method: CheshtaBalaMethod
    abda_masa_rule: AbdaMasaRule
    abda_lord: PlanetBody
    masa_lord: PlanetBody
    planets: dict[PlanetBody, PlanetShadbala]


def _saptavargaja_bala(
    body: PlanetBody,
    d1_dignity: PlanetDignity,
    d1_rashis: dict[PlanetBody, Rashi],
    varga_charts: dict[VargaDivision, VargaChart],
) -> float:
    """Sum Saptavargaja Virupas across D1, D2, D3, D7, D9, D12, D30 using D1 Maitri."""
    total = 0.0
    for div in SAPTAVARGA_DIVISIONS:
        if div == VargaDivision.D1:
            if d1_dignity.is_moolatrikona:
                total += 45.0
            elif d1_dignity.is_own_sign:
                total += 30.0
            elif d1_dignity.compound_relation is not None:
                total += _COMPOUND_SAPTAVARGA_VIRUPAS[d1_dignity.compound_relation]
            continue

        v_pos = varga_charts[div].planets[body]
        v_lord = SIGN_LORDS[v_pos.rashi]
        if v_lord == body:
            total += 30.0
        else:
            compound = compute_compound_relation(body, v_lord, d1_rashis)
            total += _COMPOUND_SAPTAVARGA_VIRUPAS[compound]
    return total


def _ojhayugma_bala(
    body: PlanetBody,
    d1_rashi: Rashi,
    d9_rashi: Rashi,
) -> float:
    female_planets = body in (PlanetBody.MOON, PlanetBody.VENUS)
    d1_even = (int(d1_rashi) % 2) == 0
    d9_even = (int(d9_rashi) % 2) == 0
    score = 0.0
    if (d1_even and female_planets) or (not d1_even and not female_planets):
        score += 15.0
    if (d9_even and female_planets) or (not d9_even and not female_planets):
        score += 15.0
    return score


def _kendradi_bala(house_1_to_12: int) -> float:
    if house_1_to_12 in (1, 4, 7, 10):
        return 60.0
    if house_1_to_12 in (2, 5, 8, 11):
        return 30.0
    return 15.0


def _drekkana_bala(body: PlanetBody, degree_in_sign: float) -> float:
    decanate = 1 if degree_in_sign < 10.0 else (2 if degree_in_sign < 20.0 else 3)
    if decanate == 1 and body in (PlanetBody.SUN, PlanetBody.MARS, PlanetBody.JUPITER):
        return 15.0
    if decanate == 2 and body in (PlanetBody.MERCURY, PlanetBody.SATURN):
        return 15.0
    if decanate == 3 and body in (PlanetBody.MOON, PlanetBody.VENUS):
        return 15.0
    return 0.0


def _dig_bala(body: PlanetBody, lon: float, boundaries: BhavaBoundaries) -> float:
    if body in (PlanetBody.MERCURY, PlanetBody.JUPITER):
        zero_cusp = boundaries.madhyas[6]  # 7th
    elif body in (PlanetBody.MOON, PlanetBody.VENUS):
        zero_cusp = boundaries.madhyas[9]  # 10th
    elif body == PlanetBody.SATURN:
        zero_cusp = boundaries.madhyas[0]  # 1st
    else:  # Sun, Mars
        zero_cusp = boundaries.madhyas[3]  # 4th
    return circular_distance_deg(lon, zero_cusp) / 3.0


def _nathonnata_bala(jd_ut: float, panchang: PanchangResult) -> dict[PlanetBody, float]:
    """Compute Nathonnata Virupas from local solar noon/midnight."""
    if panchang.is_daytime:
        solar_noon = 0.5 * (panchang.sunrise_jd_ut + panchang.sunset_jd_ut)
        # Distance from solar noon (0 at noon, ~0.5 day at midnight).
        dist_days = abs(jd_ut - solar_noon)
        half_span = 0.5 * (panchang.next_sunrise_jd_ut - panchang.sunrise_jd_ut)
    else:
        solar_midnight = 0.5 * (panchang.sunset_jd_ut + panchang.next_sunrise_jd_ut)
        dist_days = 0.5 * (panchang.next_sunrise_jd_ut - panchang.sunrise_jd_ut) - abs(
            jd_ut - solar_midnight
        )
        half_span = 0.5 * (panchang.next_sunrise_jd_ut - panchang.sunrise_jd_ut)

    nata_fraction = min(max(dist_days / max(half_span, 1e-6), 0.0), 1.0)
    nata = nata_fraction * 60.0
    unnata = 60.0 - nata
    return {
        PlanetBody.SUN: unnata,
        PlanetBody.JUPITER: unnata,
        PlanetBody.VENUS: unnata,
        PlanetBody.MOON: nata,
        PlanetBody.MARS: nata,
        PlanetBody.SATURN: nata,
        PlanetBody.MERCURY: 60.0,
    }


def _tribhaga_lord(jd_ut: float, panchang: PanchangResult) -> PlanetBody:
    if panchang.is_daytime:
        third = min(
            int(
                (
                    (jd_ut - panchang.sunrise_jd_ut)
                    / (panchang.sunset_jd_ut - panchang.sunrise_jd_ut)
                )
                * 3.0
            ),
            2,
        )
        return (PlanetBody.MERCURY, PlanetBody.SUN, PlanetBody.SATURN)[third]
    third = min(
        int(
            (
                (jd_ut - panchang.sunset_jd_ut)
                / (panchang.next_sunrise_jd_ut - panchang.sunset_jd_ut)
            )
            * 3.0
        ),
        2,
    )
    return (PlanetBody.MOON, PlanetBody.VENUS, PlanetBody.MARS)[third]


def _find_sankranti_jd(
    target_sign_deg: float,
    approx_start_jd: float,
    approx_end_jd: float,
    *,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
) -> float:
    """Bisect exact sidereal Sun ingress JD (UT) into ``target_sign_deg``."""
    lo, hi = approx_start_jd, approx_end_jd
    for _ in range(42):
        mid = 0.5 * (lo + hi)
        sun_lon = engine.calculate_planet_position(
            mid, PlanetBody.SUN, ayanamsa=ayanamsa, node_type=node_type
        ).longitude
        signed_diff = ((sun_lon - target_sign_deg + 180.0) % 360.0) - 180.0
        if signed_diff < 0.0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _compute_abda_masa_lords(
    jd_ut: float,
    sun_sidereal_lon: float,
    *,
    iana_timezone: str,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    rule: AbdaMasaRule,
    engine: EphemerisEngine,
) -> tuple[PlanetBody, PlanetBody]:
    """Compute Year (Abda) and Month (Masa) planetary lords."""
    if rule == AbdaMasaRule.AHARGANA_360:
        # Epoch Kaliyuga / standard 360-day modular rule relative to JD 588465.5 (Friday).
        ahargana = max(0, int(jd_ut - 588465.5))
        abda_weekday = (4 + (ahargana // 360) * 3) % 7
        masa_weekday = (4 + (ahargana // 30) * 2) % 7
        order = (
            PlanetBody.SUN,
            PlanetBody.MOON,
            PlanetBody.MARS,
            PlanetBody.MERCURY,
            PlanetBody.JUPITER,
            PlanetBody.VENUS,
            PlanetBody.SATURN,
        )
        return order[abda_weekday], order[masa_weekday]

    tz = ZoneInfo(iana_timezone)
    current_sign_idx = int(sun_sidereal_lon // 30.0) % 12
    deg_into_sign = sun_sidereal_lon % 30.0
    masa_est = jd_ut - (deg_into_sign / 0.9856)
    masa_jd = _find_sankranti_jd(
        current_sign_idx * 30.0,
        masa_est - 4.0,
        min(jd_ut + 1.0, masa_est + 4.0),
        ayanamsa=ayanamsa,
        node_type=node_type,
        engine=engine,
    )
    mesha_est = jd_ut - (sun_sidereal_lon / 0.9856)
    abda_jd = _find_sankranti_jd(
        0.0,
        mesha_est - 6.0,
        min(jd_ut + 1.0, mesha_est + 6.0),
        ayanamsa=ayanamsa,
        node_type=node_type,
        engine=engine,
    )

    masa_vara = _PYTHON_WEEKDAY_TO_VARA[
        jd_ut_to_datetime_utc(masa_jd).astimezone(tz).date().weekday()
    ]
    abda_vara = _PYTHON_WEEKDAY_TO_VARA[
        jd_ut_to_datetime_utc(abda_jd).astimezone(tz).date().weekday()
    ]
    return VARA_LORDS[abda_vara], VARA_LORDS[masa_vara]


def _is_mercury_benefic(
    planet_states: dict[PlanetBody, VedicPlanetState],
    moon_sun_dist: float,
) -> bool:
    """Mercury is benefic unless conjunct natural malefics (Sun/Mars/Saturn/Rahu/Ketu/Waning Moon)."""
    merc_rashi = planet_states[PlanetBody.MERCURY].rashi
    malefics = [
        PlanetBody.SUN,
        PlanetBody.MARS,
        PlanetBody.SATURN,
        PlanetBody.RAHU,
        PlanetBody.KETU,
    ]
    if moon_sun_dist <= 90.0:
        malefics.append(PlanetBody.MOON)
    return not any(planet_states[m].rashi == merc_rashi for m in malefics)


def _mean_longitude_tropical(body: PlanetBody, jd_tt: float) -> float:
    l0, n = _J2000_MEAN_ELEMENTS[body]
    return normalize_degrees(l0 + n * (jd_tt - 2451545.0))


def _cheshta_bala_for_tara_graha(
    body: PlanetBody,
    state: VedicPlanetState,
    *,
    jd_tt: float,
    ayanamsa_offset: float,
    method: CheshtaBalaMethod,
) -> float:
    if method == CheshtaBalaMethod.SPEED_RATIO:
        if state.is_retrograde:
            return 60.0
        mean_spd = _MEAN_GEOCENTRIC_SPEED[body]
        ratio = min(max(abs(state.speed_longitude) / mean_spd, 0.0), 1.5)
        return min(60.0, max(7.5, ratio * 30.0))

    # BPHS Cheshta Kendra using J2000 mean elements converted to sidereal.
    mean_sun_sid = normalize_degrees(
        _mean_longitude_tropical(PlanetBody.SUN, jd_tt) - ayanamsa_offset
    )
    mean_body_sid = normalize_degrees(_mean_longitude_tropical(body, jd_tt) - ayanamsa_offset)

    if body in (PlanetBody.MERCURY, PlanetBody.VENUS):
        seegrochha = mean_body_sid
        madhyama = mean_sun_sid
    else:
        seegrochha = mean_sun_sid
        madhyama = mean_body_sid

    mean_planet_pos = normalize_degrees(0.5 * (madhyama + state.longitude))
    # Handle circular wraparound cleanly when averaging madhyama & true longitude.
    if abs(madhyama - state.longitude) > 180.0:
        mean_planet_pos = normalize_degrees(mean_planet_pos + 180.0)
    kendra = circular_distance_deg(seegrochha, mean_planet_pos)
    return min(60.0, kendra / 3.0)


def _drishti_virupas(aspecter: PlanetBody, delta_deg: float) -> float:
    """Continuous BPHS Ch. 26 aspectual strength [0, 60] at angular arc ``delta_deg``."""
    d = normalize_degrees(delta_deg)
    # Full special aspects first per BPHS Ch. 26.
    if aspecter == PlanetBody.MARS and (90.0 <= d < 120.0 or 210.0 <= d < 240.0):
        return 60.0
    if aspecter == PlanetBody.JUPITER and (120.0 <= d < 150.0 or 240.0 <= d < 270.0):
        return 60.0
    if aspecter == PlanetBody.SATURN and (60.0 <= d < 90.0 or 270.0 <= d < 300.0):
        return 60.0

    if d < 30.0 or d >= 300.0:
        return 0.0
    if d < 60.0:
        return (d - 30.0) * 0.5
    if d < 90.0:
        return 15.0 + (d - 60.0)
    if d < 120.0:
        return 45.0 - (d - 90.0) * 0.5
    if d < 150.0:
        return 30.0 - (d - 120.0)
    if d < 180.0:
        return (d - 150.0) * 2.0
    return 60.0 - (d - 180.0) * 0.5


def calculate_shadbala(
    jd_ut: float,
    jd_tt: float,
    *,
    iana_timezone: str,
    ayanamsa: Ayanamsa,
    ayanamsa_offset_deg: float,
    node_type: NodeType,
    planet_states: dict[PlanetBody, VedicPlanetState],
    dignities: dict[PlanetBody, PlanetDignity],
    varga_charts: dict[VargaDivision, VargaChart],
    bhava_boundaries: BhavaBoundaries,
    panchang: PanchangResult,
    cheshta_method: CheshtaBalaMethod,
    abda_masa_rule: AbdaMasaRule,
    engine: EphemerisEngine,
) -> ShadbalaResult:
    """Compute complete 6-fold Shadbala (Virupas/Rupas) and Ishta/Kashta Phala."""
    d1_rashis = {b: planet_states[b].rashi for b in CLASSICAL_SEVEN_PLANETS}
    nathonnata_map = _nathonnata_bala(jd_ut, panchang)
    tribhaga_winner = _tribhaga_lord(jd_ut, panchang)
    abda_lord, masa_lord = _compute_abda_masa_lords(
        jd_ut,
        planet_states[PlanetBody.SUN].longitude,
        iana_timezone=iana_timezone,
        ayanamsa=ayanamsa,
        node_type=node_type,
        rule=abda_masa_rule,
        engine=engine,
    )

    moon_sun_diff = circular_distance_deg(
        planet_states[PlanetBody.MOON].longitude,
        planet_states[PlanetBody.SUN].longitude,
    )
    merc_benefic = _is_mercury_benefic(planet_states, moon_sun_diff)

    sthana_map: dict[PlanetBody, SthanaBalaBreakdown] = {}
    dig_map: dict[PlanetBody, float] = {}
    kala_parts: dict[PlanetBody, dict[str, float]] = {}
    cheshta_map: dict[PlanetBody, float] = {}

    for body in CLASSICAL_SEVEN_PLANETS:
        state = planet_states[body]
        dig = dignities[body]

        uchcha = circular_distance_deg(state.longitude, DEBILITATION_DEGREES[body]) / 3.0
        saptavargaja = _saptavargaja_bala(body, dig, d1_rashis, varga_charts)
        ojhayugma = _ojhayugma_bala(
            body, state.rashi, varga_charts[VargaDivision.D9].planets[body].rashi
        )
        kendradi = _kendradi_bala(state.whole_sign_house)
        drekkana = _drekkana_bala(body, state.degree_in_sign)
        sthana_map[body] = SthanaBalaBreakdown(
            uchcha=uchcha,
            saptavargaja=saptavargaja,
            ojhayugma=ojhayugma,
            kendradi=kendradi,
            drekkana=drekkana,
            total=uchcha + saptavargaja + ojhayugma + kendradi + drekkana,
        )

        dig_map[body] = _dig_bala(body, state.longitude, bhava_boundaries)

        is_benefic = body in (PlanetBody.MOON, PlanetBody.JUPITER, PlanetBody.VENUS) or (
            body == PlanetBody.MERCURY and merc_benefic
        )
        paksha_base = moon_sun_diff / 3.0 if is_benefic else 60.0 - (moon_sun_diff / 3.0)
        paksha = 2.0 * paksha_base if body == PlanetBody.MOON else paksha_base

        tribhaga = 60.0 if (body == PlanetBody.JUPITER or body == tribhaga_winner) else 0.0
        abda = 15.0 if body == abda_lord else 0.0
        masa = 30.0 if body == masa_lord else 0.0
        vara = 45.0 if body == panchang.vara_lord else 0.0
        hora = 60.0 if body == panchang.hora_lord else 0.0

        eq_pos = engine.calculate_equatorial_position(jd_ut, body, node_type=node_type)
        decl = eq_pos.declination_deg
        if body == PlanetBody.MERCURY:
            ayana = min(60.0, max(0.0, (24.0 + abs(decl)) * 60.0 / 48.0))
        elif body in (PlanetBody.MOON, PlanetBody.SATURN):
            ayana = min(60.0, max(0.0, (24.0 - decl) * 60.0 / 48.0))
        elif body == PlanetBody.SUN:
            raw_ayana = min(60.0, max(0.0, (24.0 + decl) * 60.0 / 48.0))
            ayana = raw_ayana * 2.0
        else:
            ayana = min(60.0, max(0.0, (24.0 + decl) * 60.0 / 48.0))

        kala_parts[body] = {
            "nathonnata": nathonnata_map[body],
            "paksha": paksha,
            "tribhaga": tribhaga,
            "abda": abda,
            "masa": masa,
            "vara": vara,
            "hora": hora,
            "ayana": ayana,
            "yuddha": 0.0,
        }

        if body == PlanetBody.SUN:
            cheshta_map[body] = min(60.0, max(0.0, (24.0 + decl) * 60.0 / 48.0))
        elif body == PlanetBody.MOON:
            cheshta_map[body] = paksha_base
        else:
            cheshta_map[body] = _cheshta_bala_for_tara_graha(
                body,
                state,
                jd_tt=jd_tt,
                ayanamsa_offset=ayanamsa_offset_deg,
                method=cheshta_method,
            )

    # Apply Yuddha Bala adjustment symmetrically across active planetary war pairs.
    handled_wars: set[frozenset[PlanetBody]] = set()
    for body in CLASSICAL_SEVEN_PLANETS:
        war = planet_states[body].war_state
        if not war.in_war or war.opponent is None:
            continue
        pair = frozenset({body, war.opponent})
        if pair in handled_wars:
            continue
        handled_wars.add(pair)

        winner = body if war.is_winner else war.opponent
        loser = war.opponent if war.is_winner else body
        win_pre = sthana_map[winner].total + dig_map[winner] + sum(kala_parts[winner].values())
        lose_pre = sthana_map[loser].total + dig_map[loser] + sum(kala_parts[loser].values())
        diff = abs(win_pre - lose_pre)
        kala_parts[winner]["yuddha"] += diff
        kala_parts[loser]["yuddha"] -= diff

    # Drik Bala (signed sum / 4 across classical aspects).
    drik_map: dict[PlanetBody, float] = {}
    for target in CLASSICAL_SEVEN_PLANETS:
        signed_sum = 0.0
        target_lon = planet_states[target].longitude
        for aspecter in CLASSICAL_SEVEN_PLANETS:
            if aspecter == target:
                continue
            delta = normalize_degrees(target_lon - planet_states[aspecter].longitude)
            val = _drishti_virupas(aspecter, delta)
            is_asp_benefic = (
                aspecter in (PlanetBody.JUPITER, PlanetBody.VENUS)
                or (aspecter == PlanetBody.MOON and moon_sun_diff > 90.0)
                or (aspecter == PlanetBody.MERCURY and merc_benefic)
            )
            signed_sum += val if is_asp_benefic else -val
        drik_map[target] = signed_sum * 0.25

    planets_out: dict[PlanetBody, PlanetShadbala] = {}
    for body in CLASSICAL_SEVEN_PLANETS:
        kp = kala_parts[body]
        kala_total = (
            kp["nathonnata"]
            + kp["paksha"]
            + kp["tribhaga"]
            + kp["abda"]
            + kp["masa"]
            + kp["vara"]
            + kp["hora"]
            + kp["ayana"]
            + kp["yuddha"]
        )
        kala_bd = KalaBalaBreakdown(
            nathonnata=kp["nathonnata"],
            paksha=kp["paksha"],
            tribhaga=kp["tribhaga"],
            abda=kp["abda"],
            masa=kp["masa"],
            vara=kp["vara"],
            hora=kp["hora"],
            ayana=kp["ayana"],
            yuddha=kp["yuddha"],
            total=kala_total,
        )
        naisargika = NAISARGIKA_BALA_VIRUPAS[body]
        total_v = (
            sthana_map[body].total
            + dig_map[body]
            + kala_total
            + cheshta_map[body]
            + naisargika
            + drik_map[body]
        )
        total_r = total_v / 60.0
        req_r = MINIMUM_REQUIRED_RUPAS[body]
        uchcha = min(60.0, max(0.0, sthana_map[body].uchcha))
        cheshta = min(60.0, max(0.0, cheshta_map[body]))

        planets_out[body] = PlanetShadbala(
            body=body,
            sthana=sthana_map[body],
            dig=dig_map[body],
            kala=kala_bd,
            cheshta=cheshta_map[body],
            naisargika=naisargika,
            drik=drik_map[body],
            total_virupas=total_v,
            total_rupas=total_r,
            required_rupas=req_r,
            meets_minimum=(total_r >= req_r),
            ishta_phala=math.sqrt(uchcha * cheshta),
            kashta_phala=math.sqrt((60.0 - uchcha) * (60.0 - cheshta)),
        )

    return ShadbalaResult(
        cheshta_method=cheshta_method,
        abda_masa_rule=abda_masa_rule,
        abda_lord=abda_lord,
        masa_lord=masa_lord,
        planets=planets_out,
    )
