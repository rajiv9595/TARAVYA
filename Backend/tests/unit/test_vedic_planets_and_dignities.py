"""Unit tests for Vedic planetary states, Bhava Chalit, combustion, war, and dignities."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.julian import datetime_utc_to_jd_ut
from src.astro_engine.core.types import Ayanamsa, GeoLocation, NodeType, PlanetBody, PlanetPosition
from src.astro_engine.vedic.config import (
    BhavaChalitSystem,
    CombustionOrbs,
    NodeDignityRule,
    StationarySpeedThresholds,
)
from src.astro_engine.vedic.constants import (
    Rashi,
    nakshatra_and_pada_from_longitude,
    rashi_from_longitude,
)
from src.astro_engine.vedic.dignities import (
    CompoundRelation,
    DignityLevel,
    TemporaryRelation,
    build_panchadha_maitri_matrix,
    compute_compound_relation,
    compute_temporary_relation,
    evaluate_planet_dignity,
)
from src.astro_engine.vedic.planets import (
    MotionState,
    _classify_motion,
    _compute_graha_yuddha,
    calculate_vedic_planets,
)


@pytest.mark.unit
def test_nakshatra_and_pada_exact_boundaries() -> None:
    """Nakshatra and Pada boundaries map cleanly without off-by-one float drift."""
    n1, p1, f1 = nakshatra_and_pada_from_longitude(0.0)
    assert (n1.number, n1.name, p1) == (1, "Ashwini", 1)
    assert f1 == pytest.approx(0.0)

    n1_end, p1_end, _ = nakshatra_and_pada_from_longitude(13.3333332)
    assert (n1_end.number, p1_end) == (1, 4)

    n2, p2, _ = nakshatra_and_pada_from_longitude(13.3333334)
    assert (n2.number, n2.name, p2) == (2, "Bharani", 1)

    n27, p27, _ = nakshatra_and_pada_from_longitude(359.999999)
    assert (n27.number, n27.name, p27) == (27, "Revati", 4)


@pytest.mark.unit
@pytest.mark.parametrize(
    "bhava_system",
    [
        BhavaChalitSystem.SRIPATI,
        BhavaChalitSystem.EQUAL_MIDPOINT,
        BhavaChalitSystem.PLACIDUS_CUSP_START,
    ],
)
def test_bhava_chalit_all_systems_produce_valid_houses(
    ephemeris_engine: EphemerisEngine,
    bhava_system: BhavaChalitSystem,
) -> None:
    """All 3 Bhava Chalit conventions assign valid houses 1..12 for all 9 planets."""
    jd = datetime_utc_to_jd_ut(datetime(1990, 5, 15, 6, 30, tzinfo=UTC))
    delhi = GeoLocation(latitude=28.6139, longitude=77.2090)

    lagna_lon, bounds, states = calculate_vedic_planets(
        jd,
        delhi,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        bhava_system=bhava_system,
        combustion_orbs=CombustionOrbs(),
        stationary_thresholds=StationarySpeedThresholds(),
        graha_yuddha_orb_deg=1.0,
        engine=ephemeris_engine,
    )
    assert len(bounds.madhyas) == 12
    assert rashi_from_longitude(lagna_lon) in tuple(Rashi)
    for state in states.values():
        assert 1 <= state.whole_sign_house <= 12
        assert 1 <= state.bhava_chalit_house <= 12


@pytest.mark.unit
def test_combustion_direct_vs_retrograde_orbs() -> None:
    """Venus/Mercury use narrower combustion orbs when retrograde."""
    orbs = CombustionOrbs()
    assert orbs.orb_for(PlanetBody.VENUS, is_retrograde=False) == 10.0
    assert orbs.orb_for(PlanetBody.VENUS, is_retrograde=True) == 8.0
    assert orbs.orb_for(PlanetBody.MERCURY, is_retrograde=False) == 14.0
    assert orbs.orb_for(PlanetBody.MERCURY, is_retrograde=True) == 12.0
    assert orbs.orb_for(PlanetBody.RAHU, is_retrograde=True) is None
    assert orbs.orb_for(PlanetBody.SUN, is_retrograde=False) is None


@pytest.mark.unit
def test_graha_yuddha_northern_latitude_wins() -> None:
    """When two Tara Grahas are within 1 degree, northernmost latitude wins."""
    positions = {
        PlanetBody.MARS: PlanetPosition(
            PlanetBody.MARS, 120.2, 1.5, 1.0, 0.5, 0.0, 0.0, False, Ayanamsa.LAHIRI
        ),
        PlanetBody.VENUS: PlanetPosition(
            PlanetBody.VENUS, 120.7, -0.4, 0.8, 1.1, 0.0, 0.0, False, Ayanamsa.LAHIRI
        ),
        PlanetBody.MERCURY: PlanetPosition(
            PlanetBody.MERCURY, 150.0, 0.0, 1.0, 1.2, 0.0, 0.0, False, Ayanamsa.LAHIRI
        ),
        PlanetBody.JUPITER: PlanetPosition(
            PlanetBody.JUPITER, 200.0, 0.2, 5.0, 0.1, 0.0, 0.0, False, Ayanamsa.LAHIRI
        ),
        PlanetBody.SATURN: PlanetPosition(
            PlanetBody.SATURN, 250.0, -1.0, 9.0, 0.05, 0.0, 0.0, False, Ayanamsa.LAHIRI
        ),
    }
    wars = _compute_graha_yuddha(positions, orb_deg=1.0)
    assert wars[PlanetBody.MARS].in_war is True
    assert wars[PlanetBody.MARS].opponent == PlanetBody.VENUS
    assert wars[PlanetBody.MARS].is_winner is True
    assert wars[PlanetBody.VENUS].in_war is True
    assert wars[PlanetBody.VENUS].is_winner is False
    assert wars[PlanetBody.JUPITER].in_war is False


@pytest.mark.unit
def test_dignities_moolatrikona_own_exaltation_and_panchadha_maitri() -> None:
    """Moon/Mercury sub-sign degree transitions, nodes, and Panchadha Maitri evaluate cleanly."""
    rashis = {
        PlanetBody.SUN: Rashi.ARIES,
        PlanetBody.MOON: Rashi.TAURUS,
        PlanetBody.MARS: Rashi.GEMINI,
        PlanetBody.MERCURY: Rashi.VIRGO,
        PlanetBody.JUPITER: Rashi.SAGITTARIUS,
        PlanetBody.VENUS: Rashi.LIBRA,
        PlanetBody.SATURN: Rashi.AQUARIUS,
        PlanetBody.RAHU: Rashi.TAURUS,
        PlanetBody.KETU: Rashi.SCORPIO,
    }
    moon_ex = evaluate_planet_dignity(
        PlanetBody.MOON,
        Rashi.TAURUS,
        2.5,
        rashis,
        node_dignity_rule=NodeDignityRule.TAURUS_SCORPIO_EXALTATION,
    )
    assert moon_ex.dignity == DignityLevel.EXALTED

    moon_mool = evaluate_planet_dignity(
        PlanetBody.MOON,
        Rashi.TAURUS,
        10.0,
        rashis,
        node_dignity_rule=NodeDignityRule.TAURUS_SCORPIO_EXALTATION,
    )
    assert moon_mool.dignity == DignityLevel.MOOLATRIKONA

    merc_ex = evaluate_planet_dignity(
        PlanetBody.MERCURY,
        Rashi.VIRGO,
        12.0,
        rashis,
        node_dignity_rule=NodeDignityRule.TAURUS_SCORPIO_EXALTATION,
    )
    merc_mool = evaluate_planet_dignity(
        PlanetBody.MERCURY,
        Rashi.VIRGO,
        18.0,
        rashis,
        node_dignity_rule=NodeDignityRule.TAURUS_SCORPIO_EXALTATION,
    )
    merc_own = evaluate_planet_dignity(
        PlanetBody.MERCURY,
        Rashi.VIRGO,
        24.0,
        rashis,
        node_dignity_rule=NodeDignityRule.TAURUS_SCORPIO_EXALTATION,
    )
    assert (merc_ex.dignity, merc_mool.dignity, merc_own.dignity) == (
        DignityLevel.EXALTED,
        DignityLevel.MOOLATRIKONA,
        DignityLevel.OWN_SIGN,
    )

    rahu_ts = evaluate_planet_dignity(
        PlanetBody.RAHU,
        Rashi.TAURUS,
        10.0,
        rashis,
        node_dignity_rule=NodeDignityRule.TAURUS_SCORPIO_EXALTATION,
    )
    rahu_none = evaluate_planet_dignity(
        PlanetBody.RAHU,
        Rashi.TAURUS,
        10.0,
        rashis,
        node_dignity_rule=NodeDignityRule.NONE,
    )
    assert rahu_ts.dignity == DignityLevel.EXALTED
    assert rahu_none.dignity == DignityLevel.UNASSIGNED

    # Panchadha Maitri: Sun (Aries) -> Mars (Gemini, 3rd from Aries = Temporary Friend) + Natural Friend = Adhi Mitra
    assert compute_temporary_relation(Rashi.ARIES, Rashi.GEMINI) == TemporaryRelation.FRIEND
    assert (
        compute_compound_relation(PlanetBody.SUN, PlanetBody.MARS, rashis)
        == CompoundRelation.ADHI_MITRA
    )
    matrix = build_panchadha_maitri_matrix(rashis)
    assert len(matrix) == 7
    assert matrix[PlanetBody.SUN][PlanetBody.SATURN] == CompoundRelation.SAMA

    thresholds = StationarySpeedThresholds()
    sat_stat = PlanetPosition(
        PlanetBody.SATURN, 310.0, 0.0, 9.0, 0.005, 0.0, 0.0, False, Ayanamsa.LAHIRI
    )
    sat_retro = PlanetPosition(
        PlanetBody.SATURN, 310.0, 0.0, 9.0, -0.05, 0.0, 0.0, True, Ayanamsa.LAHIRI
    )
    sat_dir = PlanetPosition(
        PlanetBody.SATURN, 310.0, 0.0, 9.0, 0.06, 0.0, 0.0, False, Ayanamsa.LAHIRI
    )
    assert _classify_motion(sat_stat, thresholds) == MotionState.STATIONARY
    assert _classify_motion(sat_retro, thresholds) == MotionState.RETROGRADE
    assert _classify_motion(sat_dir, thresholds) == MotionState.DIRECT
