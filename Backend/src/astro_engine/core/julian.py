"""Pure Julian Day (UT) and UTC datetime conversion helpers."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import swisseph as swe

from src.astro_engine.core.exceptions import InvalidAstroConfigError


def datetime_utc_to_jd_ut(utc_dt: datetime) -> float:
    """Convert a timezone-aware datetime to Julian Day Number in Universal Time (UT)."""
    if utc_dt.tzinfo is None or utc_dt.utcoffset() is None:
        raise InvalidAstroConfigError(
            "utc_dt must be timezone-aware before conversion to Julian Day."
        )
    utc = utc_dt.astimezone(UTC)
    decimal_hour = (
        utc.hour + utc.minute / 60.0 + (utc.second + utc.microsecond / 1_000_000.0) / 3600.0
    )
    return float(swe.julday(utc.year, utc.month, utc.day, decimal_hour, swe.GREG_CAL))


def jd_ut_to_datetime_utc(jd_ut: float) -> datetime:
    """Convert a Julian Day Number (UT, Gregorian) back to a UTC ``datetime``."""
    if not math.isfinite(jd_ut):
        raise InvalidAstroConfigError(f"Julian Day must be finite, got {jd_ut!r}")
    year, month, day, decimal_hour = swe.revjul(jd_ut, swe.GREG_CAL)
    total_microseconds = round(decimal_hour * 3_600_000_000)
    base_day = datetime(year, month, day, tzinfo=UTC)
    return base_day + timedelta(microseconds=total_microseconds)
