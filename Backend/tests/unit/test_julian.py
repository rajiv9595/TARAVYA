"""Tests for Julian Day UT/TT conversions."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.julian import datetime_utc_to_jd_ut, jd_ut_to_datetime_utc


@pytest.mark.unit
def test_j2000_epoch_conversion() -> None:
    """2000-01-01 12:00:00 UTC must map exactly to JD 2451545.0."""
    j2000 = datetime(2000, 1, 1, 12, 0, 0, tzinfo=UTC)
    jd = datetime_utc_to_jd_ut(j2000)
    assert jd == pytest.approx(2451545.0, abs=1e-12)
    assert jd_ut_to_datetime_utc(jd) == j2000


@pytest.mark.unit
def test_naive_datetime_is_rejected() -> None:
    """Naive datetimes must raise InvalidAstroConfigError."""
    with pytest.raises(InvalidAstroConfigError, match="timezone-aware"):
        datetime_utc_to_jd_ut(datetime(2000, 1, 1, 12, 0))


@pytest.mark.unit
def test_non_utc_aware_datetime_normalizes_and_computes_delta_t(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Offset-aware datetime converts cleanly to UTC JD and computes positive Delta-T."""
    ist = timezone(timedelta(hours=5, minutes=30))
    dt_ist = datetime(2024, 5, 1, 17, 30, 0, tzinfo=ist)
    jd_info = ephemeris_engine.compute_julian_day_info(dt_ist)
    expected_jd = datetime_utc_to_jd_ut(datetime(2024, 5, 1, 12, 0, 0, tzinfo=UTC))
    assert jd_info.jd_ut == pytest.approx(expected_jd, abs=1e-12)
    assert jd_info.delta_t_days > 0.0
    assert jd_info.jd_tt == pytest.approx(jd_info.jd_ut + jd_info.delta_t_days, abs=1e-12)
