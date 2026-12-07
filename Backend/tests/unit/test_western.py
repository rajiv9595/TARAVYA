"""Unit tests for Western Tropical charts, major/minor aspects, and applying/separating logic."""

from __future__ import annotations

from datetime import date, time

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import HouseCalculationError
from src.astro_engine.core.types import GeoLocation, HouseSystem, NodeType, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.western.aspects import (
    AspectPhase,
    AspectPoint,
    calculate_western_aspects,
    circular_separation_deg,
    determine_aspect_phase,
)
from src.astro_engine.western.chart import compute_western_chart
from src.astro_engine.western.config import (
    DEFAULT_WESTERN_ASPECT_ORBS,
    WesternAspectType,
    WesternConfig,
)


@pytest.mark.unit
def test_circular_separation_and_applying_vs_separating_phases() -> None:
    """Separation stays in [0, 180] and applying/separating tracks velocity convergence."""
    assert circular_separation_deg(358.0, 2.0) == pytest.approx(4.0)
    assert circular_separation_deg(0.0, 180.0) == pytest.approx(180.0)
    assert circular_separation_deg(10.0, 280.0) == pytest.approx(90.0)

    # Planet A at 118 deg moving +1.0 deg/day toward Planet B at 0 deg (+0.1 deg/day) -> exact 120 Trine approaching!
    assert determine_aspect_phase(118.0, 1.0, 0.0, 0.1, 120.0) == AspectPhase.APPLYING
    # Planet A at 122 deg moving +1.0 deg/day away from 120 Trine -> SEPARATING!
    assert determine_aspect_phase(122.0, 1.0, 0.0, 0.1, 120.0) == AspectPhase.SEPARATING

    # Retrograde conjunction across 359/0 wrap: A at 1.0 moving -1.0/day toward B at 359.0 (stationary).
    assert determine_aspect_phase(1.0, -1.0, 359.0, 0.0, 0.0) == AspectPhase.APPLYING

    # Minor aspect toggle: Quincunx (150 deg) detected only when include_minor_aspects=True.
    # Sun at 8.0 (+1.0/day) and Saturn at 159.0 (+0.05/day): separation 151.0 -> shrinks toward 150.0 (APPLYING).
    pts = (AspectPoint("sun", 8.0, 1.0), AspectPoint("saturn", 159.0, 0.05))
    major_only = calculate_western_aspects(
        pts, aspect_orbs=dict(DEFAULT_WESTERN_ASPECT_ORBS), include_minor_aspects=False
    )
    with_minor = calculate_western_aspects(
        pts, aspect_orbs=dict(DEFAULT_WESTERN_ASPECT_ORBS), include_minor_aspects=True
    )
    assert major_only == ()
    assert len(with_minor) == 1
    assert with_minor[0].aspect_type == WesternAspectType.QUINCUNX
    assert with_minor[0].phase == AspectPhase.APPLYING

    # Sun at 10.0 (+1.0/day) and Saturn at 159.0 (+0.05/day): separation 149.0 shrinks away from 150.0 (SEPARATING).
    pts_sep = (AspectPoint("sun", 10.0, 1.0), AspectPoint("saturn", 159.0, 0.05))
    with_minor_sep = calculate_western_aspects(
        pts_sep, aspect_orbs=dict(DEFAULT_WESTERN_ASPECT_ORBS), include_minor_aspects=True
    )
    assert with_minor_sep[0].phase == AspectPhase.SEPARATING


@pytest.mark.unit
def test_western_chart_toggles_and_high_latitude_placidus_failure(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Verify Western tropical toggles (Chiron/Nodes/Angles), distribution sums, and polar Placidus failure."""
    london = GeoLocation(latitude=51.5074, longitude=-0.1278)
    cfg_full = WesternConfig.tropical_reference(
        house_system=HouseSystem.PLACIDUS,
        node_type=NodeType.TRUE,
        include_minor_aspects=True,
        include_chiron=True,
        include_lunar_nodes=True,
        include_angles_in_aspects=True,
    )
    ctx = compute_western_chart(
        local_date=date(1998, 7, 14),
        local_time=time(14, 15),
        location=london,
        config=cfg_full,
        engine=ephemeris_engine,
    )

    assert ctx.engine_version == ENGINE_VERSION
    assert PlanetBody.CHIRON in ctx.planets
    assert PlanetBody.RAHU in ctx.planets
    assert sum(ctx.element_counts.values()) == 10
    assert sum(ctx.modality_counts.values()) == 10
    for asp in ctx.aspects:
        assert 0.0 <= asp.separation_deg <= 180.0

    # Toggling Chiron and nodes off excludes them cleanly.
    cfg_min = WesternConfig.tropical_reference(
        house_system=HouseSystem.WHOLE_SIGN,
        include_chiron=False,
        include_lunar_nodes=False,
        include_angles_in_aspects=False,
    )
    ctx_min = compute_western_chart(
        local_date=date(1998, 7, 14),
        local_time=time(14, 15),
        location=london,
        config=cfg_min,
        engine=ephemeris_engine,
    )
    assert PlanetBody.CHIRON not in ctx_min.planets
    assert PlanetBody.RAHU not in ctx_min.planets
    assert len(ctx_min.planets) == 10

    # Polar Placidus failure raises HouseCalculationError.
    with pytest.raises(HouseCalculationError):
        compute_western_chart(
            local_date=date(2000, 6, 21),
            local_time=time(12, 0),
            iana_timezone="Arctic/Longyearbyen",
            location=GeoLocation(latitude=78.22, longitude=15.63),
            config=cfg_full,
            engine=ephemeris_engine,
        )
