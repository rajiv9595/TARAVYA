"""Sub-second deterministic root-finding helpers for ephemeris boundaries and ingresses."""

from __future__ import annotations

from collections.abc import Callable


def wrap_signed_degrees(delta: float) -> float:
    """Wrap an angle difference cleanly into ``[-180.0, 180.0)``."""
    return ((delta + 180.0) % 360.0) - 180.0


def bisect_root(
    fn: Callable[[float], float],
    low: float,
    high: float,
    *,
    tol_x: float = 1e-7,
    max_iter: int = 64,
) -> float:
    """Solve ``fn(x) == 0`` on a bracket ``[low, high]`` using safeguarded bisection."""
    f_low = fn(low)
    if f_low == 0.0:
        return low
    f_high = fn(high)
    if f_high == 0.0:
        return high
    if f_low * f_high > 0.0:
        raise ValueError(f"Root not bracketed on [{low}, {high}]: {f_low}, {f_high}")

    a, b = low, high
    fa, fb = f_low, f_high
    for _ in range(max_iter):
        if abs(b - a) <= tol_x:
            return 0.5 * (a + b)
        # Try safeguarded secant/false-position step inside interior; fall back to midpoint.
        mid = 0.5 * (a + b)
        if fb != fa:
            sec = a - fa * (b - a) / (fb - fa)
            span = abs(b - a)
            if a + 0.05 * span < sec < b - 0.05 * span:
                mid = sec
        fm = fn(mid)
        if abs(fm) < 1e-12:
            return mid
        if fa * fm <= 0.0:
            b, fb = mid, fm
        else:
            a, fa = mid, fm
    return 0.5 * (a + b)


def find_signed_angle_crossing(
    fn_deg: Callable[[float], float],
    t0: float,
    t1: float,
    target_deg: float,
    *,
    tol_days: float = 1e-7,
) -> tuple[float, int] | None:
    """Return ``(crossing_jd, direction)`` on ``[t0, t1)`` where direction is ``+1`` or ``-1``.

    Avoids false ``+-180 deg`` wraparound crossings when scanning continuous ecliptic angles
    with small time steps.
    """
    d0 = wrap_signed_degrees(fn_deg(t0) - target_deg)
    d1 = wrap_signed_degrees(fn_deg(t1) - target_deg)

    # Ignore far-side branch cut near +-180 deg.
    if abs(d0) >= 90.0 or abs(d1) >= 90.0:
        return None

    if abs(d0) < 1e-11:
        # Exact landing at interval start -> determine sign direction from d1.
        direction = 1 if d1 >= 0.0 else -1
        return t0, direction

    # Interval end t1 is handled by the next interval's t0 unless caller checks end boundary.
    if abs(d1) < 1e-11:
        return None

    if d0 * d1 > 0.0:
        return None

    direction = 1 if d1 > d0 else -1
    root = bisect_root(
        lambda t: wrap_signed_degrees(fn_deg(t) - target_deg),
        t0,
        t1,
        tol_x=tol_days,
    )
    return root, direction
