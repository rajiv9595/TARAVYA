"""Unit tests for Chaldean & Pythagorean Numerology calculators."""

from __future__ import annotations

import string
from datetime import date

import pytest
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.numerology.calculator import NumerologyConfig, calculate_numerology
from src.astro_engine.numerology.systems import (
    CHALDEAN_LETTER_VALUES,
    PYTHAGOREAN_LETTER_VALUES,
    NumerologySystem,
    VowelRule,
)


@pytest.mark.unit
def test_chaldean_never_assigns_9_and_pythagorean_covers_1_to_9() -> None:
    """Chaldean alphabet excludes 9; both systems cover all 26 ASCII uppercase letters."""
    assert set(CHALDEAN_LETTER_VALUES.keys()) == set(string.ascii_uppercase)
    assert set(PYTHAGOREAN_LETTER_VALUES.keys()) == set(string.ascii_uppercase)
    assert 9 not in CHALDEAN_LETTER_VALUES.values()
    assert set(PYTHAGOREAN_LETTER_VALUES.values()) == set(range(1, 10))


@pytest.mark.unit
def test_master_numbers_preserve_and_reduce_toggles() -> None:
    """Master Numbers (11, 22, 33) preserve when enabled and reduce when disabled."""
    # Day = 29 -> 2 + 9 = 11; DOB 1983-10-29 -> 2+9+1+0+1+9+8+3 = 33!
    # Name "K" (2) + "I" (1) + "R" (2) + "A" (1) + "N" (5) = 11 in Chaldean!
    dob_master = date(1983, 10, 29)
    target = date(2026, 12, 7)

    p_keep = calculate_numerology(
        "Kiran",
        dob_master,
        target_date=target,
        config=NumerologyConfig.chaldean_reference(preserve_master_numbers=True),
    )
    p_reduce = calculate_numerology(
        "Kiran",
        dob_master,
        target_date=target,
        config=NumerologyConfig.chaldean_reference(preserve_master_numbers=False),
    )

    assert p_keep.birth_number.compound == 29
    assert p_keep.birth_number.reduced == 11
    assert p_reduce.birth_number.reduced == 2

    assert p_keep.life_path.compound == 33
    assert p_keep.life_path.reduced == 33
    assert p_reduce.life_path.reduced == 6

    assert p_keep.expression_number.compound == 11
    assert p_keep.expression_number.reduced == 11
    assert p_reduce.expression_number.reduced == 2


@pytest.mark.unit
def test_vowel_rule_contextual_y_and_invalid_empty_name() -> None:
    """Contextual 'Y' rule changes Soul Urge / Personality split on names like 'LYNN'."""
    dob = date(1995, 4, 14)
    target = date(2026, 12, 7)

    cfg_aeiou = NumerologyConfig(
        system=NumerologySystem.PYTHAGOREAN,
        vowel_rule=VowelRule.AEIOU_ONLY,
        preserve_master_numbers=True,
    )
    cfg_y = NumerologyConfig(
        system=NumerologySystem.PYTHAGOREAN,
        vowel_rule=VowelRule.AEIOU_WITH_Y_CONTEXTUAL,
        preserve_master_numbers=True,
    )

    res_aeiou = calculate_numerology("Lynn", dob, target_date=target, config=cfg_aeiou)
    res_y = calculate_numerology("Lynn", dob, target_date=target, config=cfg_y)
    assert res_aeiou.soul_urge.compound == 0
    assert res_y.soul_urge.compound == 7  # Pythagorean Y = 7
    assert res_aeiou.expression_number.compound == res_y.expression_number.compound

    with pytest.raises(InvalidAstroConfigError):
        calculate_numerology("12345!!!", dob, target_date=target, config=cfg_aeiou)
