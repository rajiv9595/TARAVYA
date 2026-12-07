"""Unit tests for Gochar Transits Engine: Vedha/Exemptions, Kakshya BAV, Sade Sati, Ingress & Stations."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.types import Ayanamsa, GeoLocation, NodeType, PlanetBody
from src.astro_engine.transits import (
    TransitEventType,
    compute_transit_events,
    compute_transit_snapshot,
)
from src.astro_engine.transits.constants import (
    GOCHAR_FAVORABLE_VEDHA,
    REVERSE_VEDHA_MAP,
    is_vedha_exempt,
    kakshya_from_degree_in_sign,
)
from src.astro_engine.transits.snapshot import evaluate_planet_gochar_vedha
from src.astro_engine.vedic.chart import compute_vedic_chart
from src.astro_engine.vedic.config import VedicConfig
from src.astro_engine.vedic.constants import CLASSICAL_SEVEN_PLANETS, rashi_from_longitude

ANAPARTHY = GeoLocation(latitude=16.9341, longitude=81.9552)


@pytest.mark.unit
def test_vedha_exemptions_and_kakshya_slots_rules() -> None:
    """Verify Sun<->Saturn and Moon<->Mercury Vedha exemptions, Vipareeta pairs, and 3.75 deg Kakshyas."""
    assert is_vedha_exempt(PlanetBody.SUN, PlanetBody.SATURN) is True
    assert is_vedha_exempt(PlanetBody.SATURN, PlanetBody.SUN) is True
    assert is_vedha_exempt(PlanetBody.MOON, PlanetBody.MERCURY) is True
    assert is_vedha_exempt(PlanetBody.MERCURY, PlanetBody.MOON) is True
    assert is_vedha_exempt(PlanetBody.MARS, PlanetBody.SATURN) is False

    # Reverse Vipareeta map for Saturn (favorable 3,6,11 <-> vedha 12,9,5).
    assert REVERSE_VEDHA_MAP[PlanetBody.SATURN][12] == (3,)
    assert GOCHAR_FAVORABLE_VEDHA[PlanetBody.RAHU] == {3: 12, 6: 9, 11: 5}
    assert GOCHAR_FAVORABLE_VEDHA[PlanetBody.KETU] == {3: 12, 6: 9, 11: 5}

    assert kakshya_from_degree_in_sign(0.0) == (1, "saturn")
    assert kakshya_from_degree_in_sign(3.74) == (1, "saturn")
    assert kakshya_from_degree_in_sign(3.75) == (2, "jupiter")
    assert kakshya_from_degree_in_sign(29.99) == (8, "lagna")

    # Direct Vedha obstruction vs exemptions vs Vipareeta Vedha.
    # 1) Sun in H3 (fav, Vedha H9), Saturn in H9 (exempt) -> NOT obstructed.
    fav, vh, obs, vip, net = evaluate_planet_gochar_vedha(
        PlanetBody.SUN,
        {PlanetBody.SUN: 3, PlanetBody.SATURN: 9},
    )
    assert fav is True and vh == 9 and obs == () and vip == () and net is True

    # 2) Sun in H3, Mars in H9 (non-exempt) -> obstructed -> net_fav False.
    fav2, _vh2, obs2, _vip2, net2 = evaluate_planet_gochar_vedha(
        PlanetBody.SUN,
        {PlanetBody.SUN: 3, PlanetBody.MARS: 9},
    )
    assert fav2 is True and obs2 == (PlanetBody.MARS,) and net2 is False

    # 3) Moon in H1 (fav, Vedha H5), Mercury in H5 (exempt) -> NOT obstructed.
    fav3, _vh3, obs3, _vip3, net3 = evaluate_planet_gochar_vedha(
        PlanetBody.MOON,
        {PlanetBody.MOON: 1, PlanetBody.MERCURY: 5},
    )
    assert fav3 is True and obs3 == () and net3 is True

    # 4) Vipareeta Vedha: Saturn in unfavorable H12 (counter to fav H3), Jupiter in H3 -> net_fav True.
    fav4, _vh4, _obs4, vip4, net4 = evaluate_planet_gochar_vedha(
        PlanetBody.SATURN,
        {PlanetBody.SATURN: 12, PlanetBody.JUPITER: 3},
    )
    assert fav4 is False and vip4 == (PlanetBody.JUPITER,) and net4 is True


@pytest.mark.unit
def test_transit_snapshot_bav_kakshya_vedha_aspects_and_exemption_on_real_dates(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Verify live Gochar snapshot BAV/SAV/Kakshya bindus, Vedha exemptions, and Vedic/Western aspects."""
    cfg = VedicConfig.parashari_reference(ayanamsa=Ayanamsa.LAHIRI, node_type=NodeType.MEAN)
    natal = compute_vedic_chart(
        local_date=date(2005, 8, 17),
        local_time=time(0, 2),
        location=ANAPARTHY,
        config=cfg,
        engine=ephemeris_engine,
        iana_timezone="Asia/Kolkata",
    )

    transit_dt = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    snap = compute_transit_snapshot(
        natal_chart=natal,
        transit_utc=transit_dt,
        transit_location=ANAPARTHY,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        engine=ephemeris_engine,
        include_western_aspects=True,
    )

    assert snap.natal_moon_rashi == natal.planets[PlanetBody.MOON].rashi
    assert snap.natal_lagna_rashi == natal.lagna_rashi
    assert len(snap.planets) == 9

    for body in CLASSICAL_SEVEN_PLANETS:
        assess = snap.planets[body]
        sign_idx = int(assess.rashi) - 1
        expected_bav = natal.ashtakavarga.planet_bavs[body]
        assert assess.natal_bav_bindus == expected_bav.bindus_by_sign[sign_idx]
        assert assess.kakshya_bindu == bool(expected_bav.matrix_8x12[assess.kakshya_lord][sign_idx])
        assert assess.natal_sav_bindus == natal.ashtakavarga.sav_by_sign[sign_idx]

    for node in (PlanetBody.RAHU, PlanetBody.KETU):
        assert snap.planets[node].natal_bav_bindus is None
        assert snap.planets[node].kakshya_bindu is None

    # Confirm Western cross-aspects enforce default tight orbs and non-empty Vedic aspects.
    assert len(snap.vedic_aspects) >= 9
    for wasp in snap.western_aspects:
        assert wasp.body_a.startswith("transit_")
        assert wasp.body_b.startswith("natal_")
        assert wasp.orb_deg <= 3.0

    # Specifically verify 2026-10-01 where Transiting Sun sits in Virgo (H10 from Sagittarius Moon, Vedha=H4 Pisces)
    # and Transiting Saturn sits in Pisces (H4) -> Sun<->Saturn Vedha exemption applies!
    snap_exempt = compute_transit_snapshot(
        natal_chart=natal,
        transit_utc=datetime(2026, 10, 1, 12, 0, tzinfo=UTC),
        transit_location=ANAPARTHY,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        engine=ephemeris_engine,
        include_western_aspects=False,
    )
    sun_a = snap_exempt.planets[PlanetBody.SUN]
    sat_a = snap_exempt.planets[PlanetBody.SATURN]
    assert sun_a.house_from_natal_moon == 10
    assert sun_a.vedha_house == 4
    assert sat_a.house_from_natal_moon == 4
    assert PlanetBody.SATURN not in sun_a.vedha_obstructed_by


@pytest.mark.unit
def test_sade_sati_dhaiya_tarabala_and_chandrabala(ephemeris_engine: EphemerisEngine) -> None:
    """Verify all Sade Sati phases, Kantaka/Ashtama Dhaiya, Tarabala & Ashtama Chandra."""
    cfg = VedicConfig.parashari_reference(ayanamsa=Ayanamsa.LAHIRI, node_type=NodeType.MEAN)
    # Natal Moon in Sagittarius (Chart 1: 2005-08-17 00:02 IST).
    natal = compute_vedic_chart(
        local_date=date(2005, 8, 17),
        local_time=time(0, 2),
        location=ANAPARTHY,
        config=cfg,
        engine=ephemeris_engine,
        iana_timezone="Asia/Kolkata",
    )

    # Saturn in Scorpio (H12 from Sagittarius -> rising_12th Sade Sati): 2015-06-15.
    s_rise = compute_transit_snapshot(
        natal_chart=natal,
        transit_utc=datetime(2015, 6, 15, 12, 0, tzinfo=UTC),
        transit_location=ANAPARTHY,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        engine=ephemeris_engine,
        include_western_aspects=False,
    )
    assert s_rise.sade_sati.is_active is True
    assert s_rise.sade_sati.phase == "rising_12th"
    assert s_rise.dhaiya.is_active is False

    # Saturn in Sagittarius (H1 -> peak_1st): 2018-06-15.
    s_peak = compute_transit_snapshot(
        natal_chart=natal,
        transit_utc=datetime(2018, 6, 15, 12, 0, tzinfo=UTC),
        transit_location=ANAPARTHY,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        engine=ephemeris_engine,
        include_western_aspects=False,
    )
    assert s_peak.sade_sati.phase == "peak_1st"

    # Saturn in Capricorn (H2 -> setting_2nd): 2021-06-15.
    s_set = compute_transit_snapshot(
        natal_chart=natal,
        transit_utc=datetime(2021, 6, 15, 12, 0, tzinfo=UTC),
        transit_location=ANAPARTHY,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        engine=ephemeris_engine,
        include_western_aspects=False,
    )
    assert s_set.sade_sati.phase == "setting_2nd"

    # Saturn in Pisces (H4 from Sagittarius -> Kantaka Dhaiya): 2026-06-15.
    s_kantaka = compute_transit_snapshot(
        natal_chart=natal,
        transit_utc=datetime(2026, 6, 15, 12, 0, tzinfo=UTC),
        transit_location=ANAPARTHY,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        engine=ephemeris_engine,
        include_western_aspects=False,
    )
    assert s_kantaka.sade_sati.is_active is False
    assert s_kantaka.dhaiya.is_active is True
    assert s_kantaka.dhaiya.dhaiya_type == "kantaka_4th"

    # Saturn in Cancer (H8 from Sagittarius -> Ashtama Dhaiya): 2006-06-15.
    s_ashtama = compute_transit_snapshot(
        natal_chart=natal,
        transit_utc=datetime(2006, 6, 15, 12, 0, tzinfo=UTC),
        transit_location=ANAPARTHY,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        engine=ephemeris_engine,
        include_western_aspects=False,
    )
    assert s_ashtama.dhaiya.is_active is True
    assert s_ashtama.dhaiya.dhaiya_type == "ashtama_8th"

    # Across a 28-day lunar month, Moon hits house 8 from Natal Moon -> Ashtama Chandra.
    ashtama_hits = 0
    for d in range(28):
        snap = compute_transit_snapshot(
            natal_chart=natal,
            transit_utc=datetime(2026, 5, 1, 12, 0, tzinfo=UTC) + timedelta(days=d),
            transit_location=ANAPARTHY,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
            engine=ephemeris_engine,
            include_western_aspects=False,
        )
        assert 1 <= snap.tarabala.tara_number <= 9
        if snap.chandrabala.is_ashtama_chandra:
            assert snap.chandrabala.house_from_natal_moon == 8
            assert snap.chandrabala.is_favorable is False
            ashtama_hits += 1
    assert ashtama_hits >= 2


@pytest.mark.unit
def test_transit_events_jupiter_retrograde_triple_crossing_and_moon_precision(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Jupiter 2025-10..2026-07 captures direct->retro->direct Gemini/Cancer loop & <1s accuracy."""
    res = compute_transit_events(
        start_utc=datetime(2025, 10, 1, 0, 0, tzinfo=UTC),
        end_utc=datetime(2026, 7, 1, 0, 0, tzinfo=UTC),
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        engine=ephemeris_engine,
        bodies=(PlanetBody.JUPITER,),
    )

    rashi_evs = [e for e in res.events if e.event_type == TransitEventType.RASHI_INGRESS]
    stations = [
        e
        for e in res.events
        if e.event_type in (TransitEventType.STATION_RETROGRADE, TransitEventType.STATION_DIRECT)
    ]

    # Jupiter moves Gemini -> Cancer (direct), stations Rx in Cancer, crosses Cancer -> Gemini (Rx),
    # stations Direct in Gemini, crosses Gemini -> Cancer (direct).
    assert len(rashi_evs) == 3
    assert [
        (e.from_sign.name, e.to_sign.name, e.is_retrograde_crossing)
        for e in rashi_evs
        if e.from_sign and e.to_sign
    ] == [
        ("GEMINI", "CANCER", False),
        ("CANCER", "GEMINI", True),
        ("GEMINI", "CANCER", False),
    ]
    assert [e.event_type for e in stations] == [
        TransitEventType.STATION_RETROGRADE,
        TransitEventType.STATION_DIRECT,
    ]

    # Check chronological sort & +-1 second sign flip across every Rashi ingress.
    jds = [e.event_jd_ut for e in res.events]
    assert jds == sorted(jds)

    one_sec = 1.0 / 86400.0
    for ev in rashi_evs:
        before = ephemeris_engine.calculate_planet_position(
            ev.event_jd_ut - one_sec,
            PlanetBody.JUPITER,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
        )
        after = ephemeris_engine.calculate_planet_position(
            ev.event_jd_ut + one_sec,
            PlanetBody.JUPITER,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
        )
        assert rashi_from_longitude(before.longitude) == ev.from_sign
        assert rashi_from_longitude(after.longitude) == ev.to_sign

    for st in stations:
        s_before = ephemeris_engine.calculate_planet_position(
            st.event_jd_ut - (60.0 * one_sec),
            PlanetBody.JUPITER,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
        ).speed_longitude
        s_after = ephemeris_engine.calculate_planet_position(
            st.event_jd_ut + (60.0 * one_sec),
            PlanetBody.JUPITER,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
        ).speed_longitude
        assert s_before * s_after < 0.0

    # Fast Moon 30-day scan + validation of span > 730 days.
    moon_res = compute_transit_events(
        start_utc=datetime(2026, 3, 1, 0, 0, tzinfo=UTC),
        end_utc=datetime(2026, 3, 31, 0, 0, tzinfo=UTC),
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
        engine=ephemeris_engine,
        bodies=(PlanetBody.MOON,),
    )
    assert len([e for e in moon_res.events if e.event_type == TransitEventType.RASHI_INGRESS]) >= 12
    assert (
        len([e for e in moon_res.events if e.event_type == TransitEventType.NAKSHATRA_INGRESS])
        >= 27
    )
    assert not any(
        e.event_type in (TransitEventType.STATION_RETROGRADE, TransitEventType.STATION_DIRECT)
        for e in moon_res.events
    )

    with pytest.raises(InvalidAstroConfigError, match="730 days"):
        compute_transit_events(
            start_utc=datetime(2024, 1, 1, 0, 0, tzinfo=UTC),
            end_utc=datetime(2026, 1, 5, 0, 0, tzinfo=UTC),
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
            engine=ephemeris_engine,
        )
