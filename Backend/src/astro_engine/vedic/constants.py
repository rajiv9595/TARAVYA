"""Shared Vedic Parashari astronomical constants, signs, nakshatras, and classical tables."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum, StrEnum
from typing import Final

from src.astro_engine.core.types import PlanetBody, normalize_degrees


class Rashi(IntEnum):
    """Sidereal zodiac signs (1-based: Aries=1 .. Pisces=12)."""

    ARIES = 1
    TAURUS = 2
    GEMINI = 3
    CANCER = 4
    LEO = 5
    VIRGO = 6
    LIBRA = 7
    SCORPIO = 8
    SAGITTARIUS = 9
    CAPRICORN = 10
    AQUARIUS = 11
    PISCES = 12


class RashiModality(StrEnum):
    """Chara (Movable), Sthira (Fixed), Dwiswabhava (Dual)."""

    MOVABLE = "movable"
    FIXED = "fixed"
    DUAL = "dual"


class RashiElement(StrEnum):
    """Classical Tatwa (Fire, Earth, Air, Water)."""

    FIRE = "fire"
    EARTH = "earth"
    AIR = "air"
    WATER = "water"


class Gana(StrEnum):
    """Nakshatra temperament for Ashtakoota."""

    DEVA = "deva"
    MANUSHYA = "manushya"
    RAKSHASA = "rakshasa"


class Nadi(StrEnum):
    """Nakshatra Nadi classification."""

    ADI = "adi"
    MADHYA = "madhya"
    ANTYA = "antya"


class NaturalRelation(IntEnum):
    """BPHS Naisargika Maitri score (-1 enemy, 0 neutral, +1 friend)."""

    ENEMY = -1
    NEUTRAL = 0
    FRIEND = 1


@dataclass(frozen=True, slots=True)
class NakshatraMeta:
    """Metadata for each of the 27 equal lunar mansions (13°20' each)."""

    number: int
    name: str
    lord: PlanetBody
    gana: Gana
    nadi: Nadi
    yoni_animal: str
    yoni_gender: str


@dataclass(frozen=True, slots=True)
class MoolatrikonaRange:
    """Sign and degree span [start_deg, end_deg) for Moolatrikona dignity."""

    sign: Rashi
    start_deg: float
    end_deg: float


VEDIC_NINE_PLANETS: Final[tuple[PlanetBody, ...]] = (
    PlanetBody.SUN,
    PlanetBody.MOON,
    PlanetBody.MARS,
    PlanetBody.MERCURY,
    PlanetBody.JUPITER,
    PlanetBody.VENUS,
    PlanetBody.SATURN,
    PlanetBody.RAHU,
    PlanetBody.KETU,
)

CLASSICAL_SEVEN_PLANETS: Final[tuple[PlanetBody, ...]] = (
    PlanetBody.SUN,
    PlanetBody.MOON,
    PlanetBody.MARS,
    PlanetBody.MERCURY,
    PlanetBody.JUPITER,
    PlanetBody.VENUS,
    PlanetBody.SATURN,
)

TARA_GRAHAS: Final[tuple[PlanetBody, ...]] = (
    PlanetBody.MARS,
    PlanetBody.MERCURY,
    PlanetBody.JUPITER,
    PlanetBody.VENUS,
    PlanetBody.SATURN,
)

SIGN_LORDS: Final[dict[Rashi, PlanetBody]] = {
    Rashi.ARIES: PlanetBody.MARS,
    Rashi.TAURUS: PlanetBody.VENUS,
    Rashi.GEMINI: PlanetBody.MERCURY,
    Rashi.CANCER: PlanetBody.MOON,
    Rashi.LEO: PlanetBody.SUN,
    Rashi.VIRGO: PlanetBody.MERCURY,
    Rashi.LIBRA: PlanetBody.VENUS,
    Rashi.SCORPIO: PlanetBody.MARS,
    Rashi.SAGITTARIUS: PlanetBody.JUPITER,
    Rashi.CAPRICORN: PlanetBody.SATURN,
    Rashi.AQUARIUS: PlanetBody.SATURN,
    Rashi.PISCES: PlanetBody.JUPITER,
}

OWN_SIGNS: Final[dict[PlanetBody, tuple[Rashi, ...]]] = {
    PlanetBody.SUN: (Rashi.LEO,),
    PlanetBody.MOON: (Rashi.CANCER,),
    PlanetBody.MARS: (Rashi.ARIES, Rashi.SCORPIO),
    PlanetBody.MERCURY: (Rashi.GEMINI, Rashi.VIRGO),
    PlanetBody.JUPITER: (Rashi.SAGITTARIUS, Rashi.PISCES),
    PlanetBody.VENUS: (Rashi.TAURUS, Rashi.LIBRA),
    PlanetBody.SATURN: (Rashi.CAPRICORN, Rashi.AQUARIUS),
}

# Classical Parashari exaltation signs and deep exaltation degrees (0-360).
EXALTATION_SIGNS: Final[dict[PlanetBody, Rashi]] = {
    PlanetBody.SUN: Rashi.ARIES,
    PlanetBody.MOON: Rashi.TAURUS,
    PlanetBody.MARS: Rashi.CAPRICORN,
    PlanetBody.MERCURY: Rashi.VIRGO,
    PlanetBody.JUPITER: Rashi.CANCER,
    PlanetBody.VENUS: Rashi.PISCES,
    PlanetBody.SATURN: Rashi.LIBRA,
}

DEBILITATION_SIGNS: Final[dict[PlanetBody, Rashi]] = {
    PlanetBody.SUN: Rashi.LIBRA,
    PlanetBody.MOON: Rashi.SCORPIO,
    PlanetBody.MARS: Rashi.CANCER,
    PlanetBody.MERCURY: Rashi.PISCES,
    PlanetBody.JUPITER: Rashi.CAPRICORN,
    PlanetBody.VENUS: Rashi.VIRGO,
    PlanetBody.SATURN: Rashi.ARIES,
}

EXALTATION_DEGREES: Final[dict[PlanetBody, float]] = {
    PlanetBody.SUN: 10.0,
    PlanetBody.MOON: 33.0,
    PlanetBody.MARS: 298.0,
    PlanetBody.MERCURY: 165.0,
    PlanetBody.JUPITER: 95.0,
    PlanetBody.VENUS: 357.0,
    PlanetBody.SATURN: 200.0,
}

DEBILITATION_DEGREES: Final[dict[PlanetBody, float]] = {
    body: normalize_degrees(deg + 180.0) for body, deg in EXALTATION_DEGREES.items()
}

MOOLATRIKONA_RANGES: Final[dict[PlanetBody, MoolatrikonaRange]] = {
    PlanetBody.SUN: MoolatrikonaRange(Rashi.LEO, 0.0, 20.0),
    PlanetBody.MOON: MoolatrikonaRange(Rashi.TAURUS, 3.0, 30.0),
    PlanetBody.MARS: MoolatrikonaRange(Rashi.ARIES, 0.0, 12.0),
    PlanetBody.MERCURY: MoolatrikonaRange(Rashi.VIRGO, 15.0, 20.0),
    PlanetBody.JUPITER: MoolatrikonaRange(Rashi.SAGITTARIUS, 0.0, 10.0),
    PlanetBody.VENUS: MoolatrikonaRange(Rashi.LIBRA, 0.0, 15.0),
    PlanetBody.SATURN: MoolatrikonaRange(Rashi.AQUARIUS, 0.0, 20.0),
}

# BPHS Ch. 3 v. 55 Natural Relationship matrix (Naisargika Maitri).
NATURAL_FRIENDSHIP: Final[dict[PlanetBody, dict[PlanetBody, NaturalRelation]]] = {
    PlanetBody.SUN: {
        PlanetBody.SUN: NaturalRelation.FRIEND,
        PlanetBody.MOON: NaturalRelation.FRIEND,
        PlanetBody.MARS: NaturalRelation.FRIEND,
        PlanetBody.MERCURY: NaturalRelation.NEUTRAL,
        PlanetBody.JUPITER: NaturalRelation.FRIEND,
        PlanetBody.VENUS: NaturalRelation.ENEMY,
        PlanetBody.SATURN: NaturalRelation.ENEMY,
    },
    PlanetBody.MOON: {
        PlanetBody.SUN: NaturalRelation.FRIEND,
        PlanetBody.MOON: NaturalRelation.FRIEND,
        PlanetBody.MARS: NaturalRelation.NEUTRAL,
        PlanetBody.MERCURY: NaturalRelation.FRIEND,
        PlanetBody.JUPITER: NaturalRelation.NEUTRAL,
        PlanetBody.VENUS: NaturalRelation.NEUTRAL,
        PlanetBody.SATURN: NaturalRelation.NEUTRAL,
    },
    PlanetBody.MARS: {
        PlanetBody.SUN: NaturalRelation.FRIEND,
        PlanetBody.MOON: NaturalRelation.FRIEND,
        PlanetBody.MARS: NaturalRelation.FRIEND,
        PlanetBody.MERCURY: NaturalRelation.ENEMY,
        PlanetBody.JUPITER: NaturalRelation.FRIEND,
        PlanetBody.VENUS: NaturalRelation.NEUTRAL,
        PlanetBody.SATURN: NaturalRelation.NEUTRAL,
    },
    PlanetBody.MERCURY: {
        PlanetBody.SUN: NaturalRelation.FRIEND,
        PlanetBody.MOON: NaturalRelation.ENEMY,
        PlanetBody.MARS: NaturalRelation.NEUTRAL,
        PlanetBody.MERCURY: NaturalRelation.FRIEND,
        PlanetBody.JUPITER: NaturalRelation.NEUTRAL,
        PlanetBody.VENUS: NaturalRelation.FRIEND,
        PlanetBody.SATURN: NaturalRelation.NEUTRAL,
    },
    PlanetBody.JUPITER: {
        PlanetBody.SUN: NaturalRelation.FRIEND,
        PlanetBody.MOON: NaturalRelation.FRIEND,
        PlanetBody.MARS: NaturalRelation.FRIEND,
        PlanetBody.MERCURY: NaturalRelation.ENEMY,
        PlanetBody.JUPITER: NaturalRelation.FRIEND,
        PlanetBody.VENUS: NaturalRelation.ENEMY,
        PlanetBody.SATURN: NaturalRelation.NEUTRAL,
    },
    PlanetBody.VENUS: {
        PlanetBody.SUN: NaturalRelation.ENEMY,
        PlanetBody.MOON: NaturalRelation.ENEMY,
        PlanetBody.MARS: NaturalRelation.NEUTRAL,
        PlanetBody.MERCURY: NaturalRelation.FRIEND,
        PlanetBody.JUPITER: NaturalRelation.NEUTRAL,
        PlanetBody.VENUS: NaturalRelation.FRIEND,
        PlanetBody.SATURN: NaturalRelation.FRIEND,
    },
    PlanetBody.SATURN: {
        PlanetBody.SUN: NaturalRelation.ENEMY,
        PlanetBody.MOON: NaturalRelation.ENEMY,
        PlanetBody.MARS: NaturalRelation.ENEMY,
        PlanetBody.MERCURY: NaturalRelation.FRIEND,
        PlanetBody.JUPITER: NaturalRelation.NEUTRAL,
        PlanetBody.VENUS: NaturalRelation.FRIEND,
        PlanetBody.SATURN: NaturalRelation.FRIEND,
    },
}

# 27 Nakshatras (1-27), lords cycle in Vimshottari order starting Ketu.
NAKSHATRAS: Final[tuple[NakshatraMeta, ...]] = (
    NakshatraMeta(1, "Ashwini", PlanetBody.KETU, Gana.DEVA, Nadi.ADI, "Horse", "M"),
    NakshatraMeta(2, "Bharani", PlanetBody.VENUS, Gana.MANUSHYA, Nadi.MADHYA, "Elephant", "M"),
    NakshatraMeta(3, "Krittika", PlanetBody.SUN, Gana.RAKSHASA, Nadi.ANTYA, "Goat", "F"),
    NakshatraMeta(4, "Rohini", PlanetBody.MOON, Gana.MANUSHYA, Nadi.ANTYA, "Serpent", "M"),
    NakshatraMeta(5, "Mrigashira", PlanetBody.MARS, Gana.DEVA, Nadi.MADHYA, "Serpent", "F"),
    NakshatraMeta(6, "Ardra", PlanetBody.RAHU, Gana.MANUSHYA, Nadi.ADI, "Dog", "F"),
    NakshatraMeta(7, "Punarvasu", PlanetBody.JUPITER, Gana.DEVA, Nadi.ADI, "Cat", "F"),
    NakshatraMeta(8, "Pushya", PlanetBody.SATURN, Gana.DEVA, Nadi.MADHYA, "Goat", "M"),
    NakshatraMeta(9, "Ashlesha", PlanetBody.MERCURY, Gana.RAKSHASA, Nadi.ANTYA, "Cat", "M"),
    NakshatraMeta(10, "Magha", PlanetBody.KETU, Gana.RAKSHASA, Nadi.ANTYA, "Rat", "M"),
    NakshatraMeta(11, "Purva Phalguni", PlanetBody.VENUS, Gana.MANUSHYA, Nadi.MADHYA, "Rat", "F"),
    NakshatraMeta(12, "Uttara Phalguni", PlanetBody.SUN, Gana.MANUSHYA, Nadi.ADI, "Cow", "M"),
    NakshatraMeta(13, "Hasta", PlanetBody.MOON, Gana.DEVA, Nadi.ADI, "Buffalo", "F"),
    NakshatraMeta(14, "Chitra", PlanetBody.MARS, Gana.RAKSHASA, Nadi.MADHYA, "Tiger", "F"),
    NakshatraMeta(15, "Swati", PlanetBody.RAHU, Gana.DEVA, Nadi.ANTYA, "Buffalo", "M"),
    NakshatraMeta(16, "Vishakha", PlanetBody.JUPITER, Gana.RAKSHASA, Nadi.ANTYA, "Tiger", "M"),
    NakshatraMeta(17, "Anuradha", PlanetBody.SATURN, Gana.DEVA, Nadi.MADHYA, "Deer", "F"),
    NakshatraMeta(18, "Jyeshtha", PlanetBody.MERCURY, Gana.RAKSHASA, Nadi.ADI, "Deer", "M"),
    NakshatraMeta(19, "Mula", PlanetBody.KETU, Gana.RAKSHASA, Nadi.ADI, "Dog", "M"),
    NakshatraMeta(20, "Purva Ashadha", PlanetBody.VENUS, Gana.MANUSHYA, Nadi.MADHYA, "Monkey", "M"),
    NakshatraMeta(21, "Uttara Ashadha", PlanetBody.SUN, Gana.MANUSHYA, Nadi.ANTYA, "Mongoose", "M"),
    NakshatraMeta(22, "Shravana", PlanetBody.MOON, Gana.DEVA, Nadi.ANTYA, "Monkey", "F"),
    NakshatraMeta(23, "Dhanishta", PlanetBody.MARS, Gana.RAKSHASA, Nadi.MADHYA, "Lion", "F"),
    NakshatraMeta(24, "Shatabhisha", PlanetBody.RAHU, Gana.RAKSHASA, Nadi.ADI, "Horse", "F"),
    NakshatraMeta(25, "Purva Bhadrapada", PlanetBody.JUPITER, Gana.MANUSHYA, Nadi.ADI, "Lion", "M"),
    NakshatraMeta(
        26, "Uttara Bhadrapada", PlanetBody.SATURN, Gana.MANUSHYA, Nadi.MADHYA, "Cow", "F"
    ),
    NakshatraMeta(27, "Revati", PlanetBody.MERCURY, Gana.DEVA, Nadi.ANTYA, "Elephant", "F"),
)


def rashi_modality(sign: Rashi) -> RashiModality:
    """Return Movable (Chara), Fixed (Sthira), or Dual (Dwiswabhava)."""
    rem = int(sign) % 3
    if rem == 1:
        return RashiModality.MOVABLE
    if rem == 2:
        return RashiModality.FIXED
    return RashiModality.DUAL


def rashi_element(sign: Rashi) -> RashiElement:
    """Return Fire, Earth, Air, or Water element for a Rashi."""
    rem = int(sign) % 4
    if rem == 1:
        return RashiElement.FIRE
    if rem == 2:
        return RashiElement.EARTH
    if rem == 3:
        return RashiElement.AIR
    return RashiElement.WATER


def sign_index_from_longitude(longitude: float) -> int:
    """Return 0-based sign index (0..11) for an ecliptic longitude."""
    norm = normalize_degrees(longitude)
    idx = int(norm // 30.0)
    return min(idx, 11)


def rashi_from_longitude(longitude: float) -> Rashi:
    """Return 1-based ``Rashi`` (1..12) for an ecliptic longitude."""
    return Rashi(sign_index_from_longitude(longitude) + 1)


def degree_in_sign(longitude: float) -> float:
    """Return degree offset within the current 30-degree sign in ``[0.0, 30.0)``."""
    norm = normalize_degrees(longitude)
    idx = sign_index_from_longitude(norm)
    deg = norm - (idx * 30.0)
    if deg < 0.0:
        return 0.0
    if deg >= 30.0:
        return 30.0 - 1e-12
    return deg


def nakshatra_and_pada_from_longitude(longitude: float) -> tuple[NakshatraMeta, int, float]:
    """Return ``(NakshatraMeta, pada_1_to_4, elapsed_fraction_0_to_1)`` cleanly."""
    norm = normalize_degrees(longitude)
    exact_nak_pos = (norm * 3.0) / 40.0
    nak_idx = min(int(exact_nak_pos), 26)
    elapsed_fraction = min(max(exact_nak_pos - nak_idx, 0.0), 1.0 - 1e-15)

    exact_pada_pos = (norm * 3.0) / 10.0
    pada = (min(int(exact_pada_pos), 107) % 4) + 1
    return NAKSHATRAS[nak_idx], pada, elapsed_fraction


def whole_sign_house(planet_sign: Rashi, lagna_sign: Rashi) -> int:
    """Return 1-based Whole Sign house (1..12)."""
    return ((int(planet_sign) - int(lagna_sign)) % 12) + 1


def graha_drishti_offsets(body: PlanetBody) -> tuple[int, ...]:
    """Return classical Parashari Graha Drishti house offsets (1-based) for ``body``."""
    if body == PlanetBody.MARS:
        return (4, 7, 8)
    if body == PlanetBody.JUPITER:
        return (5, 7, 9)
    if body == PlanetBody.SATURN:
        return (3, 7, 10)
    return (7,)


def planet_aspects_rashi(
    aspecter: PlanetBody,
    aspecter_rashi: Rashi,
    target_rashi: Rashi,
) -> bool:
    """Return True if ``aspecter`` in ``aspecter_rashi`` casts full Graha Drishti onto ``target_rashi``."""
    dist = whole_sign_house(target_rashi, aspecter_rashi)
    return dist in graha_drishti_offsets(aspecter)


def circular_distance_deg(lon_a: float, lon_b: float) -> float:
    """Return shortest unsigned circular angular separation in degrees ``[0, 180]``."""
    a = normalize_degrees(lon_a)
    b = normalize_degrees(lon_b)
    diff = abs(a - b) % 360.0
    return min(diff, 360.0 - diff)
