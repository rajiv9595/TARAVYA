"""Unit tests for 4-level Vimshottari (120y) and 2-level Yogini (36y) Dasha engines."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from src.astro_engine.core.julian import datetime_utc_to_jd_ut
from src.astro_engine.core.types import PlanetBody
from src.astro_engine.vedic.config import DashaYearLength
from src.astro_engine.vedic.dashas import (
    VIMSHOTTARI_YEARS_BY_PLANET,
    YoginiName,
    active_vimshottari_chain,
    calculate_vimshottari_dasha,
    calculate_yogini_dasha,
)


@pytest.mark.unit
@pytest.mark.parametrize(
    "year_length",
    [
        DashaYearLength.GREGORIAN_365_2425,
        DashaYearLength.JULIAN_365_25,
        DashaYearLength.SAVANA_360,
    ],
)
def test_vimshottari_120_year_cycle_and_4_level_partition_invariant(
    year_length: DashaYearLength,
) -> None:
    """Vimshottari spans 120 years total with zero gaps or overlaps across all 4 levels."""
    birth_jd = datetime_utc_to_jd_ut(datetime(1995, 6, 15, 8, 45, tzinfo=UTC))
    # 5 degrees into Rohini (Nakshatra #4, Moon lord = 10 yrs; 3/8 elapsed).
    moon_lon = 40.0 + 5.0

    tl = calculate_vimshottari_dasha(birth_jd, moon_lon, year_length=year_length, max_level=4)
    assert tl.moon_nakshatra_number == 4
    assert tl.birth_dasha_lord == PlanetBody.MOON
    assert tl.balance_at_birth_years == pytest.approx(6.25, abs=1e-12)

    elapsed_days_before_birth = (
        VIMSHOTTARI_YEARS_BY_PLANET[tl.birth_dasha_lord] - tl.balance_at_birth_years
    ) * year_length.days
    total_days = elapsed_days_before_birth + sum(m.duration_days for m in tl.mahadashas)
    assert total_days / year_length.days == pytest.approx(120.0, abs=1e-9)

    for idx, maha in enumerate(tl.mahadashas):
        if idx == 0:
            assert maha.start_jd_ut == pytest.approx(birth_jd, abs=1e-12)
        else:
            assert maha.start_jd_ut == pytest.approx(tl.mahadashas[idx - 1].end_jd_ut, abs=1e-12)

        assert maha.sub_periods[0].start_jd_ut == pytest.approx(maha.start_jd_ut, abs=1e-12)
        assert maha.sub_periods[-1].end_jd_ut == pytest.approx(maha.end_jd_ut, abs=1e-12)

        for a_idx, antar in enumerate(maha.sub_periods):
            if a_idx > 0:
                assert antar.start_jd_ut == pytest.approx(
                    maha.sub_periods[a_idx - 1].end_jd_ut, abs=1e-12
                )
            assert antar.sub_periods[0].start_jd_ut == pytest.approx(antar.start_jd_ut, abs=1e-12)
            assert antar.sub_periods[-1].end_jd_ut == pytest.approx(antar.end_jd_ut, abs=1e-12)
            for p_idx, prat in enumerate(antar.sub_periods):
                if p_idx > 0:
                    assert prat.start_jd_ut == pytest.approx(
                        antar.sub_periods[p_idx - 1].end_jd_ut, abs=1e-12
                    )
                assert prat.sub_periods[0].start_jd_ut == pytest.approx(prat.start_jd_ut, abs=1e-12)
                assert prat.sub_periods[-1].end_jd_ut == pytest.approx(prat.end_jd_ut, abs=1e-12)
                for s_idx, sook in enumerate(prat.sub_periods):
                    if s_idx > 0:
                        assert sook.start_jd_ut == pytest.approx(
                            prat.sub_periods[s_idx - 1].end_jd_ut, abs=1e-12
                        )

    # Active chain lookup 15 years after birth returns exact 4-level stack.
    target = birth_jd + 15.0 * year_length.days
    chain = active_vimshottari_chain(tl, target)
    assert len(chain) == 4
    assert [p.level for p in chain] == [1, 2, 3, 4]
    for p in chain:
        assert p.start_jd_ut <= target < p.end_jd_ut


@pytest.mark.unit
def test_yogini_dasha_36_year_cycle() -> None:
    """Yogini Dasha maps Nakshatra cleanly and partitions a full 36-year cycle."""
    birth_jd = datetime_utc_to_jd_ut(datetime(2000, 1, 1, 12, 0, tzinfo=UTC))
    # Ashwini (1) -> (1+3)%8 = 4 (Bhramari, 4 years); 0.0 deg -> full balance = 4.0 yrs.
    y_tl = calculate_yogini_dasha(birth_jd, 0.0, year_length=DashaYearLength.GREGORIAN_365_2425)
    assert y_tl.birth_yogini == YoginiName.BHRAMARI
    assert y_tl.balance_at_birth_years == pytest.approx(4.0, abs=1e-12)
    total_years = (
        sum(m.duration_days for m in y_tl.mahadashas) / DashaYearLength.GREGORIAN_365_2425.days
    )
    assert total_years == pytest.approx(36.0, abs=1e-9)
    for maha in y_tl.mahadashas:
        assert len(maha.sub_periods) == 8
        assert maha.sub_periods[0].start_jd_ut == pytest.approx(maha.start_jd_ut, abs=1e-12)
        assert maha.sub_periods[-1].end_jd_ut == pytest.approx(maha.end_jd_ut, abs=1e-12)
