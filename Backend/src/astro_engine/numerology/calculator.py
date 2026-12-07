"""Numerology profile calculator (Mulank, Bhagyank, Name, Soul Urge, Personality, Personal cycles)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.versioning import canonical_rule_fingerprint
from src.astro_engine.numerology.systems import (
    NumerologySystem,
    VowelRule,
    get_letter_map,
    is_vowel_in_word,
    reduce_number,
)

_ASCII_WORD_RE = re.compile(r"[A-Za-z]+")


@dataclass(frozen=True, slots=True)
class NumerologyConfig:
    """Explicit numerology configuration contract."""

    system: NumerologySystem
    vowel_rule: VowelRule
    preserve_master_numbers: bool

    @classmethod
    def chaldean_reference(cls, *, preserve_master_numbers: bool = True) -> NumerologyConfig:
        """Return explicit Chaldean reference preset."""
        return cls(
            system=NumerologySystem.CHALDEAN,
            vowel_rule=VowelRule.AEIOU_ONLY,
            preserve_master_numbers=preserve_master_numbers,
        )

    @classmethod
    def pythagorean_reference(cls, *, preserve_master_numbers: bool = True) -> NumerologyConfig:
        """Return explicit Pythagorean reference preset."""
        return cls(
            system=NumerologySystem.PYTHAGOREAN,
            vowel_rule=VowelRule.AEIOU_ONLY,
            preserve_master_numbers=preserve_master_numbers,
        )

    def fingerprint(self) -> str:
        """Return deterministic SHA-256 fingerprint of all numerology settings."""
        return canonical_rule_fingerprint(
            "numerology",
            {
                "system": self.system.value,
                "vowel_rule": self.vowel_rule.value,
                "preserve_master": self.preserve_master_numbers,
            },
        )


@dataclass(frozen=True, slots=True)
class NumberValue:
    """Compound (unreduced) and reduced numerological values."""

    compound: int
    reduced: int


@dataclass(frozen=True, slots=True)
class NumerologyProfile:
    """Complete deterministic numerology profile."""

    config: NumerologyConfig
    config_fingerprint: str
    normalized_name: str
    birth_date: date
    target_date: date
    birth_number: NumberValue  # Mulank / Psychic
    life_path: NumberValue  # Bhagyank / Destiny
    expression_number: NumberValue  # Name Number (all letters)
    soul_urge: NumberValue  # Vowels
    personality_number: NumberValue  # Consonants
    personal_year: NumberValue
    personal_month: NumberValue
    personal_day: NumberValue


def _sum_digits(value: int) -> int:
    return sum(int(ch) for ch in str(value))


def calculate_numerology(
    full_name: str,
    birth_date: date,
    *,
    target_date: date,
    config: NumerologyConfig,
) -> NumerologyProfile:
    """Compute complete Chaldean or Pythagorean numerology profile."""
    words = [w.upper() for w in _ASCII_WORD_RE.findall(full_name)]
    if not words:
        raise InvalidAstroConfigError(
            "full_name must contain at least one ASCII alphabetic character (A-Z)"
        )

    letter_map = get_letter_map(config.system)
    preserve = config.preserve_master_numbers

    total_compound = 0
    vowel_compound = 0
    consonant_compound = 0

    for word in words:
        for idx, ch in enumerate(word):
            val = letter_map[ch]
            total_compound += val
            if is_vowel_in_word(word, idx, vowel_rule=config.vowel_rule):
                vowel_compound += val
            else:
                consonant_compound += val

    mulank = NumberValue(
        compound=birth_date.day,
        reduced=reduce_number(birth_date.day, preserve_master_numbers=preserve),
    )

    dob_digits = f"{birth_date.day:02d}{birth_date.month:02d}{birth_date.year:04d}"
    life_path_compound = sum(int(d) for d in dob_digits)
    bhagyank = NumberValue(
        compound=life_path_compound,
        reduced=reduce_number(life_path_compound, preserve_master_numbers=preserve),
    )

    expression = NumberValue(
        compound=total_compound,
        reduced=reduce_number(total_compound, preserve_master_numbers=preserve),
    )
    soul_urge = NumberValue(
        compound=vowel_compound,
        reduced=reduce_number(vowel_compound, preserve_master_numbers=preserve),
    )
    personality = NumberValue(
        compound=consonant_compound,
        reduced=reduce_number(consonant_compound, preserve_master_numbers=preserve),
    )

    py_compound = (
        _sum_digits(birth_date.day) + _sum_digits(birth_date.month) + _sum_digits(target_date.year)
    )
    personal_year = NumberValue(
        compound=py_compound,
        reduced=reduce_number(py_compound, preserve_master_numbers=preserve),
    )

    pm_compound = personal_year.reduced + _sum_digits(target_date.month)
    personal_month = NumberValue(
        compound=pm_compound,
        reduced=reduce_number(pm_compound, preserve_master_numbers=preserve),
    )

    pd_compound = personal_month.reduced + _sum_digits(target_date.day)
    personal_day = NumberValue(
        compound=pd_compound,
        reduced=reduce_number(pd_compound, preserve_master_numbers=preserve),
    )

    return NumerologyProfile(
        config=config,
        config_fingerprint=config.fingerprint(),
        normalized_name=" ".join(words),
        birth_date=birth_date,
        target_date=target_date,
        birth_number=mulank,
        life_path=bhagyank,
        expression_number=expression,
        soul_urge=soul_urge,
        personality_number=personality,
        personal_year=personal_year,
        personal_month=personal_month,
        personal_day=personal_day,
    )
