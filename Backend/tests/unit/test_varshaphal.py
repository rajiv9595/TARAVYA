"""Unit tests for Tajika Varshaphal (Solar Return, Muntha, Varsheshwar, Mudda, Yogas, Sahams)."""

from __future__ import annotations

from datetime import date, time
from pathlib import Path

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.types import Ayanamsa, GeoLocation, NodeType, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.vedic.chart import compute_vedic_chart
from src.astro_engine.vedic.config import VedicConfig
from src.astro_engine.vedic.constants import Rashi, circular_distance_deg, whole_sign_house
from src.astro_engine.vedic.varshaphal import compute_varshaphal

EPHE_DIR = Path(__file__).resolve().parents[2] / "ephe"
ANAPARTHY = GeoLocation(latitude=16.9341, longitude=81.9552)


@pytest.mark.unit
def test_varshaphal_solar_return_sub_second_precision_and_muntha() -> None:
    """Solar Return sidereal Sun must match natal Sun within 0.001 deg (~< 1s time error)."""
    engine = EphemerisEngine(EPHE_DIR)
    natal = compute_vedic_chart(
        local_date=date(2005, 8, 17),
        local_time=time(0, 2, 0),
        location=ANAPARTHY,
        config=VedicConfig.parashari_reference(),
        engine=engine,
        iana_timezone="Asia/Kolkata",
    )

    res = compute_varshaphal(
        natal_chart=natal,
        varsha_year=2026,
        engine=engine,
    )

    assert res.engine_version == ENGINE_VERSION
    assert res.completed_years == 21
    assert res.solar_return_utc.year == 2026
    assert res.solar_return_utc.month == 8

    # Sun at solar return matches natal Sun within 0.5 arcseconds (< 0.02s solar motion)
    delta_sun_deg = circular_distance_deg(
        res.planets[PlanetBody.SUN].longitude, res.natal_sun_longitude
    )
    assert delta_sun_deg * 3600.0 < 0.05

    # Natal Taurus Lagna (2) + 21 years -> (2 - 1 + 21) % 12 + 1 = 11 (Aquarius)
    assert natal.lagna_rashi == Rashi.TAURUS
    assert res.muntha_rashi == Rashi.AQUARIUS
    assert res.muntha_house_from_varsha_lagna == whole_sign_house(
        Rashi.AQUARIUS, res.varsha_lagna_rashi
    )
    assert res.panchadhikari.muntha_lord == PlanetBody.SATURN
    assert res.panchadhikari.birth_lagna_lord == PlanetBody.VENUS
    assert res.panchadhikari.varsheshwar in (
        res.panchadhikari.muntha_lord,
        res.panchadhikari.birth_lagna_lord,
        res.panchadhikari.varsha_lagna_lord,
        res.panchadhikari.tri_rashi_pati,
        res.panchadhikari.din_ratri_pati,
    )
    assert 0.0 < res.panchadhikari.varsheshwar_biswas <= 20.0
    assert "Selected " in res.panchadhikari.selection_reason


@pytest.mark.unit
def test_mudda_dasha_closes_exact_solar_year_and_sahams_valid() -> None:
    """Mudda Dasha durations sum exactly to next_solar_return - solar_return without gaps."""
    engine = EphemerisEngine(EPHE_DIR)
    natal = compute_vedic_chart(
        local_date=date(2005, 8, 17),
        local_time=time(0, 2, 0),
        location=ANAPARTHY,
        config=VedicConfig.parashari_reference(),
        engine=engine,
        iana_timezone="Asia/Kolkata",
    )

    res = compute_varshaphal(
        natal_chart=natal,
        varsha_year=2027,
        varsha_location=GeoLocation(latitude=17.385, longitude=78.4867),
        varsha_iana_timezone="Asia/Kolkata",
        engine=engine,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
    )

    assert len(res.mudda_dasha) in (9, 10)
    assert res.mudda_dasha[0].start_jd_ut == pytest.approx(res.solar_return_jd_ut, abs=1e-12)
    assert res.mudda_dasha[-1].end_jd_ut == pytest.approx(res.next_solar_return_jd_ut, abs=1e-12)
    for idx in range(len(res.mudda_dasha) - 1):
        assert res.mudda_dasha[idx].end_jd_ut == pytest.approx(
            res.mudda_dasha[idx + 1].start_jd_ut, abs=1e-12
        )

    total_days = sum(p.duration_days for p in res.mudda_dasha)
    assert total_days == pytest.approx(res.solar_year_duration_days, abs=1e-9)
    assert 365.0 < total_days < 366.0

    saham_codes = {s.code for s in res.sahams}
    assert saham_codes == {"punya", "vivaha", "karma", "vidya", "rajya", "artha"}
    for s in res.sahams:
        assert 0.0 <= s.longitude < 360.0
        assert 0.0 <= s.degree_in_sign < 30.0


@pytest.mark.unit
def test_varshaphal_rejects_year_prior_to_birth() -> None:
    """Requesting a Varsha year prior to birth raises InvalidAstroConfigError."""
    engine = EphemerisEngine(EPHE_DIR)
    natal = compute_vedic_chart(
        local_date=date(2005, 8, 17),
        local_time=time(0, 2, 0),
        location=ANAPARTHY,
        config=VedicConfig.parashari_reference(),
        engine=engine,
        iana_timezone="Asia/Kolkata",
    )

    with pytest.raises(InvalidAstroConfigError):
        compute_varshaphal(natal_chart=natal, varsha_year=2004, engine=engine)
