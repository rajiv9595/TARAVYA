"""Deterministic Chaldean and Pythagorean numerology letter mappings and reduction rules."""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from src.astro_engine.core.exceptions import InvalidAstroConfigError


class NumerologySystem(StrEnum):
    """Supported alphabetic value tables."""

    CHALDEAN = "chaldean"
    PYTHAGOREAN = "pythagorean"


class VowelRule(StrEnum):
    """Whether contextual 'Y' is treated as a vowel in Soul Urge / Personality splits."""

    AEIOU_ONLY = "aeiou_only"
    AEIOU_WITH_Y_CONTEXTUAL = "aeiou_with_y_contextual"


# Chaldean table: 1-8 only; 9 is never assigned to any alphabet letter.
CHALDEAN_LETTER_VALUES: Final[dict[str, int]] = {
    "A": 1,
    "I": 1,
    "J": 1,
    "Q": 1,
    "Y": 1,
    "B": 2,
    "K": 2,
    "R": 2,
    "C": 3,
    "G": 3,
    "L": 3,
    "S": 3,
    "D": 4,
    "M": 4,
    "T": 4,
    "E": 5,
    "H": 5,
    "N": 5,
    "X": 5,
    "U": 6,
    "V": 6,
    "W": 6,
    "O": 7,
    "Z": 7,
    "F": 8,
    "P": 8,
}

PYTHAGOREAN_LETTER_VALUES: Final[dict[str, int]] = {
    "A": 1,
    "J": 1,
    "S": 1,
    "B": 2,
    "K": 2,
    "T": 2,
    "C": 3,
    "L": 3,
    "U": 3,
    "D": 4,
    "M": 4,
    "V": 4,
    "E": 5,
    "N": 5,
    "W": 5,
    "F": 6,
    "O": 6,
    "X": 6,
    "G": 7,
    "P": 7,
    "Y": 7,
    "H": 8,
    "Q": 8,
    "Z": 8,
    "I": 9,
    "R": 9,
}

MASTER_NUMBERS: Final[frozenset[int]] = frozenset({11, 22, 33})
_PRIMARY_VOWELS: Final[frozenset[str]] = frozenset({"A", "E", "I", "O", "U"})


def get_letter_map(system: NumerologySystem) -> dict[str, int]:
    """Return letter-to-integer map for ``system``."""
    return (
        CHALDEAN_LETTER_VALUES if system == NumerologySystem.CHALDEAN else PYTHAGOREAN_LETTER_VALUES
    )


def reduce_number(value: int, *, preserve_master_numbers: bool) -> int:
    """Reduce a non-negative integer to a single digit (or 11/22/33 when preserved)."""
    if value < 0:
        raise InvalidAstroConfigError(f"Numerology value must be non-negative, got {value}")
    n = value
    while n > 9:
        if preserve_master_numbers and n in MASTER_NUMBERS:
            return n
        n = sum(int(ch) for ch in str(n))
    return n


def is_vowel_in_word(word: str, index: int, *, vowel_rule: VowelRule) -> bool:
    """Determine whether ``word[index]`` (uppercase A-Z) acts as a vowel."""
    ch = word[index]
    if ch in _PRIMARY_VOWELS:
        return True
    if vowel_rule == VowelRule.AEIOU_WITH_Y_CONTEXTUAL and ch == "Y":
        if not any(c in _PRIMARY_VOWELS for c in word):
            return True
        prev_vowel = index > 0 and word[index - 1] in _PRIMARY_VOWELS
        next_vowel = (index + 1 < len(word)) and word[index + 1] in _PRIMARY_VOWELS
        return not prev_vowel and not next_vowel
    return False
