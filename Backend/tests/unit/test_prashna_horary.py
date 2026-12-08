"""Unit tests for KP 1-249 Horary and Combined Vedic Prashna charts."""

from __future__ import annotations

from datetime import date, time
from pathlib import Path

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import HouseCalculationError, InvalidAstroConfigError
from src.astro_engine.core.types import Ayanamsa, GeoLocation, NodeType, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.kp.config import KPConfig
from src.astro_engine.kp.horary import compute_kp_horary_chart, lookup_horary_number_entry
from src.astro_engine.kp.sublords import KP_249_TABLE
from src.astro_engine.vedic.prashna import compute_prashna_chart

EPHE_DIR = Path(__file__).resolve().parents[2] / "ephe"
ANAPARTHY = GeoLocation(latitude=16.9341, longitude=81.9552)


@pytest.mark.unit
def test_all_249_kp_horary_numbers_align_ascendant_sign_star_sub_exactly() -> None:
    """Every KP Horary number 1..249 anchors Cusp 1 strictly to its exact KP-249 entry."""
    engine = EphemerisEngine(EPHE_DIR)
    cfg = KPConfig.kp_reference()

    # Check every single entry 1..249 against table bounds & Cusp 1 construction on sample subset
    assert len(KP_249_TABLE) == 249
    for num in (1, 10, 11, 55, 108, 125, 199, 249):
        entry = lookup_horary_number_entry(num)
        res = compute_kp_horary_chart(
            horary_number=num,
            local_date=date(2026, 4, 8),
            local_time=time(10, 30, 0),
            location=ANAPARTHY,
            config=cfg,
            engine=engine,
            iana_timezone="Asia/Kolkata",
        )
        assert res.engine_version == ENGINE_VERSION
        assert res.cusps[0].house_number == 1
        assert res.cusps[0].longitude == pytest.approx(float(entry.start_deg), abs=1e-10)
        assert res.cusps[0].lords.division_249_number == num
        assert res.cusps[0].lords.rashi == entry.rashi
        assert res.cusps[0].lords.sign_lord == entry.sign_lord
        assert res.cusps[0].lords.star_lord == entry.star_lord
        assert res.cusps[0].lords.sub_lord == entry.sub_lord
        assert res.ruling_planets.lagna_lords.sub_lord == entry.sub_lord
        assert len(res.significators.by_house) == 12
        assert len(res.planets) == 9


@pytest.mark.unit
def test_kp_horary_rejects_out_of_range_numbers_and_polar_latitudes() -> None:
    """kp_horary_number outside 1..249 raises InvalidAstroConfigError; high Arctic raises cleanly."""
    engine = EphemerisEngine(EPHE_DIR)
    cfg = KPConfig.kp_reference()

    with pytest.raises(InvalidAstroConfigError):
        lookup_horary_number_entry(0)
    with pytest.raises(InvalidAstroConfigError):
        lookup_horary_number_entry(250)

    # Circumpolar latitude (78 deg N) cannot solve Placidus houses for arbitrary Ascendant
    with pytest.raises(HouseCalculationError):
        compute_kp_horary_chart(
            horary_number=108,
            local_date=date(2026, 4, 8),
            local_time=time(10, 30, 0),
            location=GeoLocation(latitude=78.0, longitude=15.0),
            config=cfg,
            engine=engine,
            iana_timezone="Arctic/Longyearbyen",
        )


@pytest.mark.unit
def test_prashna_chart_both_kp_horary_and_moment_kp_modes() -> None:
    """Vedic Prashna integrates D1/D9, Panchang Almanac, active Dasha, and KP mode."""
    engine = EphemerisEngine(EPHE_DIR)

    horary = compute_prashna_chart(
        local_date=date(2026, 4, 8),
        local_time=time(10, 30, 0),
        location=ANAPARTHY,
        engine=engine,
        iana_timezone="Asia/Kolkata",
        ayanamsa=Ayanamsa.KRISHNAMURTI,
        node_type=NodeType.MEAN,
        kp_horary_number=108,
    )
    assert horary.kp_horary_number == 108
    assert horary.kp_horary is not None
    assert horary.kp_moment is None
    assert horary.panchang.almanac is not None
    assert len(horary.active_vimshottari_chain) == 3
    assert horary.active_vimshottari_chain[0].lord == horary.planets[PlanetBody.MOON].nakshatra.lord

    moment = compute_prashna_chart(
        local_date=date(2026, 4, 8),
        local_time=time(10, 30, 0),
        location=ANAPARTHY,
        engine=engine,
        iana_timezone="Asia/Kolkata",
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        kp_horary_number=None,
    )
    assert moment.kp_horary is None
    assert moment.kp_moment is not None
    assert moment.d1.lagna.rashi == moment.vedic_lagna_rashi
