"""Western angular aspect calculator with applying/separating velocity detection."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from src.astro_engine.western.config import WesternAspectType


class AspectPhase(StrEnum):
    """Relative angular motion toward or away from exactness."""

    APPLYING = "applying"
    SEPARATING = "separating"
    EXACT = "exact"


@dataclass(frozen=True, slots=True)
class AspectPoint:
    """Named point with ecliptic longitude and longitudinal speed (deg/day)."""

    name: str
    longitude: float
    speed_longitude: float


@dataclass(frozen=True, slots=True)
class WesternAspect:
    """Detected aspect between two points within configured orb."""

    body_a: str
    body_b: str
    aspect_type: WesternAspectType
    exact_angle_deg: float
    separation_deg: float
    orb_deg: float
    phase: AspectPhase


def circular_separation_deg(lon_a: float, lon_b: float) -> float:
    """Shortest unsigned ecliptic separation in ``[0.0, 180.0]``."""
    diff = abs((lon_a % 360.0) - (lon_b % 360.0)) % 360.0
    return min(diff, 360.0 - diff)


def determine_aspect_phase(
    lon_a: float,
    speed_a: float,
    lon_b: float,
    speed_b: float,
    target_angle_deg: float,
) -> AspectPhase:
    """Determine APPLYING vs SEPARATING using a small linear time step."""
    eps_days = 1e-4
    sep_now = circular_separation_deg(lon_a, lon_b)
    err_now = abs(sep_now - target_angle_deg)

    sep_next = circular_separation_deg(lon_a + speed_a * eps_days, lon_b + speed_b * eps_days)
    err_next = abs(sep_next - target_angle_deg)

    if abs(err_next - err_now) < 1e-10:
        return AspectPhase.EXACT
    return AspectPhase.APPLYING if err_next < err_now else AspectPhase.SEPARATING


def _append_pair_aspects(
    pt_a: AspectPoint,
    pt_b: AspectPoint,
    active_types: tuple[WesternAspectType, ...],
    aspect_orbs: dict[WesternAspectType, float],
    out: list[WesternAspect],
) -> None:
    sep = circular_separation_deg(pt_a.longitude, pt_b.longitude)
    for aspect_type in active_types:
        exact_angle = aspect_type.exact_angle_deg
        orb = abs(sep - exact_angle)
        if orb <= aspect_orbs[aspect_type]:
            phase = determine_aspect_phase(
                pt_a.longitude,
                pt_a.speed_longitude,
                pt_b.longitude,
                pt_b.speed_longitude,
                exact_angle,
            )
            out.append(
                WesternAspect(
                    body_a=pt_a.name,
                    body_b=pt_b.name,
                    aspect_type=aspect_type,
                    exact_angle_deg=exact_angle,
                    separation_deg=sep,
                    orb_deg=orb,
                    phase=phase,
                )
            )


def calculate_western_aspects(
    points: tuple[AspectPoint, ...],
    *,
    aspect_orbs: dict[WesternAspectType, float],
    include_minor_aspects: bool,
) -> tuple[WesternAspect, ...]:
    """Compute all active major/minor aspects across pairs in ``points``."""
    active_types = tuple(
        aspect_type
        for aspect_type in WesternAspectType
        if (aspect_type in aspect_orbs) and (include_minor_aspects or aspect_type.is_major)
    )

    detected: list[WesternAspect] = []
    for idx, pt_a in enumerate(points):
        for pt_b in points[idx + 1 :]:
            _append_pair_aspects(pt_a, pt_b, active_types, aspect_orbs, detected)
    return tuple(detected)


def calculate_cross_western_aspects(
    sources: tuple[AspectPoint, ...],
    targets: tuple[AspectPoint, ...],
    *,
    aspect_orbs: dict[WesternAspectType, float],
    include_minor_aspects: bool,
) -> tuple[WesternAspect, ...]:
    """Compute active aspects between ``sources`` (e.g. transiting) and ``targets`` (e.g. natal)."""
    active_types = tuple(
        aspect_type
        for aspect_type in WesternAspectType
        if (aspect_type in aspect_orbs) and (include_minor_aspects or aspect_type.is_major)
    )
    detected: list[WesternAspect] = []
    for pt_src in sources:
        for pt_tgt in targets:
            _append_pair_aspects(pt_src, pt_tgt, active_types, aspect_orbs, detected)
    return tuple(detected)
