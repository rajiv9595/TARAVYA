"""Unit tests for KP 249-division sub-lords, Placidus cusps, significators, and Ruling Planets."""

from __future__ import annotations

from datetime import date, time
from fractions import Fraction

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import HouseCalculationError
from src.astro_engine.core.types import Ayanamsa, GeoLocation, NodeType, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.kp.chart import compute_kp_chart
from src.astro_engine.kp.config import KPConfig, KPNodeAgentRule
from src.astro_engine.kp.cusps import KPCuspInfo, KPPlanetPlacement
from src.astro_engine.kp.significators import compute_kp_significators
from src.astro_engine.kp.sublords import KP_249_TABLE, lookup_kp_lords
from src.astro_engine.vedic.constants import Rashi
from src.astro_engine.vedic.panchang import Vara


@pytest.mark.unit
def test_kp_249_table_contiguous_partition_invariant() -> None:
    """KP 249 sub-lord table must contiguously partition [0, 360) with zero gaps or overlaps."""
    assert len(KP_249_TABLE) == 249
    assert KP_249_TABLE[0].number == 1
    assert KP_249_TABLE[0].start_deg == Fraction(0)
    assert KP_249_TABLE[-1].number == 249
    assert KP_249_TABLE[-1].end_deg == Fraction(360)

    for idx in range(len(KP_249_TABLE) - 1):
        curr = KP_249_TABLE[idx]
        nxt = KP_249_TABLE[idx + 1]
        assert nxt.number == curr.number + 1
        assert curr.end_deg == nxt.start_deg
        assert curr.end_deg > curr.start_deg

    # Verify Rashi split at 30.0 deg preserves Star/Sub lord while switching Sign/Sign-lord.
    before_30 = lookup_kp_lords(29.999999)
    at_30 = lookup_kp_lords(30.0)
    assert before_30.rashi == Rashi.ARIES
    assert at_30.rashi == Rashi.TAURUS
    assert before_30.sign_lord == PlanetBody.MARS
    assert at_30.sign_lord == PlanetBody.VENUS
    assert before_30.star_lord == at_30.star_lord
    assert before_30.sub_lord == at_30.sub_lord
    assert at_30.division_249_number == before_30.division_249_number + 1

    # Verify Ashwini 0.0 -> Ketu/Ketu/Ketu/Ketu
    zero = lookup_kp_lords(0.0)
    assert (zero.sign_lord, zero.star_lord, zero.sub_lord, zero.sub_sub_lord) == (
        PlanetBody.MARS,
        PlanetBody.KETU,
        PlanetBody.KETU,
        PlanetBody.KETU,
    )


@pytest.mark.unit
def test_kp_high_latitude_placidus_raises_house_calculation_error(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Polar latitudes where Placidus cusps fail must raise HouseCalculationError (no fallback)."""
    svalbard = GeoLocation(latitude=75.0, longitude=15.0)
    cfg = KPConfig.kp_reference()
    with pytest.raises(HouseCalculationError):
        compute_kp_chart(
            local_date=date(2000, 6, 21),
            local_time=time(12, 0),
            iana_timezone="Arctic/Longyearbyen",
            location=svalbard,
            config=cfg,
            engine=ephemeris_engine,
        )


@pytest.mark.unit
def test_kp_ayanamsa_variants_and_sunrise_ruling_planets(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """KP supports KRISHNAMURTI vs KRISHNAMURTI_VP291 and sunrise-anchored Day Lord."""
    delhi = GeoLocation(latitude=28.6139, longitude=77.2090)

    # 2024-04-09 02:30 IST (Tuesday before sunrise -> Somavara / Moon Day Lord)
    ctx_old = compute_kp_chart(
        local_date=date(2024, 4, 9),
        local_time=time(2, 30),
        location=delhi,
        config=KPConfig.kp_reference(ayanamsa=Ayanamsa.KRISHNAMURTI, node_type=NodeType.MEAN),
        engine=ephemeris_engine,
    )
    ctx_new = compute_kp_chart(
        local_date=date(2024, 4, 9),
        local_time=time(2, 30),
        location=delhi,
        config=KPConfig.kp_reference(ayanamsa=Ayanamsa.KRISHNAMURTI_VP291, node_type=NodeType.TRUE),
        engine=ephemeris_engine,
    )

    assert ctx_old.engine_version == ENGINE_VERSION
    assert ctx_old.ayanamsa_deg != ctx_new.ayanamsa_deg
    assert ctx_old.config_fingerprint != ctx_new.config_fingerprint
    assert ctx_old.ruling_planets.vara == Vara.SOMAVARA
    assert ctx_old.ruling_planets.day_lord == PlanetBody.MOON
    assert len(ctx_old.cusps) == 12


@pytest.mark.unit
def test_kp_4_level_significators_and_node_agency() -> None:
    """Verify A->B->C->D hierarchy and Rahu/Ketu agent inheritance rules."""
    # Construct deterministic cusp & planet placements for direct verification.
    cusps = tuple(
        KPCuspInfo(
            house_number=i + 1,
            longitude=i * 30.0 + 1.0,
            lords=lookup_kp_lords(i * 30.0 + 1.0),
        )
        for i in range(12)
    )
    # House 1 cusp = Aries 1 deg (lord = Mars).
    # Put Sun at Taurus 12 deg (Rohini -> star lord Moon, house 2).
    # Put Moon in House 1 (Aries 1 deg -> star lord Ketu, occupant of H1).
    # Put Venus in Ashwini (star lord Ketu) -> since Ketu is agent of Mars/Sun? Put Venus in Rohini (star lord Moon -> Level A for H1!).
    # Put Jupiter in Dhanishta (Aquarius 1 deg -> star lord Mars -> Level C for H1 since Mars is H1 lord!).
    # Put Rahu conjunct Moon within 1.5 deg in Aries 2.5 deg -> Rahu acts as agent of Moon (occupant of H1) and Mars (dispositor)!
    longs = {
        PlanetBody.SUN: 42.0,  # Taurus 12 (H2, Rohini -> star Moon)
        PlanetBody.MOON: 1.0,  # Aries 1 (H1, Ashwini -> star Ketu)
        PlanetBody.MARS: 120.5,  # Leo 0.5 (H5, Magha -> star Ketu)
        PlanetBody.MERCURY: 160.0,  # Virgo 10 (H6, Hasta -> star Moon)
        PlanetBody.JUPITER: 301.0,  # Aquarius 1 (H11, Dhanishta -> star Mars)
        PlanetBody.VENUS: 45.0,  # Taurus 15 (H2, Rohini -> star Moon)
        PlanetBody.SATURN: 215.0,  # Scorpio 5 (H8, Anuradha -> star Saturn)
        PlanetBody.RAHU: 2.5,  # Aries 2.5 (H1, conjunct Moon within 3d20m!)
        PlanetBody.KETU: 182.5,  # Libra 2.5 (H7)
    }
    houses = {
        PlanetBody.SUN: 2,
        PlanetBody.MOON: 1,
        PlanetBody.MARS: 5,
        PlanetBody.MERCURY: 6,
        PlanetBody.JUPITER: 11,
        PlanetBody.VENUS: 2,
        PlanetBody.SATURN: 8,
        PlanetBody.RAHU: 1,
        PlanetBody.KETU: 7,
    }
    placements = {
        b: KPPlanetPlacement(
            body=b,
            longitude=longs[b],
            latitude=0.0,
            speed_longitude=0.5,
            is_retrograde=False,
            house=houses[b],
            lords=lookup_kp_lords(longs[b]),
        )
        for b in longs
    }

    sig_all = compute_kp_significators(
        cusps,
        placements,
        node_agent_rule=KPNodeAgentRule.ALL_FOUR_LEVELS,
        node_conjunction_orb_deg=10.0 / 3.0,
    )
    h1 = sig_all.by_house[1]
    assert set(h1.level_a) == {PlanetBody.SUN, PlanetBody.MERCURY, PlanetBody.VENUS}
    assert set(h1.level_b) == {PlanetBody.MOON, PlanetBody.RAHU}
    assert PlanetBody.JUPITER in h1.level_c
    assert h1.level_d == (PlanetBody.MARS,)

    # Rahu represents Moon (conjunct), Mars (sign lord), Ketu (star lord)
    assert PlanetBody.MOON in sig_all.by_planet[PlanetBody.RAHU].agent_for_planets
    assert PlanetBody.MARS in sig_all.by_planet[PlanetBody.RAHU].agent_for_planets
    # Since Mars signifies H5 directly, Rahu combined_houses includes H5 via Mars agency!
    assert 5 in sig_all.by_planet[PlanetBody.RAHU].combined_houses
