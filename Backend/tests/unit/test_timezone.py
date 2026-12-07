"""Tests for coordinate-based timezone lookup and historical IANA tzdata conversion."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest
from src.astro_engine.core.exceptions import (
    AmbiguousLocalTimeError,
    NonExistentLocalTimeError,
    TimezoneResolutionError,
)
from src.astro_engine.core.timezone import (
    DstAmbiguityPolicy,
    local_to_utc,
    resolve_iana_timezone,
)


@pytest.mark.unit
def test_resolve_iana_timezone_for_cities_and_reject_ocean() -> None:
    """Valid coordinates resolve exact IANA zones; unmapped ocean or swapped coords raise."""
    assert resolve_iana_timezone(28.6139, 77.2090) == "Asia/Kolkata"
    assert resolve_iana_timezone(40.7128, -74.0060) == "America/New_York"
    assert resolve_iana_timezone(51.5074, -0.1278) == "Europe/London"

    with pytest.raises(TimezoneResolutionError, match="Could not resolve IANA timezone"):
        resolve_iana_timezone(0.0, -140.0)

    # Swapped Delhi coordinates (77.2090 N, 28.6139 E -> Arctic Ocean) must fail loudly
    with pytest.raises(TimezoneResolutionError, match="Could not resolve IANA timezone"):
        resolve_iana_timezone(77.2090, 28.6139)

    assert resolve_iana_timezone(0.0, -140.0, allow_ocean_zones=True) == "Etc/GMT+9"


@pytest.mark.unit
def test_pre_1970_historical_tzdata_rules() -> None:
    """Pre-1970 local mean time and WWII offsets match exact IANA tzdata history."""
    # 1900-01-01 in Asia/Kolkata: Madras Local Time (+05:21:10 = 19270s)
    res_1900 = local_to_utc(date(1900, 1, 1), time(12, 0), "Asia/Kolkata")
    assert res_1900.utc_offset_seconds == 19270
    assert res_1900.utc_datetime == datetime(1900, 1, 1, 6, 38, 50, tzinfo=UTC)

    # 1943-06-15 in Asia/Kolkata: WWII IST (+06:30 = 23400s)
    res_1943 = local_to_utc(date(1943, 6, 15), time(12, 0), "Asia/Kolkata")
    assert res_1943.utc_offset_seconds == 23400
    assert res_1943.utc_datetime == datetime(1943, 6, 15, 5, 30, 0, tzinfo=UTC)

    # 1969-01-15 in Europe/London: British Standard Time experiment (+01:00 = 3600s)
    res_1969 = local_to_utc(date(1969, 1, 15), time(12, 0), "Europe/London")
    assert res_1969.utc_offset_seconds == 3600
    assert res_1969.utc_datetime == datetime(1969, 1, 15, 11, 0, 0, tzinfo=UTC)


@pytest.mark.unit
def test_dst_spring_forward_gap_raises_explicit_error() -> None:
    """Skipped local time during spring-forward DST must raise NonExistentLocalTimeError."""
    with pytest.raises(NonExistentLocalTimeError, match="does not exist"):
        local_to_utc(date(2023, 3, 12), time(2, 30), "America/New_York")


@pytest.mark.unit
def test_dst_fall_back_fold_requires_explicit_disambiguation() -> None:
    """Repeated DST fall-back hour must raise unless EARLIER or LATER is specified."""
    with pytest.raises(AmbiguousLocalTimeError, match="occurred twice"):
        local_to_utc(date(2023, 11, 5), time(1, 30), "America/New_York")

    earlier = local_to_utc(
        date(2023, 11, 5),
        time(1, 30),
        "America/New_York",
        ambiguity_policy=DstAmbiguityPolicy.EARLIER,
    )
    later = local_to_utc(
        date(2023, 11, 5),
        time(1, 30),
        "America/New_York",
        ambiguity_policy=DstAmbiguityPolicy.LATER,
    )
    assert earlier.is_ambiguous is True
    assert earlier.fold == 0
    assert earlier.utc_offset_seconds == -14400
    assert earlier.utc_datetime == datetime(2023, 11, 5, 5, 30, tzinfo=UTC)

    assert later.is_ambiguous is True
    assert later.fold == 1
    assert later.utc_offset_seconds == -18000
    assert later.utc_datetime == datetime(2023, 11, 5, 6, 30, tzinfo=UTC)
