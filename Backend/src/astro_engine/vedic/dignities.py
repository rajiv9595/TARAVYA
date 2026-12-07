"""Vedic planetary dignities and Panchadha Maitri (5-fold compound friendship)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum, StrEnum
from typing import Final

from src.astro_engine.core.types import PlanetBody
from src.astro_engine.vedic.config import NodeDignityRule
from src.astro_engine.vedic.constants import (
    CLASSICAL_SEVEN_PLANETS,
    DEBILITATION_SIGNS,
    EXALTATION_SIGNS,
    MOOLATRIKONA_RANGES,
    NATURAL_FRIENDSHIP,
    OWN_SIGNS,
    SIGN_LORDS,
    VEDIC_NINE_PLANETS,
    NaturalRelation,
    Rashi,
)
from src.astro_engine.vedic.planets import VedicPlanetState

TEMPORARY_FRIEND_DISTANCES: Final[frozenset[int]] = frozenset({2, 3, 4, 10, 11, 12})


class TemporaryRelation(IntEnum):
    """Tatkalika Maitri score based on sign distance."""

    ENEMY = -1
    FRIEND = 1


class DignityLevel(StrEnum):
    """Rashi-based dignity classification."""

    EXALTED = "exalted"
    MOOLATRIKONA = "moolatrikona"
    OWN_SIGN = "own_sign"
    GREAT_FRIEND = "great_friend"
    FRIEND = "friend"
    NEUTRAL = "neutral"
    ENEMY = "enemy"
    GREAT_ENEMY = "great_enemy"
    DEBILITATED = "debilitated"
    UNASSIGNED = "unassigned"


class CompoundRelation(StrEnum):
    """Panchadha Maitri (Natural + Temporary) 5-fold compound friendship."""

    ADHI_MITRA = "adhi_mitra"
    MITRA = "mitra"
    SAMA = "sama"
    SHATRU = "shatru"
    ADHI_SHATRU = "adhi_shatru"


_SCORE_TO_COMPOUND: Final[dict[int, CompoundRelation]] = {
    2: CompoundRelation.ADHI_MITRA,
    1: CompoundRelation.MITRA,
    0: CompoundRelation.SAMA,
    -1: CompoundRelation.SHATRU,
    -2: CompoundRelation.ADHI_SHATRU,
}

_COMPOUND_TO_DIGNITY: Final[dict[CompoundRelation, DignityLevel]] = {
    CompoundRelation.ADHI_MITRA: DignityLevel.GREAT_FRIEND,
    CompoundRelation.MITRA: DignityLevel.FRIEND,
    CompoundRelation.SAMA: DignityLevel.NEUTRAL,
    CompoundRelation.SHATRU: DignityLevel.ENEMY,
    CompoundRelation.ADHI_SHATRU: DignityLevel.GREAT_ENEMY,
}


@dataclass(frozen=True, slots=True)
class PlanetDignity:
    """Computed Rashi dignity and relationship with sign dispositor."""

    body: PlanetBody
    rashi: Rashi
    degree_in_sign: float
    sign_lord: PlanetBody
    dignity: DignityLevel
    natural_relation: NaturalRelation | None
    temporary_relation: TemporaryRelation | None
    compound_relation: CompoundRelation | None
    is_exalted: bool
    is_debilitated: bool
    is_moolatrikona: bool
    is_own_sign: bool


def compute_temporary_relation(source_rashi: Rashi, target_rashi: Rashi) -> TemporaryRelation:
    """Tatkalika Maitri: planets in houses 2, 3, 4, 10, 11, 12 from source are friends."""
    distance = ((int(target_rashi) - int(source_rashi)) % 12) + 1
    if distance in TEMPORARY_FRIEND_DISTANCES:
        return TemporaryRelation.FRIEND
    return TemporaryRelation.ENEMY


def compute_compound_relation(
    planet_a: PlanetBody,
    planet_b: PlanetBody,
    planet_rashis: dict[PlanetBody, Rashi],
) -> CompoundRelation:
    """Compute Panchadha Maitri (Natural + Temporary) from ``planet_a`` toward ``planet_b``."""
    natural = NATURAL_FRIENDSHIP[planet_a][planet_b]
    temporary = compute_temporary_relation(planet_rashis[planet_a], planet_rashis[planet_b])
    return _SCORE_TO_COMPOUND[int(natural) + int(temporary)]


def build_panchadha_maitri_matrix(
    planet_rashis: dict[PlanetBody, Rashi],
) -> dict[PlanetBody, dict[PlanetBody, CompoundRelation]]:
    """Build complete 7x7 Panchadha Maitri matrix across all classical planets."""
    return {
        planet_a: {
            planet_b: compute_compound_relation(planet_a, planet_b, planet_rashis)
            for planet_b in CLASSICAL_SEVEN_PLANETS
        }
        for planet_a in CLASSICAL_SEVEN_PLANETS
    }


def _evaluate_node_dignity(
    body: PlanetBody,
    rashi: Rashi,
    degree: float,
    node_rule: NodeDignityRule,
) -> PlanetDignity:
    sign_lord = SIGN_LORDS[rashi]
    if node_rule == NodeDignityRule.NONE:
        return PlanetDignity(
            body=body,
            rashi=rashi,
            degree_in_sign=degree,
            sign_lord=sign_lord,
            dignity=DignityLevel.UNASSIGNED,
            natural_relation=None,
            temporary_relation=None,
            compound_relation=None,
            is_exalted=False,
            is_debilitated=False,
            is_moolatrikona=False,
            is_own_sign=False,
        )

    if node_rule == NodeDignityRule.TAURUS_SCORPIO_EXALTATION:
        ex_sign = Rashi.TAURUS if body == PlanetBody.RAHU else Rashi.SCORPIO
        deb_sign = Rashi.SCORPIO if body == PlanetBody.RAHU else Rashi.TAURUS
        own_sign = Rashi.AQUARIUS if body == PlanetBody.RAHU else Rashi.SCORPIO
    else:
        ex_sign = Rashi.GEMINI if body == PlanetBody.RAHU else Rashi.SAGITTARIUS
        deb_sign = Rashi.SAGITTARIUS if body == PlanetBody.RAHU else Rashi.GEMINI
        own_sign = Rashi.AQUARIUS if body == PlanetBody.RAHU else Rashi.SCORPIO

    is_exalted = rashi == ex_sign
    is_debilitated = rashi == deb_sign
    is_own = rashi == own_sign and not is_exalted and not is_debilitated

    if is_exalted:
        dignity = DignityLevel.EXALTED
    elif is_debilitated:
        dignity = DignityLevel.DEBILITATED
    elif is_own:
        dignity = DignityLevel.OWN_SIGN
    else:
        dignity = DignityLevel.NEUTRAL

    return PlanetDignity(
        body=body,
        rashi=rashi,
        degree_in_sign=degree,
        sign_lord=sign_lord,
        dignity=dignity,
        natural_relation=None,
        temporary_relation=None,
        compound_relation=None,
        is_exalted=is_exalted,
        is_debilitated=is_debilitated,
        is_moolatrikona=False,
        is_own_sign=is_own,
    )


def evaluate_planet_dignity(
    body: PlanetBody,
    rashi: Rashi,
    degree_in_sign: float,
    planet_rashis: dict[PlanetBody, Rashi],
    *,
    node_dignity_rule: NodeDignityRule,
) -> PlanetDignity:
    """Determine exact Parashari dignity in Rashi (D1 or any Varga sign)."""
    if body in (PlanetBody.RAHU, PlanetBody.KETU):
        return _evaluate_node_dignity(body, rashi, degree_in_sign, node_dignity_rule)

    sign_lord = SIGN_LORDS[rashi]
    is_exalted = EXALTATION_SIGNS[body] == rashi
    is_debilitated = DEBILITATION_SIGNS[body] == rashi
    mool_range = MOOLATRIKONA_RANGES[body]
    is_moolatrikona = (
        rashi == mool_range.sign and mool_range.start_deg <= degree_in_sign < mool_range.end_deg
    )
    is_own = rashi in OWN_SIGNS[body]

    natural = NATURAL_FRIENDSHIP[body][sign_lord]
    temporary = compute_temporary_relation(rashi, planet_rashis[sign_lord])
    compound = _SCORE_TO_COMPOUND[int(natural) + int(temporary)]

    # Mercury in Virgo 0-15 deg is Exalted; Moon in Taurus 0-3 deg is Exalted, 3-30 Moolatrikona.
    if body == PlanetBody.MERCURY and rashi == Rashi.VIRGO:
        if degree_in_sign < 15.0:
            dignity = DignityLevel.EXALTED
            is_moolatrikona = False
        elif degree_in_sign < 20.0:
            dignity = DignityLevel.MOOLATRIKONA
            is_exalted = False
        else:
            dignity = DignityLevel.OWN_SIGN
            is_exalted = False
    elif body == PlanetBody.MOON and rashi == Rashi.TAURUS:
        if degree_in_sign < 3.0:
            dignity = DignityLevel.EXALTED
            is_moolatrikona = False
        else:
            dignity = DignityLevel.MOOLATRIKONA
            is_exalted = False
    elif is_exalted:
        dignity = DignityLevel.EXALTED
    elif is_debilitated:
        dignity = DignityLevel.DEBILITATED
    elif is_moolatrikona:
        dignity = DignityLevel.MOOLATRIKONA
    elif is_own:
        dignity = DignityLevel.OWN_SIGN
    else:
        dignity = _COMPOUND_TO_DIGNITY[compound]

    return PlanetDignity(
        body=body,
        rashi=rashi,
        degree_in_sign=degree_in_sign,
        sign_lord=sign_lord,
        dignity=dignity,
        natural_relation=natural,
        temporary_relation=temporary,
        compound_relation=compound,
        is_exalted=is_exalted,
        is_debilitated=is_debilitated,
        is_moolatrikona=is_moolatrikona,
        is_own_sign=is_own,
    )


def evaluate_all_dignities(
    planet_states: dict[PlanetBody, VedicPlanetState],
    *,
    node_dignity_rule: NodeDignityRule,
) -> dict[PlanetBody, PlanetDignity]:
    """Evaluate Rashi dignities for all 9 Grahas."""
    planet_rashis = {body: state.rashi for body, state in planet_states.items()}
    return {
        body: evaluate_planet_dignity(
            body,
            planet_states[body].rashi,
            planet_states[body].degree_in_sign,
            planet_rashis,
            node_dignity_rule=node_dignity_rule,
        )
        for body in VEDIC_NINE_PLANETS
    }
