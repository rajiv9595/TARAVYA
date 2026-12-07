"""Vedic planetary placement, motion states, combustion, Graha Yuddha, and Bhava Chalit."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.houses import calculate_houses
from src.astro_engine.core.types import (
    Ayanamsa,
    GeoLocation,
    HouseSystem,
    NodeType,
    PlanetBody,
    PlanetPosition,
    normalize_degrees,
)
from src.astro_engine.vedic.config import (
    BhavaChalitSystem,
    CombustionOrbs,
    StationarySpeedThresholds,
)
from src.astro_engine.vedic.constants import (
    TARA_GRAHAS,
    VEDIC_NINE_PLANETS,
    NakshatraMeta,
    Rashi,
    circular_distance_deg,
    degree_in_sign,
    nakshatra_and_pada_from_longitude,
    rashi_from_longitude,
    whole_sign_house,
)


class MotionState(StrEnum):
    """Planetary longitudinal motion state."""

    DIRECT = "direct"
    RETROGRADE = "retrograde"
    STATIONARY = "stationary"


@dataclass(frozen=True, slots=True)
class BhavaBoundaries:
    """12-house Bhava Chalit cusp midpoints and boundary arcs (Sandhis)."""

    system: BhavaChalitSystem
    madhyas: tuple[float, ...]
    sandhi_starts: tuple[float, ...]
    sandhi_ends: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class PlanetaryWarState:
    """Graha Yuddha status for a Tara Graha."""

    in_war: bool
    opponent: PlanetBody | None
    is_winner: bool | None
    separation_deg: float | None


@dataclass(frozen=True, slots=True)
class VedicPlanetState:
    """Complete Vedic D1 placement, Nakshatra, Bhava Chalit, motion, combustion, and war state."""

    body: PlanetBody
    longitude: float
    latitude: float
    speed_longitude: float
    rashi: Rashi
    degree_in_sign: float
    nakshatra: NakshatraMeta
    pada: int
    nakshatra_elapsed_fraction: float
    whole_sign_house: int
    bhava_chalit_house: int
    motion_state: MotionState
    is_retrograde: bool
    is_combust: bool
    sun_distance_deg: float | None
    combustion_orb_deg: float | None
    war_state: PlanetaryWarState


def _circular_midpoint(a: float, b: float) -> float:
    """Compute the forward midpoint along the directed ecliptic arc from ``a`` to ``b``."""
    a_norm = normalize_degrees(a)
    b_norm = normalize_degrees(b)
    arc = (b_norm - a_norm) % 360.0
    return normalize_degrees(a_norm + arc / 2.0)


def _in_directed_arc(lon: float, start: float, end: float) -> bool:
    """Return True if ``lon`` lies in half-open directed ecliptic arc ``[start, end)``."""
    x = normalize_degrees(lon)
    s = normalize_degrees(start)
    e = normalize_degrees(end)
    arc_len = (e - s) % 360.0
    offset = (x - s) % 360.0
    return offset < arc_len


def compute_bhava_boundaries(
    jd_ut: float,
    location: GeoLocation,
    *,
    ayanamsa: Ayanamsa,
    bhava_system: BhavaChalitSystem,
    engine: EphemerisEngine,
) -> BhavaBoundaries:
    """Compute 12-house Bhava Chalit Madhyas and Sandhi boundaries."""
    if bhava_system == BhavaChalitSystem.SRIPATI:
        porphyry = calculate_houses(
            jd_ut,
            location,
            house_system=HouseSystem.PORPHYRY,
            ayanamsa=ayanamsa,
            engine=engine,
        )
        madhyas = porphyry.cusps
        sandhis = tuple(_circular_midpoint(madhyas[(i - 1) % 12], madhyas[i]) for i in range(12))
        sandhi_ends = tuple(sandhis[(i + 1) % 12] for i in range(12))
        return BhavaBoundaries(
            system=bhava_system,
            madhyas=madhyas,
            sandhi_starts=sandhis,
            sandhi_ends=sandhi_ends,
        )

    if bhava_system == BhavaChalitSystem.EQUAL_MIDPOINT:
        equal = calculate_houses(
            jd_ut,
            location,
            house_system=HouseSystem.EQUAL,
            ayanamsa=ayanamsa,
            engine=engine,
        )
        madhyas = tuple(normalize_degrees(equal.ascendant + 30.0 * i) for i in range(12))
        sandhi_starts = tuple(normalize_degrees(m - 15.0) for m in madhyas)
        sandhi_ends = tuple(normalize_degrees(m + 15.0) for m in madhyas)
        return BhavaBoundaries(
            system=bhava_system,
            madhyas=madhyas,
            sandhi_starts=sandhi_starts,
            sandhi_ends=sandhi_ends,
        )

    placidus = calculate_houses(
        jd_ut,
        location,
        house_system=HouseSystem.PLACIDUS,
        ayanamsa=ayanamsa,
        engine=engine,
    )
    cusps = placidus.cusps
    madhyas = tuple(_circular_midpoint(cusps[i], cusps[(i + 1) % 12]) for i in range(12))
    sandhi_ends = tuple(cusps[(i + 1) % 12] for i in range(12))
    return BhavaBoundaries(
        system=bhava_system,
        madhyas=madhyas,
        sandhi_starts=cusps,
        sandhi_ends=sandhi_ends,
    )


def assign_bhava_house(longitude: float, boundaries: BhavaBoundaries) -> int:
    """Return 1-based Bhava Chalit house (1..12) containing ``longitude``."""
    for idx in range(12):
        if _in_directed_arc(longitude, boundaries.sandhi_starts[idx], boundaries.sandhi_ends[idx]):
            return idx + 1
    raise InvalidAstroConfigError(
        f"Longitude {longitude} failed to map into any Bhava Chalit arc: {boundaries}"
    )


def _classify_motion(
    pos: PlanetPosition,
    thresholds: StationarySpeedThresholds,
) -> MotionState:
    threshold = thresholds.threshold_for(pos.body)
    if threshold is not None and abs(pos.speed_longitude) <= threshold:
        return MotionState.STATIONARY
    if pos.is_retrograde:
        return MotionState.RETROGRADE
    return MotionState.DIRECT


def _compute_graha_yuddha(
    positions: dict[PlanetBody, PlanetPosition],
    *,
    orb_deg: float,
) -> dict[PlanetBody, PlanetaryWarState]:
    """Identify planetary wars among Mars, Mercury, Jupiter, Venus, and Saturn."""
    wars: dict[PlanetBody, PlanetaryWarState] = {
        body: PlanetaryWarState(in_war=False, opponent=None, is_winner=None, separation_deg=None)
        for body in VEDIC_NINE_PLANETS
    }
    best_war: dict[PlanetBody, tuple[float, PlanetBody, bool]] = {}

    for idx, body_a in enumerate(TARA_GRAHAS):
        pos_a = positions[body_a]
        for body_b in TARA_GRAHAS[idx + 1 :]:
            pos_b = positions[body_b]
            sep = circular_distance_deg(pos_a.longitude, pos_b.longitude)
            if sep <= orb_deg:
                # Classical BPHS / Surya Siddhanta northernmost ecliptic latitude rule;
                # tie-breaks deterministically on smaller longitude.
                if pos_a.latitude != pos_b.latitude:
                    a_wins = pos_a.latitude > pos_b.latitude
                else:
                    a_wins = pos_a.longitude < pos_b.longitude

                prev_a = best_war.get(body_a)
                if prev_a is None or sep < prev_a[0]:
                    best_war[body_a] = (sep, body_b, a_wins)
                prev_b = best_war.get(body_b)
                if prev_b is None or sep < prev_b[0]:
                    best_war[body_b] = (sep, body_a, not a_wins)

    for body, (sep, opp, won) in best_war.items():
        wars[body] = PlanetaryWarState(
            in_war=True,
            opponent=opp,
            is_winner=won,
            separation_deg=sep,
        )
    return wars


def calculate_vedic_planets(
    jd_ut: float,
    location: GeoLocation,
    *,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    bhava_system: BhavaChalitSystem,
    combustion_orbs: CombustionOrbs,
    stationary_thresholds: StationarySpeedThresholds,
    graha_yuddha_orb_deg: float,
    engine: EphemerisEngine,
) -> tuple[float, BhavaBoundaries, dict[PlanetBody, VedicPlanetState]]:
    """Compute sidereal Lagna, Bhava boundaries, and complete Vedic states for all 9 Grahas."""
    if not ayanamsa.is_sidereal:
        raise InvalidAstroConfigError(
            "Vedic Parashari planetary analysis requires sidereal ayanamsa"
        )

    bhava_boundaries = compute_bhava_boundaries(
        jd_ut,
        location,
        ayanamsa=ayanamsa,
        bhava_system=bhava_system,
        engine=engine,
    )
    lagna_lon = bhava_boundaries.madhyas[0]
    lagna_sign = rashi_from_longitude(lagna_lon)

    raw_positions: dict[PlanetBody, PlanetPosition] = {
        body: engine.calculate_planet_position(
            jd_ut,
            body,
            ayanamsa=ayanamsa,
            node_type=node_type,
        )
        for body in VEDIC_NINE_PLANETS
    }
    sun_lon = raw_positions[PlanetBody.SUN].longitude
    war_states = _compute_graha_yuddha(raw_positions, orb_deg=graha_yuddha_orb_deg)

    states: dict[PlanetBody, VedicPlanetState] = {}
    for body in VEDIC_NINE_PLANETS:
        pos = raw_positions[body]
        sign = rashi_from_longitude(pos.longitude)
        deg = degree_in_sign(pos.longitude)
        nak, pada, elapsed_frac = nakshatra_and_pada_from_longitude(pos.longitude)
        motion = _classify_motion(pos, stationary_thresholds)

        orb = combustion_orbs.orb_for(body, is_retrograde=pos.is_retrograde)
        if orb is not None:
            sun_dist = circular_distance_deg(pos.longitude, sun_lon)
            is_combust = sun_dist <= orb
        else:
            sun_dist = None
            is_combust = False

        states[body] = VedicPlanetState(
            body=body,
            longitude=pos.longitude,
            latitude=pos.latitude,
            speed_longitude=pos.speed_longitude,
            rashi=sign,
            degree_in_sign=deg,
            nakshatra=nak,
            pada=pada,
            nakshatra_elapsed_fraction=elapsed_frac,
            whole_sign_house=whole_sign_house(sign, lagna_sign),
            bhava_chalit_house=assign_bhava_house(pos.longitude, bhava_boundaries),
            motion_state=motion,
            is_retrograde=pos.is_retrograde,
            is_combust=is_combust,
            sun_distance_deg=sun_dist,
            combustion_orb_deg=orb,
            war_state=war_states[body],
        )

    return lagna_lon, bhava_boundaries, states
