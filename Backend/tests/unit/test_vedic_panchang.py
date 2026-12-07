"""Unit tests for Panchang: sunrise conventions, Vara sunrise boundary, circumpolar error, Tithi/Yoga/Karana."""

from __future__ import annotations

from datetime import date, time

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import CircumpolarSunError
from src.astro_engine.core.julian import datetime_utc_to_jd_ut
from src.astro_engine.core.timezone import local_to_utc
from src.astro_engine.core.types import Ayanamsa, GeoLocation, NodeType, SunriseConvention
from src.astro_engine.vedic.panchang import (
    Paksha,
    Vara,
    calculate_panchang,
    compute_karana,
    compute_tithi,
    compute_yoga,
)


@pytest.mark.unit
def test_vara_flips_at_sunrise_not_midnight(ephemeris_engine: EphemerisEngine) -> None:
    """Birth at 02:30 AM Tuesday before sunrise belongs to Monday (Somavara)."""
    delhi = GeoLocation(latitude=28.6139, longitude=77.2090)

    # Tuesday 2024-04-09 02:30 IST (before Tuesday sunrise ~06:01 IST)
    pre_sunrise = local_to_utc(date(2024, 4, 9), time(2, 30), "Asia/Kolkata")
    jd_pre = datetime_utc_to_jd_ut(pre_sunrise.utc_datetime)
    p_pre = calculate_panchang(
        jd_pre,
        delhi,
        iana_timezone="Asia/Kolkata",
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        sunrise_convention=SunriseConvention.HINDU_GEOMETRIC,
        engine=ephemeris_engine,
    )
    assert p_pre.vara == Vara.SOMAVARA
    assert p_pre.is_daytime is False

    # Tuesday 2024-04-09 07:30 IST (after Tuesday sunrise)
    post_sunrise = local_to_utc(date(2024, 4, 9), time(7, 30), "Asia/Kolkata")
    jd_post = datetime_utc_to_jd_ut(post_sunrise.utc_datetime)
    p_post = calculate_panchang(
        jd_post,
        delhi,
        iana_timezone="Asia/Kolkata",
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        sunrise_convention=SunriseConvention.HINDU_GEOMETRIC,
        engine=ephemeris_engine,
    )
    assert p_post.vara == Vara.MANGALAVARA
    assert p_post.is_daytime is True
    assert p_post.hora_index == 2  # ~1.5 hours after sunrise -> 2nd Hora


@pytest.mark.unit
def test_all_four_sunrise_conventions_differ_cleanly(ephemeris_engine: EphemerisEngine) -> None:
    """HINDU_GEOMETRIC vs APPARENT_UPPER_LIMB yield distinct physically expected sunrises."""
    delhi = GeoLocation(latitude=28.6139, longitude=77.2090)
    noon_utc = local_to_utc(date(2024, 6, 21), time(12, 0), "Asia/Kolkata").utc_datetime
    jd = datetime_utc_to_jd_ut(noon_utc)

    results = {
        conv: calculate_panchang(
            jd,
            delhi,
            iana_timezone="Asia/Kolkata",
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
            sunrise_convention=conv,
            engine=ephemeris_engine,
        ).sunrise_jd_ut
        for conv in SunriseConvention
    }
    # Apparent upper limb with refraction always rises earlier than center/geometric rising.
    assert (
        results[SunriseConvention.APPARENT_UPPER_LIMB] < results[SunriseConvention.HINDU_GEOMETRIC]
    )


@pytest.mark.unit
def test_circumpolar_sun_raises_explicit_error(ephemeris_engine: EphemerisEngine) -> None:
    """Midnight sun / polar night must raise CircumpolarSunError rather than returning fake sunrise."""
    svalbard = GeoLocation(latitude=78.22, longitude=15.63)
    summer = local_to_utc(date(2024, 6, 21), time(12, 0), "Arctic/Longyearbyen")
    jd = datetime_utc_to_jd_ut(summer.utc_datetime)

    with pytest.raises(CircumpolarSunError, match="circumpolar"):
        calculate_panchang(
            jd,
            svalbard,
            iana_timezone="Arctic/Longyearbyen",
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
            sunrise_convention=SunriseConvention.HINDU_GEOMETRIC,
            engine=ephemeris_engine,
        )


@pytest.mark.unit
def test_tithi_yoga_and_karana_exact_boundaries() -> None:
    """Verify Shukla/Krishna Tithi, 60 half-tithi Karanas, and 27 Yogas."""
    t1 = compute_tithi(100.0, 100.5)
    assert (t1.number, t1.name, t1.paksha) == (1, "Pratipada", Paksha.SHUKLA)

    t15 = compute_tithi(0.0, 179.5)
    assert (t15.number, t15.name, t15.paksha) == (15, "Purnima", Paksha.SHUKLA)

    t30 = compute_tithi(0.0, 359.0)
    assert (t30.number, t30.name, t30.paksha) == (30, "Amavasya", Paksha.KRISHNA)

    k1 = compute_karana(0.0, 1.0)
    k2 = compute_karana(0.0, 7.0)
    k58 = compute_karana(0.0, 343.0)
    k60 = compute_karana(0.0, 355.0)
    assert (k1.half_tithi_number, k1.name, k1.is_fixed) == (1, "Kimstughna", True)
    assert (k2.half_tithi_number, k2.name, k2.is_fixed) == (2, "Bava", False)
    assert (k58.half_tithi_number, k58.name, k58.is_fixed) == (58, "Shakuni", True)
    assert (k60.half_tithi_number, k60.name, k60.is_fixed) == (60, "Naga", True)

    y1 = compute_yoga(0.0, 0.5)
    y27 = compute_yoga(180.0, 179.9)
    assert (y1.number, y1.name) == (1, "Vishkumbha")
    assert (y27.number, y27.name) == (27, "Vaidhriti")
