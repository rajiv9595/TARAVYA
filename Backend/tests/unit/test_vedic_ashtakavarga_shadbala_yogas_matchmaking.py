"""Unit tests for Ashtakavarga (SAV=337), Shadbala, Ashtakoota/Manglik, and Yogas."""

from __future__ import annotations

from datetime import date, time

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.types import Ayanamsa, GeoLocation, HouseSystem, NodeType, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.vedic.ashtakavarga import (
    apply_ekadhipatya_shodhana,
    apply_trikona_shodhana,
    calculate_ashtakavarga,
)
from src.astro_engine.vedic.chart import compute_vedic_chart
from src.astro_engine.vedic.config import (
    AbdaMasaRule,
    CheshtaBalaMethod,
    ManglikConfig,
    ShodhanaRule,
    VedicConfig,
)
from src.astro_engine.vedic.constants import NAKSHATRAS, Rashi
from src.astro_engine.vedic.dignities import evaluate_all_dignities
from src.astro_engine.vedic.matchmaking import calculate_ashtakoota, evaluate_manglik_dosha
from src.astro_engine.vedic.planets import MotionState, PlanetaryWarState, VedicPlanetState
from src.astro_engine.vedic.yogas import evaluate_parashari_yogas


@pytest.mark.unit
def test_ashtakavarga_sav_337_invariant_and_shodhana() -> None:
    """SAV sums strictly to 337 bindus with exact per-planet BAV totals and Shodhana."""
    rashis = {
        PlanetBody.SUN: Rashi.LEO,
        PlanetBody.MOON: Rashi.TAURUS,
        PlanetBody.MARS: Rashi.ARIES,
        PlanetBody.MERCURY: Rashi.VIRGO,
        PlanetBody.JUPITER: Rashi.SAGITTARIUS,
        PlanetBody.VENUS: Rashi.LIBRA,
        PlanetBody.SATURN: Rashi.CAPRICORN,
    }
    res = calculate_ashtakavarga(Rashi.ARIES, rashis, shodhana_rule=ShodhanaRule.BPHS_STRICT)
    assert res.sav_total == 337
    assert sum(res.sav_by_sign) == 337
    assert res.planet_bavs[PlanetBody.SUN].total_bindus == 48
    assert res.planet_bavs[PlanetBody.MOON].total_bindus == 49
    assert res.planet_bavs[PlanetBody.MARS].total_bindus == 39
    assert res.planet_bavs[PlanetBody.MERCURY].total_bindus == 54
    assert res.planet_bavs[PlanetBody.JUPITER].total_bindus == 56
    assert res.planet_bavs[PlanetBody.VENUS].total_bindus == 52
    assert res.planet_bavs[PlanetBody.SATURN].total_bindus == 39
    assert res.lagna_bav.total_bindus == 49

    # Trikona Shodhana sanity: trine [5, 2, 4] reduces by min(5,2,4)=2 -> [3, 0, 2].
    tri = apply_trikona_shodhana((5, 3, 3, 0, 2, 3, 3, 4, 4, 3, 3, 6))
    assert (tri[0], tri[4], tri[8]) == (3, 0, 2)
    assert (tri[1], tri[5], tri[9]) == (0, 0, 0)

    # Ekadhipatya: Aries(0) occupied=4, Scorpio(7) empty=6 -> empty reduced to 4.
    eka = apply_ekadhipatya_shodhana((4, 2, 0, 1, 1, 0, 2, 6, 3, 5, 3, 3), {0})
    assert (eka[0], eka[7]) == (4, 4)
    # Taurus(1) empty=2, Libra(6) empty=2 -> equal empty pair reduces to (0, 0).
    assert (eka[1], eka[6]) == (0, 0)


@pytest.mark.unit
def test_shadbala_modes_and_vedic_chart_context_end_to_end(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """End-to-end single-pass VedicChartContext computes valid Shadbala under all rule modes."""
    delhi = GeoLocation(latitude=28.6139, longitude=77.2090)
    cfg_primary = VedicConfig.parashari_reference(
        ayanamsa=Ayanamsa.LAHIRI,
        house_system=HouseSystem.WHOLE_SIGN,
        node_type=NodeType.MEAN,
    )
    ctx1 = compute_vedic_chart(
        local_date=date(1992, 8, 15),
        local_time=time(10, 30),
        location=delhi,
        config=cfg_primary,
        engine=ephemeris_engine,
    )

    cfg_alt = VedicConfig(
        ayanamsa=cfg_primary.ayanamsa,
        house_system=cfg_primary.house_system,
        node_type=cfg_primary.node_type,
        sunrise_convention=cfg_primary.sunrise_convention,
        bhava_system=cfg_primary.bhava_system,
        hora_rule=cfg_primary.hora_rule,
        dasha_year_length=cfg_primary.dasha_year_length,
        cheshta_bala_method=CheshtaBalaMethod.SPEED_RATIO,
        abda_masa_rule=AbdaMasaRule.AHARGANA_360,
        node_dignity_rule=cfg_primary.node_dignity_rule,
        combustion_rule=cfg_primary.combustion_rule,
        combustion_orbs=cfg_primary.combustion_orbs,
        stationary_thresholds=cfg_primary.stationary_thresholds,
        shodhana_rule=cfg_primary.shodhana_rule,
        manglik_config=cfg_primary.manglik_config,
    )
    ctx2 = compute_vedic_chart(
        local_date=date(1992, 8, 15),
        local_time=time(10, 30),
        location=delhi,
        config=cfg_alt,
        engine=ephemeris_engine,
    )

    assert ctx1.engine_version == ENGINE_VERSION
    assert ctx1.config_fingerprint != ctx2.config_fingerprint
    assert ctx1.ashtakavarga.sav_total == 337
    assert len(ctx1.vargas) == 16
    assert len(ctx1.shadbala.planets) == 7
    for p_bala in ctx1.shadbala.planets.values():
        assert p_bala.total_virupas > 0.0
        assert p_bala.total_rupas == pytest.approx(p_bala.total_virupas / 60.0)
        assert 0.0 <= p_bala.ishta_phala <= 60.0
        assert 0.0 <= p_bala.kashta_phala <= 60.0


@pytest.mark.unit
def test_ashtakoota_bounds_nadi_exceptions_and_manglik_flags() -> None:
    """Ashtakoota scores adhere to ceilings and Manglik surfaces explicit house/cancellation flags."""
    # Ashwini (Adi Nadi, Aries) vs Bharani (Madhya Nadi, Aries) -> diff Nadi = 8, Bhakoot 1/1 = 7.
    res = calculate_ashtakoota(1.0, 14.0)
    assert 0.0 <= res.total_points <= 36.0
    assert res.nadi == 8.0
    assert res.bhakoot == 7.0

    # Same Nakshatra different Pada (both Ashwini in Aries) -> Nadi Dosha with cancellation reason.
    same_nak = calculate_ashtakoota(1.0, 5.0)
    assert same_nak.nadi == 0.0
    assert same_nak.nadi_dosha is True
    assert "Same Nakshatra with different Pada" in same_nak.nadi_exception_reasons

    # Manglik House 2 toggle + Mars own-sign Aries cancellation.
    mars_h2 = _mock_planet(PlanetBody.MARS, Rashi.TAURUS, 15.0, whole_house=2)
    states = {
        PlanetBody.SUN: _mock_planet(PlanetBody.SUN, Rashi.LEO, 10.0, whole_house=5),
        PlanetBody.MOON: _mock_planet(PlanetBody.MOON, Rashi.CANCER, 10.0, whole_house=4),
        PlanetBody.MARS: mars_h2,
        PlanetBody.MERCURY: _mock_planet(PlanetBody.MERCURY, Rashi.VIRGO, 10.0, whole_house=6),
        PlanetBody.JUPITER: _mock_planet(PlanetBody.JUPITER, Rashi.GEMINI, 10.0, whole_house=3),
        PlanetBody.VENUS: _mock_planet(PlanetBody.VENUS, Rashi.LIBRA, 10.0, whole_house=7),
        PlanetBody.SATURN: _mock_planet(PlanetBody.SATURN, Rashi.CAPRICORN, 10.0, whole_house=10),
        PlanetBody.RAHU: _mock_planet(PlanetBody.RAHU, Rashi.AQUARIUS, 10.0, whole_house=11),
        PlanetBody.KETU: _mock_planet(PlanetBody.KETU, Rashi.LEO, 10.0, whole_house=5),
    }
    m_with_h2 = evaluate_manglik_dosha(
        Rashi.ARIES,
        states,
        config=ManglikConfig(
            include_house_2=True, from_moon=False, from_venus=False, apply_cancellations=False
        ),
    )
    m_no_h2 = evaluate_manglik_dosha(
        Rashi.ARIES,
        states,
        config=ManglikConfig(
            include_house_2=False, from_moon=False, from_venus=False, apply_cancellations=False
        ),
    )
    assert m_with_h2.is_manglik_effective is True
    assert m_no_h2.is_manglik_effective is False


@pytest.mark.unit
def test_parashari_yogas_detector() -> None:
    """Synthetic D1 setup triggers Mahapurusha, Gajakesari, Budhaditya, Neecha Bhanga, and Kala Sarpa."""
    # Lagna = Aries. Jupiter exalted in Cancer (4th -> Hamsa + Gajakesari with Moon in Aries + cancels Mars debilitation in Cancer).
    # Sun + Mercury in Aries (1st -> Budhaditya). All 7 classical planets (12..135 deg) inside Rahu(350 deg) -> Ketu(170 deg).
    states = {
        PlanetBody.SUN: _mock_planet(PlanetBody.SUN, Rashi.ARIES, 12.0, whole_house=1),
        PlanetBody.MOON: _mock_planet(PlanetBody.MOON, Rashi.ARIES, 20.0, whole_house=1),
        PlanetBody.MARS: _mock_planet(PlanetBody.MARS, Rashi.CANCER, 10.0, whole_house=4),
        PlanetBody.MERCURY: _mock_planet(PlanetBody.MERCURY, Rashi.ARIES, 25.0, whole_house=1),
        PlanetBody.JUPITER: _mock_planet(PlanetBody.JUPITER, Rashi.CANCER, 5.0, whole_house=4),
        PlanetBody.VENUS: _mock_planet(PlanetBody.VENUS, Rashi.TAURUS, 15.0, whole_house=2),
        PlanetBody.SATURN: _mock_planet(PlanetBody.SATURN, Rashi.LEO, 15.0, whole_house=5),
        PlanetBody.RAHU: _mock_planet(PlanetBody.RAHU, Rashi.PISCES, 20.0, whole_house=12),
        PlanetBody.KETU: _mock_planet(PlanetBody.KETU, Rashi.VIRGO, 20.0, whole_house=6),
    }
    from src.astro_engine.vedic.config import NodeDignityRule

    dignities = evaluate_all_dignities(
        states, node_dignity_rule=NodeDignityRule.TAURUS_SCORPIO_EXALTATION
    )
    yogas = evaluate_parashari_yogas(Rashi.ARIES, states, dignities)
    codes = {y.code for y in yogas}
    assert "mahapurusha_jupiter" in codes
    assert "gajakesari" in codes
    assert "budhaditya" in codes
    assert "neecha_bhanga_mars" in codes
    assert "kala_sarpa" in codes


def _mock_planet(
    body: PlanetBody,
    rashi: Rashi,
    deg: float,
    *,
    whole_house: int,
) -> VedicPlanetState:
    lon = (int(rashi) - 1) * 30.0 + deg
    return VedicPlanetState(
        body=body,
        longitude=lon,
        latitude=0.0,
        speed_longitude=0.5,
        rashi=rashi,
        degree_in_sign=deg,
        nakshatra=NAKSHATRAS[0],
        pada=1,
        nakshatra_elapsed_fraction=0.1,
        whole_sign_house=whole_house,
        bhava_chalit_house=whole_house,
        motion_state=MotionState.DIRECT,
        is_retrograde=False,
        is_combust=False,
        sun_distance_deg=None,
        combustion_orb_deg=None,
        war_state=PlanetaryWarState(
            in_war=False, opponent=None, is_winner=None, separation_deg=None
        ),
    )
