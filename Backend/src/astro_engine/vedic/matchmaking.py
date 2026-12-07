"""Ashtakoota (36-point Guna Milan) and Manglik (Kuja) Dosha matchmaking engine."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum, StrEnum
from typing import Final

from src.astro_engine.core.types import PlanetBody
from src.astro_engine.vedic.config import ManglikConfig
from src.astro_engine.vedic.constants import (
    EXALTATION_SIGNS,
    NATURAL_FRIENDSHIP,
    OWN_SIGNS,
    SIGN_LORDS,
    Gana,
    NaturalRelation,
    Rashi,
    nakshatra_and_pada_from_longitude,
    rashi_from_longitude,
    whole_sign_house,
)
from src.astro_engine.vedic.planets import VedicPlanetState


class VarnaRank(IntEnum):
    """Rashi-based Varna rank (1=Shudra .. 4=Brahmin)."""

    SHUDRA = 1
    VAISHYA = 2
    KSHATRIYA = 3
    BRAHMIN = 4


class VashyaGroup(StrEnum):
    """Vashya categories for Ashtakoota."""

    CHATUSHPADA = "chatushpada"
    MANAVA = "manava"
    JALACHARA = "jalachara"
    VANACHARA = "vanachara"
    KEETA = "keeta"


_SIGN_VARNA: Final[dict[Rashi, VarnaRank]] = {
    Rashi.CANCER: VarnaRank.BRAHMIN,
    Rashi.SCORPIO: VarnaRank.BRAHMIN,
    Rashi.PISCES: VarnaRank.BRAHMIN,
    Rashi.ARIES: VarnaRank.KSHATRIYA,
    Rashi.LEO: VarnaRank.KSHATRIYA,
    Rashi.SAGITTARIUS: VarnaRank.KSHATRIYA,
    Rashi.TAURUS: VarnaRank.VAISHYA,
    Rashi.VIRGO: VarnaRank.VAISHYA,
    Rashi.CAPRICORN: VarnaRank.VAISHYA,
    Rashi.GEMINI: VarnaRank.SHUDRA,
    Rashi.LIBRA: VarnaRank.SHUDRA,
    Rashi.AQUARIUS: VarnaRank.SHUDRA,
}


# Standard Vashya lookup by degree within sign for Sagittarius/Capricorn split at 15 deg.
def _vashya_for_moon(rashi: Rashi, deg_in_sign: float) -> VashyaGroup:
    if rashi in (Rashi.ARIES, Rashi.TAURUS):
        return VashyaGroup.CHATUSHPADA
    if rashi in (Rashi.GEMINI, Rashi.VIRGO, Rashi.LIBRA, Rashi.AQUARIUS):
        return VashyaGroup.MANAVA
    if rashi in (Rashi.CANCER, Rashi.PISCES):
        return VashyaGroup.JALACHARA
    if rashi == Rashi.LEO:
        return VashyaGroup.VANACHARA
    if rashi == Rashi.SCORPIO:
        return VashyaGroup.KEETA
    if rashi == Rashi.SAGITTARIUS:
        return VashyaGroup.MANAVA if deg_in_sign < 15.0 else VashyaGroup.CHATUSHPADA
    # Capricorn: 0-15 quadruped, 15-30 aquatic.
    return VashyaGroup.CHATUSHPADA if deg_in_sign < 15.0 else VashyaGroup.JALACHARA


_VASHYA_SCORES: Final[dict[tuple[VashyaGroup, VashyaGroup], float]] = {
    (VashyaGroup.CHATUSHPADA, VashyaGroup.CHATUSHPADA): 2.0,
    (VashyaGroup.CHATUSHPADA, VashyaGroup.MANAVA): 1.0,
    (VashyaGroup.CHATUSHPADA, VashyaGroup.JALACHARA): 1.0,
    (VashyaGroup.CHATUSHPADA, VashyaGroup.VANACHARA): 0.0,
    (VashyaGroup.CHATUSHPADA, VashyaGroup.KEETA): 1.0,
    (VashyaGroup.MANAVA, VashyaGroup.CHATUSHPADA): 1.0,
    (VashyaGroup.MANAVA, VashyaGroup.MANAVA): 2.0,
    (VashyaGroup.MANAVA, VashyaGroup.JALACHARA): 0.5,
    (VashyaGroup.MANAVA, VashyaGroup.VANACHARA): 0.0,
    (VashyaGroup.MANAVA, VashyaGroup.KEETA): 1.0,
    (VashyaGroup.JALACHARA, VashyaGroup.CHATUSHPADA): 1.0,
    (VashyaGroup.JALACHARA, VashyaGroup.MANAVA): 0.5,
    (VashyaGroup.JALACHARA, VashyaGroup.JALACHARA): 2.0,
    (VashyaGroup.JALACHARA, VashyaGroup.VANACHARA): 1.0,
    (VashyaGroup.JALACHARA, VashyaGroup.KEETA): 1.0,
    (VashyaGroup.VANACHARA, VashyaGroup.CHATUSHPADA): 0.0,
    (VashyaGroup.VANACHARA, VashyaGroup.MANAVA): 0.0,
    (VashyaGroup.VANACHARA, VashyaGroup.JALACHARA): 1.0,
    (VashyaGroup.VANACHARA, VashyaGroup.VANACHARA): 2.0,
    (VashyaGroup.VANACHARA, VashyaGroup.KEETA): 0.0,
    (VashyaGroup.KEETA, VashyaGroup.CHATUSHPADA): 1.0,
    (VashyaGroup.KEETA, VashyaGroup.MANAVA): 1.0,
    (VashyaGroup.KEETA, VashyaGroup.JALACHARA): 1.0,
    (VashyaGroup.KEETA, VashyaGroup.VANACHARA): 0.0,
    (VashyaGroup.KEETA, VashyaGroup.KEETA): 2.0,
}

_YONI_ANIMALS: Final[tuple[str, ...]] = (
    "Horse",
    "Elephant",
    "Goat",
    "Serpent",
    "Dog",
    "Cat",
    "Rat",
    "Cow",
    "Buffalo",
    "Tiger",
    "Deer",
    "Monkey",
    "Mongoose",
    "Lion",
)

_YONI_SWORN_ENEMIES: Final[frozenset[frozenset[str]]] = frozenset(
    {
        frozenset({"Horse", "Buffalo"}),
        frozenset({"Elephant", "Lion"}),
        frozenset({"Goat", "Monkey"}),
        frozenset({"Serpent", "Mongoose"}),
        frozenset({"Dog", "Deer"}),
        frozenset({"Cat", "Rat"}),
        frozenset({"Cow", "Tiger"}),
    }
)

_YONI_FRIENDLY_PAIRS: Final[frozenset[frozenset[str]]] = frozenset(
    {
        frozenset({"Horse", "Deer"}),
        frozenset({"Horse", "Goat"}),
        frozenset({"Elephant", "Goat"}),
        frozenset({"Cow", "Deer"}),
        frozenset({"Cow", "Buffalo"}),
        frozenset({"Dog", "Cat"}),
        frozenset({"Monkey", "Rat"}),
    }
)

_GANA_SCORES: Final[dict[tuple[Gana, Gana], float]] = {
    (Gana.DEVA, Gana.DEVA): 6.0,
    (Gana.DEVA, Gana.MANUSHYA): 6.0,
    (Gana.DEVA, Gana.RAKSHASA): 0.0,
    (Gana.MANUSHYA, Gana.DEVA): 5.0,
    (Gana.MANUSHYA, Gana.MANUSHYA): 6.0,
    (Gana.MANUSHYA, Gana.RAKSHASA): 0.0,
    (Gana.RAKSHASA, Gana.DEVA): 1.0,
    (Gana.RAKSHASA, Gana.MANUSHYA): 0.0,
    (Gana.RAKSHASA, Gana.RAKSHASA): 6.0,
}


@dataclass(frozen=True, slots=True)
class AshtakootaResult:
    """Detailed 36-point Guna Milan breakdown and exception flags."""

    varna: float
    vashya: float
    tara: float
    yoni: float
    graha_maitri: float
    gana: float
    bhakoot: float
    nadi: float
    total_points: float
    max_points: float
    bhakoot_dosha: bool
    bhakoot_exception_reasons: tuple[str, ...]
    nadi_dosha: bool
    nadi_exception_reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ManglikAssessment:
    """Manglik (Kuja) Dosha status across Lagna, Moon, and Venus."""

    mars_house_from_lagna: int
    mars_house_from_moon: int | None
    mars_house_from_venus: int | None
    is_manglik_from_lagna: bool
    is_manglik_from_moon: bool
    is_manglik_from_venus: bool
    is_manglik_raw: bool
    cancellation_reasons: tuple[str, ...]
    is_manglik_effective: bool


def _yoni_score(animal_a: str, animal_b: str) -> float:
    if animal_a == animal_b:
        return 4.0
    pair = frozenset({animal_a, animal_b})
    if pair in _YONI_SWORN_ENEMIES:
        return 0.0
    if pair in _YONI_FRIENDLY_PAIRS:
        return 3.0
    # Neutral distance check in the 14-animal cycle.
    idx_a = _YONI_ANIMALS.index(animal_a)
    idx_b = _YONI_ANIMALS.index(animal_b)
    return 2.0 if abs(idx_a - idx_b) % 2 == 0 else 1.0


def _graha_maitri_score(lord_a: PlanetBody, lord_b: PlanetBody) -> float:
    if lord_a == lord_b:
        return 5.0
    rel_ab = NATURAL_FRIENDSHIP[lord_a][lord_b]
    rel_ba = NATURAL_FRIENDSHIP[lord_b][lord_a]
    score_sum = int(rel_ab) + int(rel_ba)
    if score_sum == 2:
        return 5.0
    if score_sum == 1:
        return 4.0
    if score_sum == 0:
        return 3.0 if (rel_ab == NaturalRelation.NEUTRAL) else 1.0
    if score_sum == -1:
        return 0.5
    return 0.0


def calculate_ashtakoota(
    bride_moon_lon: float,
    groom_moon_lon: float,
) -> AshtakootaResult:
    """Compute exact 36-point Ashtakoota Guna Milan between Bride and Groom Moon longitudes."""
    bride_rashi = rashi_from_longitude(bride_moon_lon)
    groom_rashi = rashi_from_longitude(groom_moon_lon)
    bride_nak, bride_pada, _ = nakshatra_and_pada_from_longitude(bride_moon_lon)
    groom_nak, groom_pada, _ = nakshatra_and_pada_from_longitude(groom_moon_lon)

    varna = 1.0 if _SIGN_VARNA[groom_rashi] >= _SIGN_VARNA[bride_rashi] else 0.0

    vashya = _VASHYA_SCORES[
        (
            _vashya_for_moon(bride_rashi, bride_moon_lon % 30.0),
            _vashya_for_moon(groom_rashi, groom_moon_lon % 30.0),
        )
    ]

    tara_bg = (((groom_nak.number - bride_nak.number) % 27) + 1) % 9 or 9
    tara_gb = (((bride_nak.number - groom_nak.number) % 27) + 1) % 9 or 9
    bad_tara = {3, 5, 7}
    if tara_bg not in bad_tara and tara_gb not in bad_tara:
        tara = 3.0
    elif tara_bg not in bad_tara or tara_gb not in bad_tara:
        tara = 1.5
    else:
        tara = 0.0

    yoni = _yoni_score(bride_nak.yoni_animal, groom_nak.yoni_animal)

    bride_lord = SIGN_LORDS[bride_rashi]
    groom_lord = SIGN_LORDS[groom_rashi]
    graha_maitri = _graha_maitri_score(bride_lord, groom_lord)

    gana = _GANA_SCORES[(bride_nak.gana, groom_nak.gana)]

    # Bhakoot: distance from bride Rashi to groom Rashi (1..12).
    dist_bg = ((int(groom_rashi) - int(bride_rashi)) % 12) + 1
    bad_bhakoot = dist_bg in {2, 5, 6, 8, 9, 12}
    bhakoot = 0.0 if bad_bhakoot else 7.0
    bhakoot_exceptions: list[str] = []
    if bad_bhakoot:
        if bride_lord == groom_lord:
            bhakoot_exceptions.append("Same Moon sign lord")
        elif (
            NATURAL_FRIENDSHIP[bride_lord][groom_lord] == NaturalRelation.FRIEND
            and NATURAL_FRIENDSHIP[groom_lord][bride_lord] == NaturalRelation.FRIEND
        ):
            bhakoot_exceptions.append("Mutual natural friendship between Moon sign lords")

    nadi_dosha = bride_nak.nadi == groom_nak.nadi
    nadi = 0.0 if nadi_dosha else 8.0
    nadi_exceptions: list[str] = []
    if nadi_dosha:
        if bride_nak.number == groom_nak.number and bride_pada != groom_pada:
            nadi_exceptions.append("Same Nakshatra with different Pada")
        if bride_rashi == groom_rashi and bride_nak.number != groom_nak.number:
            nadi_exceptions.append("Same Moon sign with different Nakshatra")
        if bride_rashi != groom_rashi and bride_nak.number == groom_nak.number:
            nadi_exceptions.append("Same Nakshatra across different Moon signs")

    total = varna + vashya + tara + yoni + graha_maitri + gana + bhakoot + nadi
    return AshtakootaResult(
        varna=varna,
        vashya=vashya,
        tara=tara,
        yoni=yoni,
        graha_maitri=graha_maitri,
        gana=gana,
        bhakoot=bhakoot,
        nadi=nadi,
        total_points=total,
        max_points=36.0,
        bhakoot_dosha=bad_bhakoot,
        bhakoot_exception_reasons=tuple(bhakoot_exceptions),
        nadi_dosha=nadi_dosha,
        nadi_exception_reasons=tuple(nadi_exceptions),
    )


def evaluate_manglik_dosha(
    lagna_rashi: Rashi,
    planet_states: dict[PlanetBody, VedicPlanetState],
    *,
    config: ManglikConfig,
) -> ManglikAssessment:
    """Assess Manglik (Kuja) Dosha with explicit house/reference/cancellation controls."""
    dosha_houses = {1, 4, 7, 8, 12}
    if config.include_house_2:
        dosha_houses.add(2)

    mars = planet_states[PlanetBody.MARS]
    h_lagna = whole_sign_house(mars.rashi, lagna_rashi)
    h_moon = (
        whole_sign_house(mars.rashi, planet_states[PlanetBody.MOON].rashi)
        if config.from_moon
        else None
    )
    h_venus = (
        whole_sign_house(mars.rashi, planet_states[PlanetBody.VENUS].rashi)
        if config.from_venus
        else None
    )

    m_lagna = h_lagna in dosha_houses
    m_moon = (h_moon in dosha_houses) if h_moon is not None else False
    m_venus = (h_venus in dosha_houses) if h_venus is not None else False
    is_raw = m_lagna or m_moon or m_venus

    cancellations: list[str] = []
    if is_raw and config.apply_cancellations:
        if mars.rashi in OWN_SIGNS[PlanetBody.MARS]:
            cancellations.append("Mars in own sign (Aries/Scorpio)")
        if mars.rashi == EXALTATION_SIGNS[PlanetBody.MARS]:
            cancellations.append("Mars in exaltation sign (Capricorn)")
        if mars.rashi in (Rashi.LEO, Rashi.AQUARIUS):
            cancellations.append("Mars in Leo or Aquarius")
        jup = planet_states[PlanetBody.JUPITER]
        jup_to_mars = whole_sign_house(mars.rashi, jup.rashi)
        if jup_to_mars in (1, 5, 7, 9):
            cancellations.append("Mars conjunct or aspected by Jupiter")

    is_effective = is_raw and (not cancellations if config.apply_cancellations else True)
    return ManglikAssessment(
        mars_house_from_lagna=h_lagna,
        mars_house_from_moon=h_moon,
        mars_house_from_venus=h_venus,
        is_manglik_from_lagna=m_lagna,
        is_manglik_from_moon=m_moon,
        is_manglik_from_venus=m_venus,
        is_manglik_raw=is_raw,
        cancellation_reasons=tuple(cancellations),
        is_manglik_effective=is_effective,
    )
