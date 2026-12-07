"""Sub-second Rashi/Nakshatra Ingress and Retrograde/Direct Station event solver."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.julian import datetime_utc_to_jd_ut, jd_ut_to_datetime_utc
from src.astro_engine.core.root_finding import (
    bisect_root,
    find_signed_angle_crossing,
    wrap_signed_degrees,
)
from src.astro_engine.core.types import Ayanamsa, NodeType, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.vedic.constants import (
    NAKSHATRAS,
    VEDIC_NINE_PLANETS,
    Rashi,
)

MAX_TRANSIT_EVENTS_SPAN_DAYS: Final[int] = 730

# Body-specific coarse scan step (in days) guaranteeing << 1 deg motion per step
# except fast Moon (~0.8 deg per 1.5h), well below Nakshatra (13.33 deg) and Rashi (30 deg).
_SCAN_STEP_DAYS: Final[dict[PlanetBody, float]] = {
    PlanetBody.MOON: 1.5 / 24.0,
    PlanetBody.SUN: 6.0 / 24.0,
    PlanetBody.MERCURY: 6.0 / 24.0,
    PlanetBody.VENUS: 6.0 / 24.0,
    PlanetBody.MARS: 12.0 / 24.0,
    PlanetBody.JUPITER: 1.0,
    PlanetBody.SATURN: 1.0,
    PlanetBody.RAHU: 1.0,
    PlanetBody.KETU: 1.0,
    PlanetBody.URANUS: 1.0,
    PlanetBody.NEPTUNE: 1.0,
    PlanetBody.PLUTO: 1.0,
    PlanetBody.CHIRON: 1.0,
}

_RASHI_BOUNDARIES: Final[tuple[float, ...]] = tuple(i * 30.0 for i in range(12))
_NAKSHATRA_BOUNDARIES: Final[tuple[float, ...]] = tuple((i * 40.0) / 3.0 for i in range(27))


class TransitEventType(StrEnum):
    """Astronomical transit crossing or planetary station category."""

    RASHI_INGRESS = "rashi_ingress"
    NAKSHATRA_INGRESS = "nakshatra_ingress"
    STATION_RETROGRADE = "station_retrograde"
    STATION_DIRECT = "station_direct"


@dataclass(frozen=True, slots=True)
class TransitEvent:
    """Exact sub-second planetary ingress or retrograde/direct station event."""

    event_type: TransitEventType
    body: PlanetBody
    event_jd_ut: float
    event_utc: datetime
    longitude_deg: float
    is_retrograde_crossing: bool
    from_sign: Rashi | None = None
    to_sign: Rashi | None = None
    from_nakshatra_number: int | None = None
    from_nakshatra_name: str | None = None
    to_nakshatra_number: int | None = None
    to_nakshatra_name: str | None = None


@dataclass(frozen=True, slots=True)
class TransitEventsResult:
    """Chronologically ordered planetary ingress and station ledger."""

    engine_version: str
    ayanamsa: Ayanamsa
    node_type: NodeType
    start_utc: datetime
    end_utc: datetime
    events: tuple[TransitEvent, ...]


def _near_boundaries(
    lon: float,
    boundaries: tuple[float, ...],
    *,
    window_deg: float = 5.0,
) -> list[tuple[int, float]]:
    return [
        (idx, deg)
        for idx, deg in enumerate(boundaries)
        if abs(wrap_signed_degrees(lon - deg)) < window_deg
    ]


def compute_transit_events(
    *,
    start_utc: datetime,
    end_utc: datetime,
    ayanamsa: Ayanamsa,
    node_type: NodeType,
    engine: EphemerisEngine,
    bodies: tuple[PlanetBody, ...] = VEDIC_NINE_PLANETS,
    include_rashi_ingress: bool = True,
    include_nakshatra_ingress: bool = True,
    include_retrograde_stations: bool = True,
) -> TransitEventsResult:
    """Find all Rashi/Nakshatra ingresses and Retrograde/Direct stations in ``[start_utc, end_utc]``."""
    if not bodies:
        raise InvalidAstroConfigError("At least one celestial body must be selected")
    if end_utc <= start_utc:
        raise InvalidAstroConfigError("end_utc must be strictly greater than start_utc")
    span_seconds = (end_utc - start_utc).total_seconds()
    if span_seconds > MAX_TRANSIT_EVENTS_SPAN_DAYS * 86400.0 + 1.0:
        raise InvalidAstroConfigError(
            f"Transit event window exceeds maximum of {MAX_TRANSIT_EVENTS_SPAN_DAYS} days"
        )

    start_jd = datetime_utc_to_jd_ut(start_utc)
    end_jd = datetime_utc_to_jd_ut(end_utc)

    detected: list[TransitEvent] = []

    for body in bodies:
        step_days = _SCAN_STEP_DAYS.get(body, 1.0)
        can_station = include_retrograde_stations and body not in (PlanetBody.SUN, PlanetBody.MOON)
        if body in (PlanetBody.RAHU, PlanetBody.KETU) and node_type == NodeType.MEAN:
            # Mean nodes strictly move backward at constant negative rate.
            can_station = False

        def lon_fn(t: float, *, _b: PlanetBody = body) -> float:
            return engine.calculate_planet_position(
                t, _b, ayanamsa=ayanamsa, node_type=node_type
            ).longitude

        def speed_fn(t: float, *, _b: PlanetBody = body) -> float:
            return engine.calculate_planet_position(
                t, _b, ayanamsa=ayanamsa, node_type=node_type
            ).speed_longitude

        t0 = start_jd
        pos0 = engine.calculate_planet_position(t0, body, ayanamsa=ayanamsa, node_type=node_type)

        while t0 < end_jd - 1e-9:
            t1 = min(t0 + step_days, end_jd)
            pos1 = engine.calculate_planet_position(
                t1, body, ayanamsa=ayanamsa, node_type=node_type
            )

            if can_station:
                s0 = pos0.speed_longitude
                s1 = pos1.speed_longitude
                if (abs(s0) < 1e-12) or (s0 * s1 <= 0.0 and not abs(s1) < 1e-12):
                    if abs(s0) < 1e-12:
                        station_jd = t0
                        st_type = (
                            TransitEventType.STATION_RETROGRADE
                            if s1 < 0.0
                            else TransitEventType.STATION_DIRECT
                        )
                    else:
                        station_jd = bisect_root(speed_fn, t0, t1, tol_x=1e-7)
                        st_type = (
                            TransitEventType.STATION_RETROGRADE
                            if s0 > 0.0 > s1
                            else TransitEventType.STATION_DIRECT
                        )
                    st_pos = engine.calculate_planet_position(
                        station_jd, body, ayanamsa=ayanamsa, node_type=node_type
                    )
                    detected.append(
                        TransitEvent(
                            event_type=st_type,
                            body=body,
                            event_jd_ut=station_jd,
                            event_utc=jd_ut_to_datetime_utc(station_jd),
                            longitude_deg=st_pos.longitude,
                            is_retrograde_crossing=(st_type == TransitEventType.STATION_RETROGRADE),
                        )
                    )

            if include_rashi_ingress:
                for b_idx, b_deg in _near_boundaries(pos0.longitude, _RASHI_BOUNDARIES):
                    crossing = find_signed_angle_crossing(lon_fn, t0, t1, b_deg, tol_days=1e-7)
                    if crossing is None:
                        continue
                    c_jd, direction = crossing
                    prev_sign_idx = (b_idx - 1) % 12
                    next_sign_idx = b_idx % 12
                    is_retro = direction < 0
                    from_sign = Rashi((next_sign_idx + 1) if is_retro else (prev_sign_idx + 1))
                    to_sign = Rashi((prev_sign_idx + 1) if is_retro else (next_sign_idx + 1))
                    c_pos = engine.calculate_planet_position(
                        c_jd, body, ayanamsa=ayanamsa, node_type=node_type
                    )
                    detected.append(
                        TransitEvent(
                            event_type=TransitEventType.RASHI_INGRESS,
                            body=body,
                            event_jd_ut=c_jd,
                            event_utc=jd_ut_to_datetime_utc(c_jd),
                            longitude_deg=c_pos.longitude,
                            is_retrograde_crossing=is_retro,
                            from_sign=from_sign,
                            to_sign=to_sign,
                        )
                    )

            if include_nakshatra_ingress:
                for b_idx, b_deg in _near_boundaries(pos0.longitude, _NAKSHATRA_BOUNDARIES):
                    crossing = find_signed_angle_crossing(lon_fn, t0, t1, b_deg, tol_days=1e-7)
                    if crossing is None:
                        continue
                    c_jd, direction = crossing
                    prev_nak = NAKSHATRAS[(b_idx - 1) % 27]
                    next_nak = NAKSHATRAS[b_idx % 27]
                    is_retro = direction < 0
                    from_nak = next_nak if is_retro else prev_nak
                    to_nak = prev_nak if is_retro else next_nak
                    c_pos = engine.calculate_planet_position(
                        c_jd, body, ayanamsa=ayanamsa, node_type=node_type
                    )
                    detected.append(
                        TransitEvent(
                            event_type=TransitEventType.NAKSHATRA_INGRESS,
                            body=body,
                            event_jd_ut=c_jd,
                            event_utc=jd_ut_to_datetime_utc(c_jd),
                            longitude_deg=c_pos.longitude,
                            is_retrograde_crossing=is_retro,
                            from_nakshatra_number=from_nak.number,
                            from_nakshatra_name=from_nak.name,
                            to_nakshatra_number=to_nak.number,
                            to_nakshatra_name=to_nak.name,
                        )
                    )

            t0, pos0 = t1, pos1

    detected.sort(key=lambda ev: (ev.event_jd_ut, ev.body.value, ev.event_type.value))
    return TransitEventsResult(
        engine_version=ENGINE_VERSION,
        ayanamsa=ayanamsa,
        node_type=node_type,
        start_utc=start_utc,
        end_utc=end_utc,
        events=tuple(detected),
    )
