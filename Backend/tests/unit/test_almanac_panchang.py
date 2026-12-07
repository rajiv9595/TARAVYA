"""Unit tests for Complete Panchang Almanac: limb root-finding, Muhurtas, Choghadiya, Horas, Masa."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.julian import datetime_utc_to_jd_ut
from src.astro_engine.core.timezone import local_to_utc
from src.astro_engine.core.types import (
    Ayanamsa,
    GeoLocation,
    NodeType,
    PlanetBody,
    SunriseConvention,
)
from src.astro_engine.vedic.constants import nakshatra_and_pada_from_longitude
from src.astro_engine.vedic.panchang import (
    Vara,
    calculate_panchang,
    compute_karana,
    compute_tithi,
    compute_yoga,
)


@pytest.mark.unit
def test_almanac_root_finding_sub_second_limb_boundaries(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Limb start/end timestamps must switch exact Tithi, Nakshatra, Yoga, Karana within +-1s."""
    loc = GeoLocation(latitude=16.9341, longitude=81.9552)
    moment = local_to_utc(date(2005, 8, 17), time(10, 0), "Asia/Kolkata").utc_datetime
    jd = datetime_utc_to_jd_ut(moment)

    p = calculate_panchang(
        jd,
        loc,
        iana_timezone="Asia/Kolkata",
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        sunrise_convention=SunriseConvention.HINDU_GEOMETRIC,
        engine=ephemeris_engine,
        include_almanac=True,
    )
    assert p.almanac is not None
    alm = p.almanac

    assert alm.tithi_window.index_number == p.tithi.number
    assert alm.nakshatra_window.index_number == p.nakshatra.number
    assert alm.yoga_window.index_number == p.yoga.number
    assert alm.karana_window.index_number == p.karana.half_tithi_number

    one_sec = 1.0 / 86400.0
    # Verify exact boundary transitions +-1 second around start and end for Tithi & Nakshatra.
    for span in (alm.tithi_window,):
        s_sun = ephemeris_engine.calculate_planet_position(
            span.start_jd_ut - one_sec,
            PlanetBody.SUN,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
        )
        s_moon = ephemeris_engine.calculate_planet_position(
            span.start_jd_ut - one_sec,
            PlanetBody.MOON,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
        )
        assert compute_tithi(s_sun.longitude, s_moon.longitude).number != span.index_number

        a_sun = ephemeris_engine.calculate_planet_position(
            span.start_jd_ut + one_sec,
            PlanetBody.SUN,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
        )
        a_moon = ephemeris_engine.calculate_planet_position(
            span.start_jd_ut + one_sec,
            PlanetBody.MOON,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
        )
        assert compute_tithi(a_sun.longitude, a_moon.longitude).number == span.index_number

        e_sun = ephemeris_engine.calculate_planet_position(
            span.end_jd_ut + one_sec,
            PlanetBody.SUN,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
        )
        e_moon = ephemeris_engine.calculate_planet_position(
            span.end_jd_ut + one_sec,
            PlanetBody.MOON,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
        )
        assert compute_tithi(e_sun.longitude, e_moon.longitude).number != span.index_number

    # Nakshatra boundary +-1s check.
    moon_before = ephemeris_engine.calculate_planet_position(
        alm.nakshatra_window.start_jd_ut - one_sec,
        PlanetBody.MOON,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
    )
    moon_after = ephemeris_engine.calculate_planet_position(
        alm.nakshatra_window.start_jd_ut + one_sec,
        PlanetBody.MOON,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
    )
    assert (
        nakshatra_and_pada_from_longitude(moon_before.longitude)[0].number
        != alm.nakshatra_window.index_number
    )
    assert (
        nakshatra_and_pada_from_longitude(moon_after.longitude)[0].number
        == alm.nakshatra_window.index_number
    )

    # Yoga & Karana just inside end vs just after end.
    y_sun_b = ephemeris_engine.calculate_planet_position(
        alm.yoga_window.end_jd_ut - one_sec,
        PlanetBody.SUN,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
    )
    y_moon_b = ephemeris_engine.calculate_planet_position(
        alm.yoga_window.end_jd_ut - one_sec,
        PlanetBody.MOON,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
    )
    y_sun_a = ephemeris_engine.calculate_planet_position(
        alm.yoga_window.end_jd_ut + one_sec,
        PlanetBody.SUN,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
    )
    y_moon_a = ephemeris_engine.calculate_planet_position(
        alm.yoga_window.end_jd_ut + one_sec,
        PlanetBody.MOON,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
    )
    assert (
        compute_yoga(y_sun_b.longitude, y_moon_b.longitude).number == alm.yoga_window.index_number
    )
    assert (
        compute_yoga(y_sun_a.longitude, y_moon_a.longitude).number != alm.yoga_window.index_number
    )

    k_sun_a = ephemeris_engine.calculate_planet_position(
        alm.karana_window.end_jd_ut + one_sec,
        PlanetBody.SUN,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
    )
    k_moon_a = ephemeris_engine.calculate_planet_position(
        alm.karana_window.end_jd_ut + one_sec,
        PlanetBody.MOON,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
    )
    assert (
        compute_karana(k_sun_a.longitude, k_moon_a.longitude).half_tithi_number
        != alm.karana_window.index_number
    )


@pytest.mark.unit
def test_almanac_weekday_kalams_durmuhurtam_brahma_pradosh_godhuli_choghadiya_horas(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Verify astronomical Dinamana/Ratrimana Kalams, Tuesday Night Durmuhurtam, Brahma & Choghadiya."""
    delhi = GeoLocation(latitude=28.6139, longitude=77.2090)

    # 2026-04-07 is Tuesday (Mangalavara); Shaka 1948 (after Chaitra Shukla 1) -> Parabhava!
    tue_utc = local_to_utc(date(2026, 4, 7), time(12, 0), "Asia/Kolkata").utc_datetime
    jd_tue = datetime_utc_to_jd_ut(tue_utc)
    p_tue = calculate_panchang(
        jd_tue,
        delhi,
        iana_timezone="Asia/Kolkata",
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        sunrise_convention=SunriseConvention.HINDU_GEOMETRIC,
        engine=ephemeris_engine,
        include_almanac=True,
    )
    assert p_tue.vara == Vara.MANGALAVARA
    assert p_tue.almanac is not None
    alm = p_tue.almanac

    # Exact segment counts and continuity.
    assert len(alm.choghadiyas) == 16
    assert len([c for c in alm.choghadiyas if c.period == "day"]) == 8
    assert len([c for c in alm.choghadiyas if c.period == "night"]) == 8
    assert alm.choghadiyas[0].name == "Rog"  # Tuesday sunrise starts Rog
    assert alm.choghadiyas[8].name == "Kaal"  # Tuesday night starts Kaal
    assert alm.choghadiyas[7].end_jd_ut == pytest.approx(p_tue.sunset_jd_ut)
    assert alm.choghadiyas[15].end_jd_ut == pytest.approx(p_tue.next_sunrise_jd_ut)

    assert len(alm.horas) == 24
    assert alm.horas[0].lord == PlanetBody.MARS
    assert alm.horas[1].lord == PlanetBody.SUN
    assert alm.horas[11].end_jd_ut == pytest.approx(p_tue.sunset_jd_ut)
    assert alm.horas[23].end_jd_ut == pytest.approx(p_tue.next_sunrise_jd_ut)

    # Tuesday Rahu/Yamaganda/Gulika segment indices (7th, 3rd, 5th of Dinamana/8).
    seg8 = (p_tue.sunset_jd_ut - p_tue.sunrise_jd_ut) / 8.0
    assert alm.rahu_kalam.start_jd_ut == pytest.approx(p_tue.sunrise_jd_ut + 6.0 * seg8)
    assert alm.yamagandam.start_jd_ut == pytest.approx(p_tue.sunrise_jd_ut + 2.0 * seg8)
    assert alm.gulika_kalam.start_jd_ut == pytest.approx(p_tue.sunrise_jd_ut + 4.0 * seg8)

    # Tuesday Durmuhurtam: Day 4 & Night 7.
    assert [(d.period, d.muhurta_index) for d in alm.durmuhurtam] == [("day", 4), ("night", 7)]
    assert alm.durmuhurtam[0].start_jd_ut < p_tue.sunset_jd_ut
    assert alm.durmuhurtam[1].start_jd_ut > p_tue.sunset_jd_ut

    # Brahma Muhurta lies strictly BEFORE active sunrise_jd_ut and uses previous night's length.
    assert alm.brahma_muhurta.end_jd_ut < p_tue.sunrise_jd_ut
    brahma_len_s = (alm.brahma_muhurta.end_jd_ut - alm.brahma_muhurta.start_jd_ut) * 86400.0
    assert 2200.0 < brahma_len_s < 3500.0

    # Pradosh Kalam = 3 nighttime muhurtas (ratrimana / 5); Godhuli centered on sunset (dinamana / 30 width).
    assert alm.pradosh_kalam.start_jd_ut == pytest.approx(p_tue.sunset_jd_ut)
    assert (alm.pradosh_kalam.end_jd_ut - alm.pradosh_kalam.start_jd_ut) * 86400.0 == pytest.approx(
        alm.ratrimana_seconds / 5.0
    )
    assert alm.godhuli_muhurta.start_jd_ut < p_tue.sunset_jd_ut < alm.godhuli_muhurta.end_jd_ut
    assert (
        alm.godhuli_muhurta.end_jd_ut - alm.godhuli_muhurta.start_jd_ut
    ) * 86400.0 == pytest.approx(alm.dinamana_seconds / 30.0)

    # Samvat 2026-04-07 -> Shaka 1948, Vikram 2083, South Chaitradi Samvatsara = Parabhava.
    assert alm.lunar_calendar.shaka_samvat == 1948
    assert alm.lunar_calendar.vikram_samvat == 2083
    assert alm.lunar_calendar.samvatsara == "Parabhava"
    assert alm.lunar_calendar.ayana == "Uttarayana"
    assert alm.abhijit_muhurta.is_avoided_on_wednesday is False

    # Next day (Wednesday 2026-04-08) sets Abhijit is_avoided_on_wednesday=True & Day 8 Durmuhurtam.
    wed_utc = local_to_utc(date(2026, 4, 8), time(12, 0), "Asia/Kolkata").utc_datetime
    p_wed = calculate_panchang(
        datetime_utc_to_jd_ut(wed_utc),
        delhi,
        iana_timezone="Asia/Kolkata",
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        sunrise_convention=SunriseConvention.HINDU_GEOMETRIC,
        engine=ephemeris_engine,
        include_almanac=True,
    )
    assert p_wed.vara == Vara.BUDHAVARA
    assert p_wed.almanac is not None
    assert p_wed.almanac.abhijit_muhurta.is_avoided_on_wednesday is True
    assert [(d.period, d.muhurta_index) for d in p_wed.almanac.durmuhurtam] == [("day", 8)]


@pytest.mark.unit
def test_moonrise_moonset_nullable_across_synodic_cycle_and_mula_varjyam(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Across a 30-day lunar month at least one day lacks moonrise/moonset cleanly (returns None)."""
    loc = GeoLocation(latitude=16.9341, longitude=81.9552)
    base = datetime(2026, 3, 1, 6, 30, tzinfo=UTC)
    none_rise_count = 0
    none_set_count = 0
    mula_varjyam_counts: list[int] = []

    for day_offset in range(30):
        jd = datetime_utc_to_jd_ut(base + timedelta(days=day_offset))
        res = calculate_panchang(
            jd,
            loc,
            iana_timezone="Asia/Kolkata",
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
            sunrise_convention=SunriseConvention.HINDU_GEOMETRIC,
            engine=ephemeris_engine,
            include_almanac=True,
        )
        assert res.almanac is not None
        if res.almanac.moonrise_utc is None:
            none_rise_count += 1
        if res.almanac.moonset_utc is None:
            none_set_count += 1
        mula_slots = [v for v in res.almanac.varjyam if v.nakshatra_number == 19]
        if mula_slots:
            mula_varjyam_counts.append(len(mula_slots))

    # Every 29.5d cycle has ~1 Vedic day with no moonrise and ~1 with no moonset.
    assert none_rise_count >= 1
    assert none_set_count >= 1
    assert any(cnt >= 1 for cnt in mula_varjyam_counts)
