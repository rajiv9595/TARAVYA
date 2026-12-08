"""Unit & astronomical invariant tests for the pure 6-layer Muhurta Shastra engine (M1)."""

from __future__ import annotations

import time as py_time
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.julian import datetime_utc_to_jd_ut
from src.astro_engine.core.types import Ayanamsa, GeoLocation, NodeType, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.muhurta import (
    MUHURTA_EVENT_RULES,
    NAKSHATRA_NATURE_MAP,
    PUSHKARA_BHAGA_DEGREES,
    PUSHKARA_NAVAMSHA_ARCS,
    LagnaShuddhiAudit,
    MacroCalendarAudit,
    MahadoshaAudit,
    MicroTimingBoosters,
    MuhurtaEventType,
    MuhurtaSearchConfig,
    MuhurtaVerdict,
    NatalCompatibilityInput,
    PanchangaShuddhiAudit,
    PartnerCompatibilityAudit,
    PushkaraBhagaInfo,
    PushkaraNavamshaInfo,
    TithiClass,
    classify_window_verdict,
    compute_panchaka_rahita,
    evaluate_lagna_shuddhi_layer,
    evaluate_macro_calendar_layer,
    evaluate_mahadosha_layer,
    evaluate_partner_compatibility,
    evaluate_pushkara_bhaga,
    evaluate_pushkara_navamsha,
    find_sumuhurtam,
    get_event_rule,
    is_chaturmas_period,
    is_gandanta_longitude,
    is_kharmas_sun,
    is_pitru_paksha_period,
    tithi_class_from_number,
)
from src.astro_engine.vedic.almanac import LunarCalendarInfo
from src.astro_engine.vedic.config import HoraRule
from src.astro_engine.vedic.constants import Rashi, rashi_modality
from src.astro_engine.vedic.panchang import Paksha, Vara, calculate_panchang
from src.astro_engine.vedic.vargas import VargaDivision, calculate_varga_sign_and_degree

EPHE_DIR = Path(__file__).resolve().parents[2] / "ephe"
HYDERABAD = GeoLocation(latitude=17.385, longitude=78.4867)
DELHI = GeoLocation(latitude=28.6139, longitude=77.2090)


def _baseline_lunar(
    *,
    amanta_masa: str = "Vaishakha",
    sun_rashi: Rashi = Rashi.TAURUS,
    moon_rashi: Rashi = Rashi.TAURUS,
    is_adhika_masa: bool = False,
) -> LunarCalendarInfo:
    return LunarCalendarInfo(
        amanta_masa=amanta_masa,
        purnimanta_masa=amanta_masa,
        is_adhika_masa=is_adhika_masa,
        ayana="Uttarayana",
        ritu="Vasanta",
        sun_rashi=sun_rashi,
        moon_rashi=moon_rashi,
        shaka_samvat=1948,
        vikram_samvat=2083,
        samvatsara="Siddharthi",
    )


def _clean_planets_dict(lagna_rashi: Rashi = Rashi.TAURUS) -> dict[PlanetBody, float]:
    """Place all 9 Grahas clear of houses 6, 7, 8, 12, Kartari (2/12), & Moon conjunctions."""
    # Offset from Taurus (2): place planets mostly in 3(Cancer), 5(Virgo), 9(Capricorn), 10(Aquarius), 11(Pisces).
    base = (int(lagna_rashi) - 1) * 30.0
    return {
        PlanetBody.SUN: (base + 2 * 30.0 + 15.0) % 360.0,  # House 3 (far from 0/30 Sankranti)
        PlanetBody.MOON: (base + 4 * 30.0 + 10.0) % 360.0,  # House 5 (solo, clean)
        PlanetBody.MARS: (base + 9 * 30.0 + 12.0) % 360.0,  # House 10
        PlanetBody.MERCURY: (base + 2 * 30.0 + 22.0) % 360.0,  # House 3
        PlanetBody.JUPITER: (base + 8 * 30.0 + 14.0) % 360.0,  # House 9 (Trikona benefic)
        PlanetBody.VENUS: (base + 3 * 30.0 + 18.0) % 360.0,  # House 4 (Kendra benefic)
        PlanetBody.SATURN: (base + 10 * 30.0 + 11.0) % 360.0,  # House 11
        PlanetBody.RAHU: (base + 9 * 30.0 + 20.0) % 360.0,  # House 10
        PlanetBody.KETU: (base + 3 * 30.0 + 25.0)
        % 360.0,  # House 4? Wait: put Ketu in 4 only if D9 safe
    }


@pytest.mark.unit
def test_event_registry_covers_all_7_profiles_and_27_nakshatras() -> None:
    assert len(MUHURTA_EVENT_RULES) == len(MuhurtaEventType) == 7
    assert set(NAKSHATRA_NATURE_MAP) == set(range(1, 28))

    vehicle = get_event_rule(MuhurtaEventType.NEW_VEHICLE)
    assert Vara.MANGALAVARA in vehicle.blocked_varas
    assert Vara.SHANIVARA in vehicle.blocked_varas
    assert {2, 6}.issubset(vehicle.banned_panchakas)

    griha = get_event_rule(MuhurtaEventType.GRIHA_PRAVESH)
    assert griha.block_chaturmas is True
    assert griha.block_kharmas is True
    assert griha.block_moudhya is True
    assert {Vara.RAVIVARA, Vara.MANGALAVARA}.issubset(griha.blocked_varas)
    assert 2 in griha.banned_panchakas

    land = get_event_rule(MuhurtaEventType.LAND_PROPERTY)
    assert 4 in land.banned_panchakas and 2 in land.banned_panchakas

    biz = get_event_rule(MuhurtaEventType.BUSINESS_OPENING)
    assert biz.require_11th_over_12th is True
    assert {4, 6}.issubset(biz.banned_panchakas)

    gold = get_event_rule(MuhurtaEventType.GOLD_JEWELRY)
    assert {4, 8, 13}.issubset(gold.boost_nakshatras)
    assert Vara.MANGALAVARA in gold.blocked_varas
    assert Vara.SHANIVARA in gold.blocked_varas

    marriage = get_event_rule(MuhurtaEventType.MARRIAGE)
    assert marriage.require_shuddha_saptama is True
    assert marriage.block_chaturmas is True
    assert marriage.block_kharmas is True
    assert marriage.block_moudhya is True
    assert 1 in marriage.banned_panchakas

    general = get_event_rule(MuhurtaEventType.GENERAL_AUSPICIOUS)
    assert TithiClass.RIKTA in general.blocked_tithi_classes
    assert ENGINE_VERSION == "1.5.0"


@pytest.mark.unit
def test_panchaka_rahita_all_remainders_0_through_8_and_event_weighting() -> None:
    # Vary tithi 1..9 with fixed Sunday (1), Ashwini (1), Aries Lagna (1): sum = tithi + 3
    marriage = get_event_rule(MuhurtaEventType.MARRIAGE)
    vehicle = get_event_rule(MuhurtaEventType.NEW_VEHICLE)
    expected = {
        0: ("Shuddha", True),
        1: ("Mrityu", False),
        2: ("Agni", False),
        3: ("Shuddha", True),
        4: ("Raja", False),
        5: ("Shuddha", True),
        6: ("Chora", False),
        7: ("Shuddha", True),
        8: ("Roga", False),
    }

    seen_rems: set[int] = set()
    for tithi in range(6, 15):  # sums 9..17 cover all remainders 0..8 cleanly
        res_mar = compute_panchaka_rahita(
            tithi_number=tithi,
            vara=Vara.RAVIVARA,
            nakshatra_number=1,
            lagna_rashi=Rashi.ARIES,
            rule=marriage,
        )
        res_veh = compute_panchaka_rahita(
            tithi_number=tithi,
            vara=Vara.RAVIVARA,
            nakshatra_number=1,
            lagna_rashi=Rashi.ARIES,
            rule=vehicle,
        )
        exp_label, exp_clean = expected[res_mar.remainder]
        assert res_mar.total == tithi + 1 + 1 + 1
        assert res_mar.label == exp_label
        assert res_mar.is_clean is exp_clean
        assert res_mar.is_banned_for_event is (res_mar.remainder == 1)
        assert res_veh.is_banned_for_event is (res_veh.remainder in (1, 2, 6))
        seen_rems.add(res_mar.remainder)

    assert seen_rems == set(range(9))


@pytest.mark.unit
def test_all_24_pushkara_navamsha_arcs_and_12_pushkara_bhagas() -> None:
    total_arcs = sum(len(arcs) for arcs in PUSHKARA_NAVAMSHA_ARCS.values())
    assert total_arcs == 24
    allowed_benefic_d9 = frozenset(
        {
            Rashi.TAURUS,
            Rashi.CANCER,
            Rashi.VIRGO,
            Rashi.LIBRA,
            Rashi.SAGITTARIUS,
            Rashi.PISCES,
        }
    )

    for sign in Rashi:
        sign_base = (int(sign) - 1) * 30.0
        arcs = PUSHKARA_NAVAMSHA_ARCS[sign]
        assert len(arcs) == 2
        for start_deg, end_deg, expected_d9 in arcs:
            assert pytest.approx(end_deg - start_deg, abs=1e-9) == 3.0 + 1.0 / 3.0
            assert expected_d9 in allowed_benefic_d9
            mid_lon = sign_base + 0.5 * (start_deg + end_deg)
            info = evaluate_pushkara_navamsha(mid_lon)
            assert info.is_active is True
            assert info.d1_sign == sign
            assert info.d9_sign == expected_d9
            d9_sign_parashari, _, _, _ = calculate_varga_sign_and_degree(
                mid_lon,
                VargaDivision.D9,
                hora_rule=HoraRule.PARASHARI,
            )
            assert d9_sign_parashari == expected_d9

        # Exact Pushkara Bhaga within +/- 40'
        target_bhaga = PUSHKARA_BHAGA_DEGREES[sign]
        assert evaluate_pushkara_bhaga(sign_base + target_bhaga).is_active is True
        assert evaluate_pushkara_bhaga(sign_base + target_bhaga + 0.5).is_active is True
        assert evaluate_pushkara_bhaga(sign_base + target_bhaga + 1.2).is_active is False

    # Aries 10° (Gemini D9) is not Pushkara Navamsha.
    assert evaluate_pushkara_navamsha(10.0).is_active is False


@pytest.mark.unit
def test_macro_calendar_layer_moudhya_chaturmas_kharmas_and_pitru() -> None:
    assert is_kharmas_sun(Rashi.SAGITTARIUS) is True
    assert is_kharmas_sun(Rashi.PISCES) is True
    assert is_kharmas_sun(Rashi.TAURUS) is False

    assert is_chaturmas_period("Ashadha", 10) is False
    assert is_chaturmas_period("Ashadha", 11) is True
    assert is_chaturmas_period("Shravana", 1) is True
    assert is_chaturmas_period("Kartika", 11) is True
    assert is_chaturmas_period("Kartika", 12) is False

    assert is_pitru_paksha_period("Bhadrapada", 15) is False
    assert is_pitru_paksha_period("Bhadrapada", 16) is True
    assert is_pitru_paksha_period("Bhadrapada", 30) is True
    assert is_pitru_paksha_period("Ashwin", 16) is False

    marriage = get_event_rule(MuhurtaEventType.MARRIAGE)
    # Jupiter 9° from Sun (<11°) triggers Guru Moudhya; Venus 9° direct (<10°) triggers Shukra Moudhya,
    # whereas retrograde Venus 9° (>8°) does NOT trigger Shukra Moudhya!
    combust_direct = evaluate_macro_calendar_layer(
        rule=marriage,
        lunar_info=_baseline_lunar(),
        tithi_number=5,
        sun_longitude=45.0,
        jupiter_longitude=54.0,
        venus_longitude=36.0,
        venus_is_retrograde=False,
    )
    assert combust_direct.guru_moudhya is True
    assert combust_direct.shukra_moudhya is True
    assert len(combust_direct.fatal_reasons) == 2

    retro_clear = evaluate_macro_calendar_layer(
        rule=marriage,
        lunar_info=_baseline_lunar(),
        tithi_number=5,
        sun_longitude=45.0,
        jupiter_longitude=120.0,
        venus_longitude=36.0,
        venus_is_retrograde=True,
    )
    assert retro_clear.guru_moudhya is False
    assert retro_clear.shukra_moudhya is False
    assert not retro_clear.fatal_reasons


@pytest.mark.unit
def test_tarabala_chandrabala_ashtama_shuddhi_marriage_saptama_and_mahadoshas() -> None:
    bride = NatalCompatibilityInput(
        natal_moon_longitude=45.0,  # Rohini (4), Taurus (2)
        natal_lagna_rashi=Rashi.TAURUS,  # 8th from Taurus Lagna = Sagittarius (9)
        label="Bride",
    )
    groom = NatalCompatibilityInput(
        natal_moon_longitude=155.0,  # Uttara Phalguni (12), Virgo (6); 8th = Aries (1)
        natal_lagna_rashi=Rashi.SCORPIO,
        label="Groom",
    )

    # Check Tarabala 1..9 cycle against Rohini (4) -> count from 4 mod 9:
    # Rohini (4) -> 1 Janma (caution), Mrigashira (5) -> 2 Sampat (good), Ardra (6) -> 3 Vipat (rejected)
    c_janma = evaluate_partner_compatibility(
        natal=bride, muhurta_moon_longitude=45.0, muhurta_lagna_rashi=Rashi.TAURUS
    )
    assert c_janma.tara_number == 1 and c_janma.tara_status == "caution"
    assert not c_janma.fatal_reasons and len(c_janma.caution_reasons) == 1

    c_vipat = evaluate_partner_compatibility(
        natal=bride,
        muhurta_moon_longitude=(6 - 1) * (40.0 / 3.0) + 1.0,
        muhurta_lagna_rashi=Rashi.TAURUS,
    )
    assert c_vipat.tara_number == 3 and c_vipat.tara_status == "rejected"
    assert c_vipat.fatal_reasons

    # Chandrashtama + Ashtama Lagna for Groom (Moon Virgo -> 8th is Aries 0..30 deg)
    c_groom = evaluate_partner_compatibility(
        natal=groom,
        muhurta_moon_longitude=15.0,  # Aries -> 8th from Virgo
        muhurta_lagna_rashi=Rashi.GEMINI,  # 8th from Scorpio Lagna
    )
    assert c_groom.moon_house_from_natal_moon == 8
    assert c_groom.chandrabala_status == "rejected"
    assert c_groom.is_ashtama_lagna_from_natal_lagna is True
    assert len(c_groom.fatal_reasons) >= 2

    # Ashtama Shuddhi & Marriage Shuddha Saptama
    planets_with_7th_jup = _clean_planets_dict(Rashi.TAURUS)
    planets_with_7th_jup[PlanetBody.JUPITER] = (
        int(Rashi.SCORPIO) - 1
    ) * 30.0 + 10.0  # House 7 from Taurus
    lagna_mar = evaluate_lagna_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.MARRIAGE),
        lagna_longitude=40.0,  # Taurus 10°
        planet_longitudes=planets_with_7th_jup,
        vara=Vara.BUDHAVARA,
        tithi_number=5,
        nakshatra_number=4,
    )
    lagna_gen = evaluate_lagna_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.GENERAL_AUSPICIOUS),
        lagna_longitude=40.0,
        planet_longitudes=planets_with_7th_jup,
        vara=Vara.BUDHAVARA,
        tithi_number=5,
        nakshatra_number=4,
    )
    assert lagna_mar.seventh_house_planets == (PlanetBody.JUPITER,)
    assert any("Shuddha Saptama" in msg for msg in lagna_mar.fatal_reasons)
    assert not any("Shuddha Saptama" in msg for msg in lagna_gen.fatal_reasons)

    # Ekavimshati Mahadoshas: Kartari (malefics in 2 & 12), Kuja Ashtama (Mars in 8), Bhrigu Shatka (Venus in 6),
    # Shad-Ashta Chandra + Sagraha Chandra + Moon Gandanta
    polluted = {
        PlanetBody.SUN: 2.0,  # House 12 from Taurus -> 12th malefic + Lagna? Put Sun in Aries (2 deg)
        PlanetBody.SATURN: 65.0,  # Gemini = House 2 from Taurus -> completes Kartari!
        PlanetBody.MARS: 245.0,  # Sagittarius = House 8 -> Kuja Ashtama
        PlanetBody.VENUS: 195.0,  # Libra = House 6 -> Bhrigu Shatka
        PlanetBody.MOON: 121.0,  # Leo 1° -> Gandanta! (Also House 4)
        PlanetBody.RAHU: 130.0,  # Leo -> Sagraha Chandra!
        PlanetBody.KETU: 310.0,
        PlanetBody.MERCURY: 50.0,
        PlanetBody.JUPITER: 75.0,
    }
    dosha_audit = evaluate_mahadosha_layer(lagna_longitude=31.0, planet_longitudes=polluted)
    assert dosha_audit.kartari_dosha is True
    assert dosha_audit.kuja_ashtama is True
    assert dosha_audit.bhrigu_shatka is True
    assert dosha_audit.sagraha_chandra is True
    assert dosha_audit.moon_gandanta is True
    assert is_gandanta_longitude(119.0) is True
    assert is_gandanta_longitude(125.0) is False


@pytest.mark.unit
def test_4_tier_verdict_classification_rules() -> None:
    macro = MacroCalendarAudit(
        amanta_masa="Vaishakha",
        purnimanta_masa="Vaishakha",
        sun_rashi=Rashi.TAURUS,
        is_adhika_masa=False,
        is_kharmas=False,
        is_chaturmas=False,
        is_pitru_paksha=False,
        guru_moudhya=False,
        shukra_moudhya=False,
        guru_sun_distance_deg=60.0,
        shukra_sun_distance_deg=30.0,
        active_flags=(),
        fatal_reasons=(),
        caution_reasons=(),
    )
    panch_plain = PanchangaShuddhiAudit(
        vara=Vara.BUDHAVARA,
        vara_name="Wednesday",
        vara_number=4,
        tithi_number=5,
        tithi_name="Panchami",
        paksha=Paksha.SHUKLA,
        tithi_class=TithiClass.PURNA,
        nakshatra_number=4,
        nakshatra_name="Rohini",
        nakshatra_nature=NAKSHATRA_NATURE_MAP[4],
        yoga_number=11,
        yoga_name="Vriddhi",
        karana_name="Balava",
        special_yogas=(),
        fatal_reasons=(),
        caution_reasons=(),
    )
    compat_ok = (
        PartnerCompatibilityAudit(
            label="Primary",
            natal_moon_nakshatra_number=2,
            natal_moon_rashi=Rashi.ARIES,
            natal_lagna_rashi=Rashi.ARIES,
            tara_number=2,
            tara_name="Sampat",
            tara_status="good",
            moon_house_from_natal_moon=3,
            chandrabala_status="good",
            is_ashtama_lagna_from_natal_lagna=False,
            is_ashtama_lagna_from_natal_moon=False,
            fatal_reasons=(),
            caution_reasons=(),
        ),
    )
    panchaka_clean = compute_panchaka_rahita(
        tithi_number=5,
        vara=Vara.BUDHAVARA,
        nakshatra_number=4,
        lagna_rashi=Rashi.CANCER,  # 5+4+4+4 = 17 % 9 = 8 -> wait use LEO(5): 18%9=0 clean
        rule=get_event_rule(MuhurtaEventType.GENERAL_AUSPICIOUS),
    )
    panchaka_shuddha = compute_panchaka_rahita(
        tithi_number=5,
        vara=Vara.BUDHAVARA,
        nakshatra_number=4,
        lagna_rashi=Rashi.LEO,
        rule=get_event_rule(MuhurtaEventType.GENERAL_AUSPICIOUS),
    )
    assert panchaka_shuddha.is_clean is True

    lagna_ok = LagnaShuddhiAudit(
        lagna_rashi=Rashi.LEO,
        lagna_modality=rashi_modality(Rashi.LEO),
        d9_lagna_rashi=Rashi.LEO,
        eighth_house_planets=(),
        seventh_house_planets=(),
        kendra_benefics=(PlanetBody.JUPITER,),
        trikona_benefics=(),
        house_11_count=1,
        house_12_count=0,
        panchaka_rahita=panchaka_shuddha,
        fatal_reasons=(),
        caution_reasons=(),
        strength_notes=(),
    )
    mahadosha_clean = MahadoshaAudit(
        kartari_dosha=False,
        kuja_ashtama=False,
        bhrigu_shatka=False,
        shad_ashta_chandra=False,
        sagraha_chandra=False,
        moon_gandanta=False,
        lagna_gandanta=False,
        sankranti_overlap=False,
        kunavamsha=False,
        detected_doshas=(),
    )
    plain_boosters = MicroTimingBoosters(
        pushkara_navamsha=PushkaraNavamshaInfo(False, Rashi.LEO, None, None, None),
        pushkara_bhaga=PushkaraBhagaInfo(False, None),
        abhijit_overlap=False,
        abhijit_avoided_wednesday=True,
        choghadiya_name="Char",
        choghadiya_quality="neutral",
        hora_lord=PlanetBody.MOON,
        hora_aligned=False,
        booster_labels=(),
    )
    strong_boosters = MicroTimingBoosters(
        pushkara_navamsha=PushkaraNavamshaInfo(True, Rashi.LEO, Rashi.LIBRA, 20.0, 23.3333),
        pushkara_bhaga=PushkaraBhagaInfo(True, 19.0),
        abhijit_overlap=False,
        abhijit_avoided_wednesday=False,
        choghadiya_name="Amrit",
        choghadiya_quality="auspicious",
        hora_lord=PlanetBody.JUPITER,
        hora_aligned=True,
        booster_labels=("Pushkara Navamsha",),
    )

    v_fav, _, _, _ = classify_window_verdict(
        macro=macro,
        panchanga=panch_plain,
        compatibilities=compat_ok,
        lagna=lagna_ok,
        mahadosha=mahadosha_clean,
        boosters=plain_boosters,
    )
    assert v_fav == MuhurtaVerdict.FAVOURABLE

    v_most, _, _, _ = classify_window_verdict(
        macro=macro,
        panchanga=panch_plain,
        compatibilities=compat_ok,
        lagna=lagna_ok,
        mahadosha=mahadosha_clean,
        boosters=strong_boosters,
    )
    assert v_most == MuhurtaVerdict.MOST_FAVOURABLE

    compat_caution = (
        PartnerCompatibilityAudit(
            label="Primary",
            natal_moon_nakshatra_number=4,
            natal_moon_rashi=Rashi.TAURUS,
            natal_lagna_rashi=Rashi.ARIES,
            tara_number=1,
            tara_name="Janma",
            tara_status="caution",
            moon_house_from_natal_moon=1,
            chandrabala_status="good",
            is_ashtama_lagna_from_natal_lagna=False,
            is_ashtama_lagna_from_natal_moon=False,
            fatal_reasons=(),
            caution_reasons=("Janma Tara (1) caution for Primary",),
        ),
    )
    v_caution, cauts, disqs, _ = classify_window_verdict(
        macro=macro,
        panchanga=panch_plain,
        compatibilities=compat_caution,
        lagna=lagna_ok,
        mahadosha=mahadosha_clean,
        boosters=plain_boosters,
    )
    assert v_caution == MuhurtaVerdict.CAUTION
    assert len(cauts) == 1 and not disqs

    # Fatal blocker -> Full Red NOT_CONSIDERABLE
    v_rej, _, disqs_rej, _ = classify_window_verdict(
        macro=macro,
        panchanga=panch_plain,
        compatibilities=compat_ok,
        lagna=lagna_ok,
        mahadosha=mahadosha_clean,
        boosters=strong_boosters,
        timing_blockers=("Rahu Kalam",),
    )
    assert v_rej == MuhurtaVerdict.NOT_CONSIDERABLE
    assert "Rahu Kalam" in disqs_rej
    assert tithi_class_from_number(panchaka_clean.tithi_number) == TithiClass.PURNA


@pytest.mark.unit
def test_validation_guards_and_real_macro_block_dates() -> None:
    engine = EphemerisEngine(EPHE_DIR)

    with pytest.raises(ValueError, match="from_date"):
        find_sumuhurtam(
            event_type=MuhurtaEventType.GENERAL_AUSPICIOUS,
            from_date=date(2026, 5, 10),
            to_date=date(2026, 5, 9),
            location=HYDERABAD,
            engine=engine,
        )

    with pytest.raises(ValueError, match="60 days"):
        find_sumuhurtam(
            event_type=MuhurtaEventType.GENERAL_AUSPICIOUS,
            from_date=date(2026, 5, 1),
            to_date=date(2026, 7, 1),  # 62 days
            location=HYDERABAD,
            engine=engine,
        )

    with pytest.raises(InvalidAstroConfigError, match="sidereal"):
        find_sumuhurtam(
            event_type=MuhurtaEventType.GENERAL_AUSPICIOUS,
            from_date=date(2026, 5, 5),
            to_date=date(2026, 5, 5),
            location=HYDERABAD,
            config=MuhurtaSearchConfig(ayanamsa=Ayanamsa.TROPICAL),
            engine=engine,
        )

    # Real Pitru Paksha (2026-09-29, Bhadrapada Krishna) + Kharmas (2026-12-20) + Shukra Moudhya (2026-02-01)
    pitru_res = find_sumuhurtam(
        event_type=MuhurtaEventType.MARRIAGE,
        from_date=date(2026, 9, 29),
        to_date=date(2026, 9, 29),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        engine=engine,
    )
    assert pitru_res.daily_overview[0].best_verdict == MuhurtaVerdict.NOT_CONSIDERABLE
    assert "Pitru Paksha" in pitru_res.daily_overview[0].macro_flags
    assert "Chaturmas" in pitru_res.daily_overview[0].macro_flags
    assert not pitru_res.windows

    kharmas_res = find_sumuhurtam(
        event_type=MuhurtaEventType.GRIHA_PRAVESH,
        from_date=date(2026, 12, 20),
        to_date=date(2026, 12, 20),
        location=DELHI,
        iana_timezone="Asia/Kolkata",
        engine=engine,
    )
    assert kharmas_res.daily_overview[0].best_verdict == MuhurtaVerdict.NOT_CONSIDERABLE
    assert "Kharmas" in kharmas_res.daily_overview[0].macro_flags
    assert not kharmas_res.windows

    shukra_res = find_sumuhurtam(
        event_type=MuhurtaEventType.MARRIAGE,
        from_date=date(2026, 2, 1),
        to_date=date(2026, 2, 1),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        engine=engine,
    )
    assert shukra_res.daily_overview[0].best_verdict == MuhurtaVerdict.NOT_CONSIDERABLE
    assert "Shukra Moudhya" in shukra_res.daily_overview[0].macro_flags


@pytest.mark.unit
def test_midday_rikta_to_purna_transition_not_missed_and_rahu_varjyam_carved() -> None:
    engine = EphemerisEngine(EPHE_DIR)
    # 2026-03-07 (Shanivara, Phalguna): Sunrise has Krishna Chaturthi (19, Rikta - BLOCKED),
    # transitioning mid-day into Panchami (20, Purna - ALLOWED), yielding Most Favourable Pushkara windows!
    res = find_sumuhurtam(
        event_type=MuhurtaEventType.GENERAL_AUSPICIOUS,
        from_date=date(2026, 3, 7),
        to_date=date(2026, 3, 7),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(include_rejected_windows=True),
        engine=engine,
    )
    overview = res.daily_overview[0]
    assert overview.tithi_number == 19  # Sunrise overview sees Krishna Chaturthi (Rikta)

    # Confirm post-transition Tithi 20 slices pass cleanly despite blocked sunrise Tithi 19!
    post_transition_passing = [
        w
        for w in res.windows
        if w.verdict in (MuhurtaVerdict.MOST_FAVOURABLE, MuhurtaVerdict.FAVOURABLE)
        and w.scorecard.layer_2_panchanga.tithi_number == 20
    ]
    assert post_transition_passing, "Mid-day Rikta->Purna transition must not be skipped!"

    # Confirm default search excludes ALL Rahu Kalam / Yamagandam / Gulika / Durmuhurtam / Varjyam overlaps
    clean_res = find_sumuhurtam(
        event_type=MuhurtaEventType.GENERAL_AUSPICIOUS,
        from_date=date(2026, 3, 7),
        to_date=date(2026, 3, 7),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(min_window_minutes=10, daytime_only=False),
        engine=engine,
    )
    assert clean_res.daily_overview[0].best_verdict == MuhurtaVerdict.MOST_FAVOURABLE
    jd_noon = datetime_utc_to_jd_ut(datetime(2026, 3, 7, 6, 30, tzinfo=UTC))
    alm = calculate_panchang(
        jd_noon,
        HYDERABAD,
        iana_timezone="Asia/Kolkata",
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
        sunrise_convention=MuhurtaSearchConfig().sunrise_convention,
        engine=engine,
        include_almanac=True,
    ).almanac
    assert alm is not None

    forbidden = [
        (alm.rahu_kalam.start_utc, alm.rahu_kalam.end_utc),
        (alm.yamagandam.start_utc, alm.yamagandam.end_utc),
        (alm.gulika_kalam.start_utc, alm.gulika_kalam.end_utc),
        *[(d.start_utc, d.end_utc) for d in alm.durmuhurtam],
        *[(v.start_utc, v.end_utc) for v in alm.varjyam],
    ]
    for win in clean_res.windows:
        assert win.duration_minutes >= 10.0
        assert win.verdict != MuhurtaVerdict.NOT_CONSIDERABLE
        for f_start, f_end in forbidden:
            overlap_sec = (min(win.end_utc, f_end) - max(win.start_utc, f_start)).total_seconds()
            assert overlap_sec <= 1.0, (
                f"Window {win.start_utc} overlapped forbidden Kalam by {overlap_sec}s"
            )

    # Also verify daytime_only=True yields strictly daytime windows
    day_res = find_sumuhurtam(
        event_type=MuhurtaEventType.GENERAL_AUSPICIOUS,
        from_date=date(2026, 3, 7),
        to_date=date(2026, 3, 7),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(daytime_only=True),
        engine=engine,
    )
    assert all(w.period == "day" for w in day_res.windows)


@pytest.mark.unit
def test_30_day_search_end_to_end_benchmark_two_partners_and_kundli_snapshot() -> None:
    engine = EphemerisEngine(EPHE_DIR)
    bride = NatalCompatibilityInput(
        natal_moon_longitude=18.0,  # Bharani (2), Aries
        natal_lagna_rashi=Rashi.ARIES,
        label="Bride",
    )
    groom = NatalCompatibilityInput(
        natal_moon_longitude=58.0,  # Mrigashira (5), Taurus
        natal_lagna_rashi=Rashi.VIRGO,
        label="Groom",
    )

    t0 = py_time.perf_counter()
    result = find_sumuhurtam(
        event_type=MuhurtaEventType.MARRIAGE,
        from_date=date(2026, 4, 18),
        to_date=date(2026, 5, 17),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        primary_natal=bride,
        secondary_natal=groom,
        engine=engine,
    )
    elapsed = py_time.perf_counter() - t0

    assert result.engine_version == ENGINE_VERSION
    assert result.summary.total_days == 30
    assert len(result.daily_overview) == 30
    assert elapsed < 20.0, f"30-day search exceeded performance budget: {elapsed:.2f}s"

    assert sum(d.window_count for d in result.daily_overview) == result.summary.total_windows
    assert len(result.windows) == result.summary.total_windows
    assert result.summary.most_favourable_windows + result.summary.favourable_windows > 0

    sample = result.windows[0]
    assert len(sample.scorecard.layer_3_compatibility) == 2
    assert {c.label for c in sample.scorecard.layer_3_compatibility} == {"Bride", "Groom"}
    assert sample.kundli_snapshot.d1_lagna_rashi == sample.lagna_rashi
    assert sample.kundli_snapshot.d9_lagna_rashi == sample.d9_lagna_rashi
    assert len(sample.kundli_snapshot.planets) == 9
    assert sample.panchaka_rahita.remainder in range(9)

    # Confirm windows within the same calendar date do not overlap each other
    by_day: dict[date, list[tuple[datetime, datetime]]] = {}
    for w in result.windows:
        by_day.setdefault(w.local_date, []).append((w.start_utc, w.end_utc))
    for intervals in by_day.values():
        intervals.sort()
        for idx in range(len(intervals) - 1):
            assert intervals[idx][1] <= intervals[idx + 1][0]
