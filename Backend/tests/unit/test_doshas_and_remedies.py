"""Unit tests for Dosha Detector, 64th Navamsha/22nd Drekkana, Special Points & Safe Remedies."""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from pathlib import Path

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.types import GeoLocation, PlanetBody
from src.astro_engine.vedic.chart import compute_vedic_chart
from src.astro_engine.vedic.config import HoraRule, VedicConfig
from src.astro_engine.vedic.constants import (
    CLASSICAL_SEVEN_PLANETS,
    SIGN_LORDS,
    Gana,
    Nadi,
    NakshatraMeta,
    Rashi,
)
from src.astro_engine.vedic.dignities import CompoundRelation, DignityLevel, PlanetDignity
from src.astro_engine.vedic.doshas import (
    KAAL_SARP_TYPES,
    evaluate_doshas_and_vulnerabilities,
    evaluate_doshas_for_chart,
)
from src.astro_engine.vedic.panchang import (
    KaranaInfo,
    Paksha,
    PanchangResult,
    TithiInfo,
    Vara,
    YogaInfo,
)
from src.astro_engine.vedic.planets import MotionState, PlanetaryWarState, VedicPlanetState
from src.astro_engine.vedic.remedies import (
    FunctionalNature,
    evaluate_functional_nature_and_remedies,
    evaluate_remedies_for_chart,
)
from src.astro_engine.vedic.vargas import VargaDivision, build_varga_chart

EPHE_DIR = Path(__file__).resolve().parents[2] / "ephe"
ANAPARTHY = GeoLocation(latitude=16.9341, longitude=81.9552)


def _mock_planet(
    body: PlanetBody,
    lon: float,
    lagna_rashi: Rashi,
    *,
    is_retro: bool = False,
    is_combust: bool = False,
) -> VedicPlanetState:
    rashi = Rashi(int(lon // 30.0) + 1)
    deg_in = lon % 30.0
    house = ((int(rashi) - int(lagna_rashi)) % 12) + 1
    return VedicPlanetState(
        body=body,
        longitude=lon,
        latitude=0.0,
        speed_longitude=-0.1 if is_retro else 0.5,
        rashi=rashi,
        degree_in_sign=deg_in,
        nakshatra=NakshatraMeta(1, "Ashwini", PlanetBody.KETU, Gana.DEVA, Nadi.ADI, "Horse", "M"),
        pada=1,
        nakshatra_elapsed_fraction=0.0,
        whole_sign_house=house,
        bhava_chalit_house=house,
        motion_state=MotionState.RETROGRADE if is_retro else MotionState.DIRECT,
        is_retrograde=is_retro,
        is_combust=is_combust,
        sun_distance_deg=None,
        combustion_orb_deg=None,
        war_state=PlanetaryWarState(False, None, None, None),
    )


def _mock_dignity(
    body: PlanetBody,
    rashi: Rashi,
    deg: float,
    *,
    is_exalted: bool = False,
    is_debilitated: bool = False,
    is_own: bool = False,
) -> PlanetDignity:
    dignity = (
        DignityLevel.EXALTED
        if is_exalted
        else (
            DignityLevel.DEBILITATED
            if is_debilitated
            else (DignityLevel.OWN_SIGN if is_own else DignityLevel.NEUTRAL)
        )
    )
    return PlanetDignity(
        body=body,
        rashi=rashi,
        degree_in_sign=deg,
        sign_lord=SIGN_LORDS[rashi],
        dignity=dignity,
        natural_relation=None,
        temporary_relation=None,
        compound_relation=CompoundRelation.SAMA,
        is_exalted=is_exalted,
        is_debilitated=is_debilitated,
        is_moolatrikona=False,
        is_own_sign=is_own,
    )


def _mock_panchang(paksha: Paksha = Paksha.KRISHNA, tithi_num: int = 2) -> PanchangResult:
    nak = NakshatraMeta(1, "Ashwini", PlanetBody.KETU, Gana.DEVA, Nadi.ADI, "Horse", "M")
    return PanchangResult(
        sunrise_jd_ut=2460000.0,
        sunset_jd_ut=2460000.5,
        next_sunrise_jd_ut=2460001.0,
        sunrise_utc=datetime(2026, 1, 1, 1, 0, tzinfo=UTC),
        sunset_utc=datetime(2026, 1, 1, 13, 0, tzinfo=UTC),
        is_daytime=True,
        vara=Vara.RAVIVARA,
        vara_lord=PlanetBody.SUN,
        hora_index=1,
        hora_lord=PlanetBody.SUN,
        tithi=TithiInfo(tithi_num, "Tithi", paksha, 50.0, 50.0),
        nakshatra=nak,
        nakshatra_pada=1,
        nakshatra_elapsed_percent=0.0,
        yoga=YogaInfo(1, "Vishkambha", 50.0, 50.0),
        karana=KaranaInfo(1, "Bava", False, 50.0),
    )


@pytest.mark.unit
def test_kaal_sarp_kemadruma_cancellation_and_shrapit_guru_chandal_rules() -> None:
    """Synthetic deterministic checks for Kaal Sarp hemming, Kemadruma Bhanga & non-Bhanga."""
    lagna = Rashi.ARIES
    # Rahu=45 Taurus (H2), Ketu=225 Scorpio (H8): all 7 lie inside [45..225] arc!
    # Moon=70 Gemini (H3) with empty 2nd (Cancer H4) and 12th (Taurus H2) -> unbroken Kemadruma!
    # Leo (H5) & Scorpio (H8) are non-Kendra from both Aries Lagna & Gemini Moon; Jupiter in Scorpio does not aspect Gemini.
    planets_unbroken = {
        PlanetBody.RAHU: _mock_planet(PlanetBody.RAHU, 45.0, lagna, is_retro=True),
        PlanetBody.KETU: _mock_planet(PlanetBody.KETU, 225.0, lagna, is_retro=True),
        PlanetBody.MOON: _mock_planet(PlanetBody.MOON, 70.0, lagna),
        PlanetBody.SUN: _mock_planet(PlanetBody.SUN, 130.0, lagna),
        PlanetBody.MARS: _mock_planet(PlanetBody.MARS, 135.0, lagna),
        PlanetBody.MERCURY: _mock_planet(PlanetBody.MERCURY, 140.0, lagna),
        PlanetBody.VENUS: _mock_planet(PlanetBody.VENUS, 145.0, lagna),
        PlanetBody.SATURN: _mock_planet(PlanetBody.SATURN, 148.0, lagna),
        PlanetBody.JUPITER: _mock_planet(PlanetBody.JUPITER, 220.0, lagna),
    }
    dig_unbroken = {
        b: _mock_dignity(b, planets_unbroken[b].rashi, planets_unbroken[b].degree_in_sign)
        for b in planets_unbroken
    }
    d9 = build_varga_chart(VargaDivision.D9, 10.0, planets_unbroken, hora_rule=HoraRule.PARASHARI)
    res_unbroken = evaluate_doshas_and_vulnerabilities(
        lagna_longitude=10.0,
        lagna_rashi=lagna,
        planet_states=planets_unbroken,
        dignities=dig_unbroken,
        d9_chart=d9,
        panchang=_mock_panchang(Paksha.KRISHNA, 2),
    )

    assert len(KAAL_SARP_TYPES) == 12
    assert res_unbroken.kaal_sarp.is_present is True
    assert res_unbroken.kaal_sarp.severity == "full"
    assert res_unbroken.kaal_sarp.dosha_type == "Kulika"  # Rahu in H2
    # Saturn (Leo H5) aspects Rahu (Taurus H2) via 10th Drishti -> partial Shrapit
    assert res_unbroken.shrapit.is_present is True
    assert res_unbroken.shrapit.severity == "partial"
    assert res_unbroken.guru_chandal.is_present is True
    assert res_unbroken.guru_chandal.dosha_type == "jupiter_ketu"
    assert res_unbroken.kemadruma.is_present is True
    assert res_unbroken.kemadruma.is_effective is True
    assert res_unbroken.kemadruma.severity == "full"

    # Kemadruma Kendra Bhanga: move Jupiter to Aries (H1 Kendra) while keeping 2nd/12th from Moon empty!
    planets_bhanga = dict(planets_unbroken)
    planets_bhanga[PlanetBody.JUPITER] = _mock_planet(PlanetBody.JUPITER, 15.0, lagna)
    res_bhanga = evaluate_doshas_and_vulnerabilities(
        lagna_longitude=10.0,
        lagna_rashi=lagna,
        planet_states=planets_bhanga,
        dignities={
            b: _mock_dignity(b, planets_bhanga[b].rashi, planets_bhanga[b].degree_in_sign)
            for b in planets_bhanga
        },
        d9_chart=build_varga_chart(
            VargaDivision.D9, 10.0, planets_bhanga, hora_rule=HoraRule.PARASHARI
        ),
        panchang=_mock_panchang(Paksha.KRISHNA, 2),
    )
    assert res_bhanga.kemadruma.is_present is True
    assert res_bhanga.kemadruma.is_effective is False
    assert res_bhanga.kemadruma.severity == "partial"
    assert any("Kendra from Lagna" in r for r in res_bhanga.kemadruma.cancellation_reasons)

    # Full Shrapit Dosha (Saturn conjunct Rahu in Taurus)
    planets_shrapit = dict(planets_bhanga)
    planets_shrapit[PlanetBody.SATURN] = _mock_planet(PlanetBody.SATURN, 48.0, lagna)
    res_shrapit = evaluate_doshas_and_vulnerabilities(
        lagna_longitude=10.0,
        lagna_rashi=lagna,
        planet_states=planets_shrapit,
        dignities={
            b: _mock_dignity(b, planets_shrapit[b].rashi, planets_shrapit[b].degree_in_sign)
            for b in planets_shrapit
        },
        d9_chart=build_varga_chart(
            VargaDivision.D9, 10.0, planets_shrapit, hora_rule=HoraRule.PARASHARI
        ),
        panchang=_mock_panchang(Paksha.KRISHNA, 2),
    )
    assert res_shrapit.shrapit.is_present is True
    assert res_shrapit.shrapit.severity == "full"


@pytest.mark.unit
def test_chart_1_vulnerabilities_special_points_and_safe_remedy_exclusions() -> None:
    """Verify Chart 1 (Taurus Lagna) 64th Navamsha, 22nd Drekkana, Special Points & Gemstone rules."""
    engine = EphemerisEngine(EPHE_DIR)
    natal = compute_vedic_chart(
        local_date=date(2005, 8, 17),
        local_time=time(0, 2, 0),
        location=ANAPARTHY,
        config=VedicConfig.parashari_reference(),
        engine=engine,
        iana_timezone="Asia/Kolkata",
    )

    doshas = evaluate_doshas_for_chart(natal)
    # Chart 1 D9 Lagna = Pisces(12) -> 4th sign = Gemini(3), Lord = Mercury
    # Chart 1 D9 Moon = Virgo(6) -> 4th sign = Sagittarius(9), Lord = Jupiter
    assert natal.vargas[VargaDivision.D9].lagna.rashi == Rashi.PISCES
    assert natal.vargas[VargaDivision.D9].planets[PlanetBody.MOON].rashi == Rashi.VIRGO
    assert doshas.vulnerability_64th_navamsha_lagna.rashi == Rashi.GEMINI
    assert doshas.vulnerability_64th_navamsha_lagna.lord == PlanetBody.MERCURY
    assert doshas.vulnerability_64th_navamsha_moon.rashi == Rashi.SAGITTARIUS
    assert doshas.vulnerability_64th_navamsha_moon.lord == PlanetBody.JUPITER
    # Chart 1 Lagna = Taurus ~9.956 deg -> Drekkana 1 -> 22nd Drekkana = 8th sign Sagittarius (house 8 from Taurus!)
    assert doshas.vulnerability_22nd_drekkana_lagna.rashi == Rashi.SAGITTARIUS
    assert doshas.vulnerability_22nd_drekkana_lagna.lord == PlanetBody.JUPITER

    rems = evaluate_remedies_for_chart(natal)
    assert rems.lagna_rashi == Rashi.TAURUS
    # Fixed Taurus Badhaka = 9th House = Capricorn (Saturn)
    assert rems.badhaka_house == 9
    assert rems.badhaka_lord == PlanetBody.SATURN
    assert rems.functional_table[PlanetBody.SATURN].functional_nature == FunctionalNature.YOGAKARAKA
    assert rems.functional_table[PlanetBody.SATURN].is_badhaka is True

    # Strict Conservative Safe Gemstone Guardrail checks on Taurus Chart 1:
    # - Life stone = Venus (1+6L): excluded because Venus owns 6th Dusthana (Libra) & debilitated in Virgo!
    # - Bhagya stone = Saturn (9+10L): excluded because Saturn is Badhaka for Fixed Taurus!
    # - Punya stone = Mercury (2+5L): excluded because Mercury is 2nd-lord Maraka!
    by_slot = {g.slot: g for g in rems.trikona_gemstones}
    assert by_slot["life_stone"].planet == PlanetBody.VENUS
    assert by_slot["life_stone"].is_safe_to_recommend is False
    assert by_slot["punya_stone"].planet == PlanetBody.MERCURY
    assert by_slot["punya_stone"].is_safe_to_recommend is False
    assert any("Maraka" in r for r in by_slot["punya_stone"].exclusion_reasons)
    assert by_slot["bhagya_stone"].planet == PlanetBody.SATURN
    assert by_slot["bhagya_stone"].is_safe_to_recommend is False
    assert any("Badhaka" in r for r in by_slot["bhagya_stone"].exclusion_reasons)

    # Check Yogi, Avayogi, Bhrigu Bindu, Indu Lagna invariants
    sp = rems.special_points
    assert 0.0 <= sp.yogi_avayogi.yogi_point_longitude < 360.0
    assert 0.0 <= sp.bhrigu_bindu.longitude < 360.0
    assert 1 <= int(sp.indu_lagna.rashi) <= 12


@pytest.mark.unit
def test_unafflicted_benefic_trikona_lord_approves_safe_gemstone() -> None:
    """A clean 9th/5th lord without Dusthana/Maraka/Badhaka/debilitation IS safe for gemstone."""
    # Leo Lagna: 1L=Sun(Leo, H1), 5L=Jupiter(Pisces? No, Sag=5+8), 9L=Mars(Yogakaraka Aries/Scorpio 4+9 -> no 6/8/12! Wait Badhaka for Fixed Leo = 9L Mars!)
    # Use Aries/Sagittarius/Cancer cleanly:
    # Sagittarius Lagna (Dual, Badhaka = 7L Mercury, Marakas = Saturn 2L, Mercury 7L):
    # - 1L = Jupiter (owns 1 & 4! Zero Dusthana, NOT Maraka, NOT Badhaka -> Yellow Sapphire SAFE!)
    # - 5L = Mars (owns 5 & 12 -> 12th Dusthana excluded!)
    # - 9L = Sun (owns ONLY 9th Leo -> Zero Dusthana, NOT Maraka, NOT Badhaka -> Ruby SAFE!)
    lagna = Rashi.SAGITTARIUS
    states = {
        PlanetBody.JUPITER: _mock_planet(PlanetBody.JUPITER, 250.0, lagna),  # Sag (H1)
        PlanetBody.SUN: _mock_planet(PlanetBody.SUN, 130.0, lagna),  # Leo (H9)
        PlanetBody.MOON: _mock_planet(PlanetBody.MOON, 15.0, lagna),  # Aries (H5)
        PlanetBody.MARS: _mock_planet(PlanetBody.MARS, 45.0, lagna),  # Taurus (H6 -> in_dusthana)
        PlanetBody.MERCURY: _mock_planet(PlanetBody.MERCURY, 135.0, lagna),  # Leo (H9)
        PlanetBody.VENUS: _mock_planet(PlanetBody.VENUS, 195.0, lagna),  # Libra (H11)
        PlanetBody.SATURN: _mock_planet(PlanetBody.SATURN, 280.0, lagna),  # Cap (H2)
        PlanetBody.RAHU: _mock_planet(PlanetBody.RAHU, 160.0, lagna, is_retro=True),
        PlanetBody.KETU: _mock_planet(PlanetBody.KETU, 340.0, lagna, is_retro=True),
    }
    dig = {b: _mock_dignity(b, states[b].rashi, states[b].degree_in_sign) for b in states}
    rems = evaluate_functional_nature_and_remedies(
        lagna_rashi=lagna,
        planet_states=states,
        dignities=dig,
    )
    by_slot = {g.slot: g for g in rems.trikona_gemstones}
    assert by_slot["life_stone"].planet == PlanetBody.JUPITER
    assert by_slot["life_stone"].is_safe_to_recommend is True
    assert by_slot["life_stone"].exclusion_reasons == ()
    assert by_slot["bhagya_stone"].planet == PlanetBody.SUN
    assert by_slot["bhagya_stone"].is_safe_to_recommend is True
    assert by_slot["punya_stone"].planet == PlanetBody.MARS
    assert by_slot["punya_stone"].is_safe_to_recommend is False
    # All 12 Lagnas always cover all 7 classical planets in _LAGNA_FUNCTIONAL_ROLE
    for rashi in Rashi:
        assert set(
            evaluate_functional_nature_and_remedies(
                lagna_rashi=rashi, planet_states=states, dignities=dig
            ).functional_table.keys()
        ) == set(CLASSICAL_SEVEN_PLANETS)
