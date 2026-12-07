"""Unit tests for all 16 Parashari Shodashvarga divisional charts (D1-D60)."""

from __future__ import annotations

import pytest
from src.astro_engine.vedic.config import HoraRule
from src.astro_engine.vedic.constants import Rashi
from src.astro_engine.vedic.vargas import (
    SHASHTIAMSA_DEITIES,
    SHODASHVARGA_DIVISIONS,
    VargaDivision,
    calculate_varga_sign_and_degree,
)


@pytest.mark.unit
def test_all_16_shodashvargas_edge_longitudes() -> None:
    """All 16 divisions map cusp edges cleanly without off-by-one sign errors."""
    assert len(SHODASHVARGA_DIVISIONS) == 16
    assert len(SHASHTIAMSA_DEITIES) == 60

    edge_longitudes = (
        0.0,
        0.499999,
        0.5,
        14.999999,
        15.0,
        29.999999,
        30.0,
        59.999999,
        359.999999,
    )
    for lon in edge_longitudes:
        for div in SHODASHVARGA_DIVISIONS:
            rashi, deg, v_lon, deity = calculate_varga_sign_and_degree(
                lon, div, hora_rule=HoraRule.PARASHARI
            )
            assert Rashi.ARIES <= rashi <= Rashi.PISCES
            assert 0.0 <= deg < 30.0
            assert 0.0 <= v_lon < 360.0
            if div == VargaDivision.D60:
                assert deity is not None and 1 <= deity.number <= 60
            else:
                assert deity is None


@pytest.mark.unit
def test_parashari_d2_hora_vs_parivritti_and_d24_d30_d60_rules() -> None:
    """Verify strict BPHS rules for D2, D24, D30 unequal zones, and D60 sign-relative start."""
    # D2 Parashari: Odd sign 0-15 -> Leo, 15-30 -> Cancer; Even sign 0-15 -> Cancer, 15-30 -> Leo.
    assert (
        calculate_varga_sign_and_degree(10.0, VargaDivision.D2, hora_rule=HoraRule.PARASHARI)[0]
        == Rashi.LEO
    )
    assert (
        calculate_varga_sign_and_degree(20.0, VargaDivision.D2, hora_rule=HoraRule.PARASHARI)[0]
        == Rashi.CANCER
    )
    assert (
        calculate_varga_sign_and_degree(40.0, VargaDivision.D2, hora_rule=HoraRule.PARASHARI)[0]
        == Rashi.CANCER
    )
    assert (
        calculate_varga_sign_and_degree(50.0, VargaDivision.D2, hora_rule=HoraRule.PARASHARI)[0]
        == Rashi.LEO
    )
    assert (
        calculate_varga_sign_and_degree(
            10.0, VargaDivision.D2, hora_rule=HoraRule.PARIVRITTI_CYCLIC
        )[0]
        == Rashi.ARIES
    )

    # D24: Odd signs start at Leo (5), Even signs start at Cancer (4).
    assert (
        calculate_varga_sign_and_degree(0.1, VargaDivision.D24, hora_rule=HoraRule.PARASHARI)[0]
        == Rashi.LEO
    )
    assert (
        calculate_varga_sign_and_degree(30.1, VargaDivision.D24, hora_rule=HoraRule.PARASHARI)[0]
        == Rashi.CANCER
    )

    # D30 unequal odd zones: [0,5) Ari, [5,10) Aqu, [10,18) Sag, [18,25) Gem, [25,30) Lib.
    for deg, exp in (
        (4.9, Rashi.ARIES),
        (5.0, Rashi.AQUARIUS),
        (10.0, Rashi.SAGITTARIUS),
        (18.0, Rashi.GEMINI),
        (25.0, Rashi.LIBRA),
    ):
        assert (
            calculate_varga_sign_and_degree(deg, VargaDivision.D30, hora_rule=HoraRule.PARASHARI)[0]
            == exp
        )

    # D30 unequal even zones (Taurus=30..60): [0,5) Tau, [5,12) Vir, [12,20) Pis, [20,25) Cap, [25,30) Sco.
    for deg, exp in (
        (34.9, Rashi.TAURUS),
        (35.0, Rashi.VIRGO),
        (42.0, Rashi.PISCES),
        (50.0, Rashi.CAPRICORN),
        (55.0, Rashi.SCORPIO),
    ):
        assert (
            calculate_varga_sign_and_degree(deg, VargaDivision.D30, hora_rule=HoraRule.PARASHARI)[0]
            == exp
        )

    # D60 sign-relative: Taurus (30.1) starts in Taurus (not Aries!), deity reversed in even sign (60 -> Indurekha).
    taurus_rashi, _, _, taurus_deity = calculate_varga_sign_and_degree(
        30.1, VargaDivision.D60, hora_rule=HoraRule.PARASHARI
    )
    assert taurus_rashi == Rashi.TAURUS
    assert taurus_deity is not None and taurus_deity.number == 60

    aries_rashi, _, _, aries_deity = calculate_varga_sign_and_degree(
        0.1, VargaDivision.D60, hora_rule=HoraRule.PARASHARI
    )
    assert aries_rashi == Rashi.ARIES
    assert aries_deity is not None and aries_deity.number == 1
