"""Coordinate-based IANA timezone resolution and exact historical local-to-UTC conversion."""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from enum import StrEnum
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from timezonefinder import TimezoneFinder

from src.astro_engine.core.exceptions import (
    AmbiguousLocalTimeError,
    NonExistentLocalTimeError,
    TimezoneResolutionError,
)

_TF_LOCK = threading.Lock()
_TF_INSTANCE: TimezoneFinder | None = None


def _get_timezone_finder() -> TimezoneFinder:
    global _TF_INSTANCE
    if _TF_INSTANCE is None:
        with _TF_LOCK:
            if _TF_INSTANCE is None:
                _TF_INSTANCE = TimezoneFinder(in_memory=False)
    return _TF_INSTANCE


class DstAmbiguityPolicy(StrEnum):
    """How to handle local timestamps occurring twice during a DST fall-back fold."""

    RAISE = "raise"
    EARLIER = "earlier"
    LATER = "later"


class DstGapPolicy(StrEnum):
    """How to handle local timestamps skipped during a DST spring-forward gap."""

    RAISE = "raise"


@dataclass(frozen=True, slots=True)
class LocalizedTimestamp:
    """Resolved historical local timestamp paired with its exact UTC equivalent."""

    local_datetime: datetime
    utc_datetime: datetime
    iana_timezone: str
    utc_offset_seconds: int
    fold: int
    is_ambiguous: bool


def resolve_iana_timezone(
    latitude: float,
    longitude: float,
    *,
    allow_ocean_zones: bool = False,
) -> str:
    """Resolve WGS84 ``(latitude, longitude)`` to an exact IANA timezone identifier.

    Uses land timezone polygons by default so unmapped ocean coordinates or swapped
    lat/lon pairs fail loudly with ``TimezoneResolutionError`` instead of silently
    returning a nautical ``Etc/GMT`` offset. Pass ``allow_ocean_zones=True`` only
    when maritime births are explicitly expected.
    """
    if not math.isfinite(latitude) or not (-90.0 <= latitude <= 90.0):
        raise TimezoneResolutionError(f"Latitude must be within [-90.0, 90.0], got {latitude!r}")
    if not math.isfinite(longitude) or not (-180.0 <= longitude <= 180.0):
        raise TimezoneResolutionError(
            f"Longitude must be within [-180.0, 180.0], got {longitude!r}"
        )

    finder = _get_timezone_finder()
    with _TF_LOCK:
        zone_name = (
            finder.timezone_at(lng=longitude, lat=latitude)
            if allow_ocean_zones
            else finder.timezone_at_land(lng=longitude, lat=latitude)
        )

    if not zone_name:
        raise TimezoneResolutionError(
            f"Could not resolve IANA timezone for coordinates ({latitude}, {longitude}). "
            "Verify coordinate order (lat, lon) or provide an explicit IANA timezone."
        )
    return zone_name


def local_to_utc(
    local_date: date,
    local_time: time,
    iana_timezone: str,
    *,
    ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE,
    gap_policy: DstGapPolicy = DstGapPolicy.RAISE,
) -> LocalizedTimestamp:
    """Convert a naive local birth date/time and IANA zone to exact UTC using ``tzdata``.

    Handles historical pre-1970 local mean time/regional transitions and international DST.
    Explicitly detects DST spring-forward gaps and fall-back folds instead of silently
    assuming ``fold=0``.
    """
    if local_time.tzinfo is not None:
        raise TimezoneResolutionError(
            "local_time must be timezone-naive when converting with iana_timezone"
        )
    if not iana_timezone or not iana_timezone.strip():
        raise TimezoneResolutionError("iana_timezone must be a non-empty IANA zone identifier")

    try:
        tz = ZoneInfo(iana_timezone)
    except (ZoneInfoNotFoundError, ValueError, KeyError) as exc:
        raise TimezoneResolutionError(
            f"Unknown or invalid IANA timezone: {iana_timezone!r}"
        ) from exc

    naive_dt = datetime.combine(local_date, local_time)
    dt_earlier = naive_dt.replace(tzinfo=tz, fold=0)
    dt_later = naive_dt.replace(tzinfo=tz, fold=1)

    utc_earlier = dt_earlier.astimezone(UTC)
    utc_later = dt_later.astimezone(UTC)

    roundtrip_earlier = utc_earlier.astimezone(tz).replace(tzinfo=None)
    roundtrip_later = utc_later.astimezone(tz).replace(tzinfo=None)

    if (
        roundtrip_earlier != naive_dt
        and roundtrip_later != naive_dt
        and gap_policy == DstGapPolicy.RAISE
    ):
        raise NonExistentLocalTimeError(
            f"Local time {naive_dt.isoformat()} does not exist in {iana_timezone} "
            "(skipped during forward clock transition)."
        )

    is_ambiguous = utc_earlier != utc_later
    if is_ambiguous:
        if ambiguity_policy == DstAmbiguityPolicy.RAISE:
            raise AmbiguousLocalTimeError(
                f"Local time {naive_dt.isoformat()} occurred twice in {iana_timezone} "
                f"(UTC {utc_earlier.isoformat()} vs {utc_later.isoformat()}). "
                "Pass DstAmbiguityPolicy.EARLIER or DstAmbiguityPolicy.LATER."
            )
        if ambiguity_policy == DstAmbiguityPolicy.LATER:
            chosen_local = dt_later
            chosen_utc = utc_later
            chosen_fold = 1
        else:
            chosen_local = dt_earlier
            chosen_utc = utc_earlier
            chosen_fold = 0
    else:
        chosen_local = dt_earlier
        chosen_utc = utc_earlier
        chosen_fold = 0

    offset = chosen_local.utcoffset()
    if offset is None:
        raise TimezoneResolutionError(
            f"Could not determine UTC offset for {naive_dt.isoformat()} in {iana_timezone}"
        )

    return LocalizedTimestamp(
        local_datetime=chosen_local,
        utc_datetime=chosen_utc,
        iana_timezone=iana_timezone,
        utc_offset_seconds=int(offset.total_seconds()),
        fold=chosen_fold,
        is_ambiguous=is_ambiguous,
    )
