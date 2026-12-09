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
    DAGDHA_YOGA_TITHIS,
    MASA_SHUNYA_LAGNAS,
    MASA_SHUNYA_NAKSHATRAS,
    MASA_SHUNYA_TITHIS,
    MUHURTA_EVENT_RULES,
    NAKSHATRA_NATURE_MAP,
    PUSHKARA_BHAGA_DEGREES,
    PUSHKARA_NAVAMSHA_ARCS,
    RASI_VISHA_GHATIKA_BANDS,
    SIDDHA_YOGA_TITHIS,
    VISHA_YOGA_TITHIS,
    EclipseBlackoutRecord,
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
    assess_planetary_balatva_vriddhatva,
    classify_bhadra_vasa,
    classify_window_verdict,
    classify_window_verdict_with_bhanga,
    compute_agnivasa,
    compute_kalasha_chakra_count,
    compute_latta_hits,
    compute_panchaka_rahita,
    detect_abujha_muhurta,
    detect_special_panchang_yogas,
    evaluate_bala_traya,
    evaluate_lagna_shuddhi_layer,
    evaluate_macro_calendar_layer,
    evaluate_mahadosha_layer,
    evaluate_panchanga_shuddhi_layer,
    evaluate_partner_compatibility,
    evaluate_pushkara_bhaga,
    evaluate_pushkara_navamsha,
    find_lagna_tyajya_band,
    find_sumuhurtam,
    get_event_rule,
    is_chaturmas_period,
    is_gandanta_longitude,
    is_kalasha_chakra_clean,
    is_kharmas_sun,
    is_pitru_paksha_period,
    is_simhastha_guru_longitude,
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
    assert ENGINE_VERSION == "1.8.0"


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
        natal_moon_longitude=108.0,  # Ashlesha (9), Cancer (Sun in Aries H10 = good Surya Bala)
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
    assert elapsed < 7.0, f"30-day search exceeded M6 performance budget: {elapsed:.2f}s"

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
    assert sample.bala_traya is not None
    assert sample.tarabala_paryaya in (1, 2, 3)

    # Confirm windows within the same calendar date do not overlap each other
    by_day: dict[date, list[tuple[datetime, datetime]]] = {}
    for w in result.windows:
        by_day.setdefault(w.local_date, []).append((w.start_utc, w.end_utc))
    for intervals in by_day.values():
        intervals.sort()
        for idx in range(len(intervals) - 1):
            assert intervals[idx][1] <= intervals[idx + 1][0]


@pytest.mark.unit
def test_m5_macro_balatva_vriddhatva_eclipses_and_masa_shunya() -> None:
    engine = EphemerisEngine(EPHE_DIR)
    # 1. Real March 3, 2026 Lunar Eclipse in Purva Phalguni (#11): ±3d blackout + 6m Nakshatra taint
    eclipse_res = find_sumuhurtam(
        event_type=MuhurtaEventType.MARRIAGE,
        from_date=date(2026, 3, 1),
        to_date=date(2026, 3, 5),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(include_rejected_windows=True),
        engine=engine,
    )
    mar_3 = next(d for d in eclipse_res.daily_overview if d.local_date == date(2026, 3, 3))
    assert any("Eclipse" in f for f in mar_3.macro_flags)
    mar_3_wins = [w for w in eclipse_res.windows if w.local_date == date(2026, 3, 3)]
    assert mar_3_wins
    assert all(w.verdict == MuhurtaVerdict.NOT_CONSIDERABLE for w in mar_3_wins)
    assert any(w.scorecard.layer_1_macro.eclipse_blackout for w in mar_3_wins)
    assert any(w.scorecard.layer_5_mahadosha.grahanotpata_dosha for w in mar_3_wins)

    # 6-month Nakshatra taint on Purva Phalguni (#11) for Marriage vs advisory for General
    ecl_rec = EclipseBlackoutRecord(
        kind="lunar",
        max_jd_ut=datetime_utc_to_jd_ut(datetime(2026, 3, 3, 11, 33, tzinfo=UTC)),
        nakshatra_number=11,
        nakshatra_name="Purva Phalguni",
    )
    lunar_vaishakha = LunarCalendarInfo(
        amanta_masa="Vaishakha",
        purnimanta_masa="Vaishakha",
        is_adhika_masa=False,
        ayana="Uttarayana",
        ritu="Vasanta",
        sun_rashi=Rashi.ARIES,
        moon_rashi=Rashi.LEO,
        shaka_samvat=1948,
        vikram_samvat=2083,
        samvatsara="Parabhava",
    )
    check_jd = datetime_utc_to_jd_ut(datetime(2026, 5, 24, 6, 0, tzinfo=UTC))
    mar_taint = evaluate_macro_calendar_layer(
        rule=get_event_rule(MuhurtaEventType.MARRIAGE),
        lunar_info=lunar_vaishakha,
        tithi_number=8,
        sun_longitude=40.0,
        jupiter_longitude=90.0,
        venus_longitude=110.0,
        venus_is_retrograde=False,
        moon_nakshatra_number=11,
        jd_ut=check_jd,
        eclipses=(ecl_rec,),
    )
    assert mar_taint.eclipse_nakshatra_taint is True
    assert mar_taint.eclipse_blackout is False
    assert any("Grahanotpata" in m for m in mar_taint.fatal_reasons)

    gen_taint = evaluate_macro_calendar_layer(
        rule=get_event_rule(MuhurtaEventType.GENERAL_AUSPICIOUS),
        lunar_info=lunar_vaishakha,
        tithi_number=8,
        sun_longitude=40.0,
        jupiter_longitude=90.0,
        venus_longitude=110.0,
        venus_is_retrograde=False,
        moon_nakshatra_number=11,
        jd_ut=check_jd,
        eclipses=(ecl_rec,),
    )
    assert gen_taint.eclipse_nakshatra_taint is True
    assert not gen_taint.fatal_reasons
    assert any("Grahanotpata" in m for m in gen_taint.caution_reasons)

    # 2. Balatva / Vriddhatva strict block on Marriage & Griha Pravesh
    mar_vrid = evaluate_macro_calendar_layer(
        rule=get_event_rule(MuhurtaEventType.MARRIAGE),
        lunar_info=lunar_vaishakha,
        tithi_number=3,
        sun_longitude=40.0,
        jupiter_longitude=90.0,
        venus_longitude=70.0,
        venus_is_retrograde=False,
        shukra_vriddhatva=True,
    )
    assert mar_vrid.shukra_vriddhatva is True
    assert any("Shukra Vriddhatva" in m for m in mar_vrid.fatal_reasons)

    # Real Jupiter combustion shoulder in July/Aug 2026 verifies Vriddhatva & Balatva detection
    vrid_jd = datetime_utc_to_jd_ut(datetime(2026, 7, 13, 12, 0, tzinfo=UTC))
    bal_jd = datetime_utc_to_jd_ut(datetime(2026, 8, 14, 12, 0, tzinfo=UTC))
    sun_v = engine.calculate_planet_position(
        vrid_jd, PlanetBody.SUN, ayanamsa=Ayanamsa.LAHIRI, node_type=NodeType.TRUE
    )
    jup_v = engine.calculate_planet_position(
        vrid_jd, PlanetBody.JUPITER, ayanamsa=Ayanamsa.LAHIRI, node_type=NodeType.TRUE
    )
    ven_v = engine.calculate_planet_position(
        vrid_jd, PlanetBody.VENUS, ayanamsa=Ayanamsa.LAHIRI, node_type=NodeType.TRUE
    )
    _, g_vrid_real, _, _ = assess_planetary_balatva_vriddhatva(
        jd_ut=vrid_jd,
        sun_lon=sun_v.longitude,
        jup_lon=jup_v.longitude,
        ven_lon=ven_v.longitude,
        ven_retro=ven_v.is_retrograde,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
        engine=engine,
    )
    assert g_vrid_real is True

    sun_b = engine.calculate_planet_position(
        bal_jd, PlanetBody.SUN, ayanamsa=Ayanamsa.LAHIRI, node_type=NodeType.TRUE
    )
    jup_b = engine.calculate_planet_position(
        bal_jd, PlanetBody.JUPITER, ayanamsa=Ayanamsa.LAHIRI, node_type=NodeType.TRUE
    )
    ven_b = engine.calculate_planet_position(
        bal_jd, PlanetBody.VENUS, ayanamsa=Ayanamsa.LAHIRI, node_type=NodeType.TRUE
    )
    g_bal_real, _, _, _ = assess_planetary_balatva_vriddhatva(
        jd_ut=bal_jd,
        sun_lon=sun_b.longitude,
        jup_lon=jup_b.longitude,
        ven_lon=ven_b.longitude,
        ven_retro=ven_b.is_retrograde,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
        engine=engine,
    )
    assert g_bal_real is True

    # 3. Complete 1..30 explicit Masa Shunya tables across all 12 months
    assert len(MASA_SHUNYA_TITHIS) == 12
    assert len(MASA_SHUNYA_NAKSHATRAS) == 12
    assert len(MASA_SHUNYA_LAGNAS) == 12
    masa_shunya = evaluate_macro_calendar_layer(
        rule=get_event_rule(MuhurtaEventType.MARRIAGE),
        lunar_info=lunar_vaishakha,
        tithi_number=27,  # Krishna Dwadashi in Vaishakha
        sun_longitude=40.0,
        jupiter_longitude=90.0,
        venus_longitude=110.0,
        venus_is_retrograde=False,
        moon_nakshatra_number=15,  # Swati in Vaishakha
    )
    assert masa_shunya.masa_shunya_tithi is True
    assert masa_shunya.masa_shunya_nakshatra is True
    assert any("Dual Masa Shunya" in m for m in masa_shunya.fatal_reasons)


@pytest.mark.unit
def test_m5_panchanga_opening_yogas_bhadra_vasa_blemishes_and_siddhi_yogas() -> None:
    rohini = next(n for n in [NAKSHATRA_NATURE_MAP] for _ in [1])  # keep import used
    del rohini
    from src.astro_engine.vedic.constants import NAKSHATRAS

    rohini_meta = NAKSHATRAS[3]  # Rohini (#4)
    purn_meta = NAKSHATRAS[6]  # Punarvasu (#7)
    shrav_meta = NAKSHATRAS[21]  # Shravana (#22)
    gen_rule = get_event_rule(MuhurtaEventType.GENERAL_AUSPICIOUS)
    mar_rule = get_event_rule(MuhurtaEventType.MARRIAGE)
    gold_rule = get_event_rule(MuhurtaEventType.GOLD_JEWELRY)

    # 1. Shula Yoga: first 5 Ghatis (120m) fatal; after 120m caution only
    shula_early = evaluate_panchanga_shuddhi_layer(
        rule=gen_rule,
        vara=Vara.SOMAVARA,
        tithi_number=5,
        tithi_name="Panchami",
        paksha=Paksha.SHUKLA,
        nakshatra=rohini_meta,
        yoga_number=9,
        yoga_name="Shula",
        karana_name="Bava",
        yoga_elapsed_minutes=90.0,
    )
    assert any("initial 5 Ghatis" in m for m in shula_early.fatal_reasons)

    shula_late = evaluate_panchanga_shuddhi_layer(
        rule=gen_rule,
        vara=Vara.SOMAVARA,
        tithi_number=5,
        tithi_name="Panchami",
        paksha=Paksha.SHUKLA,
        nakshatra=rohini_meta,
        yoga_number=9,
        yoga_name="Shula",
        karana_name="Bava",
        yoga_elapsed_minutes=150.0,
    )
    assert not shula_late.fatal_reasons
    assert any("Post-opening-Ghati" in m for m in shula_late.caution_reasons)

    # 2. Bhadra Vasa classification & rules
    assert classify_bhadra_vasa(Rashi.CANCER) == "mrityuloka"
    assert classify_bhadra_vasa(Rashi.ARIES) == "swarga"
    assert classify_bhadra_vasa(Rashi.LIBRA) == "patala"

    bhadra_earth = evaluate_panchanga_shuddhi_layer(
        rule=gen_rule,
        vara=Vara.SOMAVARA,
        tithi_number=5,
        tithi_name="Panchami",
        paksha=Paksha.SHUKLA,
        nakshatra=rohini_meta,
        yoga_number=4,
        yoga_name="Saubhagya",
        karana_name="Vishti",
        moon_rashi=Rashi.AQUARIUS,
    )
    assert bhadra_earth.bhadra_vasa == "mrityuloka"
    assert any("Mrityuloka" in m for m in bhadra_earth.fatal_reasons)

    bhadra_swarga_gen = evaluate_panchanga_shuddhi_layer(
        rule=gen_rule,
        vara=Vara.SOMAVARA,
        tithi_number=5,
        tithi_name="Panchami",
        paksha=Paksha.SHUKLA,
        nakshatra=rohini_meta,
        yoga_number=4,
        yoga_name="Saubhagya",
        karana_name="Vishti",
        moon_rashi=Rashi.TAURUS,
    )
    assert bhadra_swarga_gen.bhadra_vasa == "swarga"
    assert not bhadra_swarga_gen.fatal_reasons
    assert any("Swarga" in m for m in bhadra_swarga_gen.caution_reasons)

    # 3. Canonical Dagdha, Visha, Avama, Yugadi/Manvadi (Akshaya Tritiya), Dhanishta Panchaka
    assert DAGDHA_YOGA_TITHIS[Vara.GURUVARA] == 6
    assert VISHA_YOGA_TITHIS[Vara.BUDHAVARA] == 2
    assert len(SIDDHA_YOGA_TITHIS) == 7

    akshaya_gold = evaluate_panchanga_shuddhi_layer(
        rule=gold_rule,
        vara=Vara.GURUVARA,
        tithi_number=3,
        tithi_name="Tritiya",
        paksha=Paksha.SHUKLA,
        nakshatra=rohini_meta,
        yoga_number=4,
        yoga_name="Saubhagya",
        karana_name="Taitila",
        amanta_masa="Vaishakha",
        moon_rashi=Rashi.TAURUS,
    )
    assert akshaya_gold.is_yugadi_manvadi is True
    assert not akshaya_gold.caution_reasons  # Gold stays auspicious on Akshaya Tritiya

    akshaya_mar = evaluate_panchanga_shuddhi_layer(
        rule=mar_rule,
        vara=Vara.GURUVARA,
        tithi_number=3,
        tithi_name="Tritiya",
        paksha=Paksha.SHUKLA,
        nakshatra=rohini_meta,
        yoga_number=4,
        yoga_name="Saubhagya",
        karana_name="Taitila",
        amanta_masa="Vaishakha",
        moon_rashi=Rashi.TAURUS,
    )
    assert akshaya_mar.is_yugadi_manvadi is True
    assert any("Yugadi/Manvadi" in m for m in akshaya_mar.caution_reasons)

    dhanishta_gp = evaluate_panchanga_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.GRIHA_PRAVESH),
        vara=Vara.GURUVARA,
        tithi_number=5,
        tithi_name="Panchami",
        paksha=Paksha.SHUKLA,
        nakshatra=shrav_meta,
        yoga_number=4,
        yoga_name="Saubhagya",
        karana_name="Bava",
        moon_rashi=Rashi.AQUARIUS,
        moon_longitude=305.0,
        is_avama_tithi=True,
    )
    assert dhanishta_gp.is_dhanishta_panchaka is True
    assert dhanishta_gp.is_avama_tithi is True
    assert "Siddha Yoga" in dhanishta_gp.special_yogas

    # Tripushkara & Dwipushkara Detection (Sunday + Bhadra Tithi #2 + Punarvasu #7)
    yogas_tri = detect_special_panchang_yogas(
        vara=Vara.RAVIVARA,
        tithi_number=2,
        nakshatra_number=purn_meta.number,
        rule=gold_rule,
    )
    assert "Tripushkara Yoga (3x Prosperity)" in yogas_tri
    yogas_dwi = detect_special_panchang_yogas(
        vara=Vara.RAVIVARA,
        tithi_number=17,
        nakshatra_number=5,  # Mrigashira
        rule=gold_rule,
    )
    assert "Dwipushkara Yoga (2x Prosperity)" in yogas_dwi


@pytest.mark.unit
def test_m5_tarabala_paryaya_bala_traya_and_primary_partner_role() -> None:
    # Natal Moon Ashwini (#1, Aries 10 deg)
    partner_a = NatalCompatibilityInput(
        natal_moon_longitude=10.0,
        natal_lagna_rashi=Rashi.LEO,
        label="Partner A",
    )
    # 1st Paryaya Vipat (Bharani=2, Krittika=3 -> distance 2 -> Tara 3, Paryaya 1) -> REJECTED
    p1 = evaluate_partner_compatibility(
        natal=partner_a,
        muhurta_moon_longitude=30.0,  # Krittika (#3)
        jupiter_longitude=65.0,  # Gemini (H3 from Aries = moderate)
        sun_longitude=10.0,  # Aries (H1 from Aries = moderate)
    )
    assert p1.tarabala_paryaya == 1
    assert p1.tara_status == "rejected"
    assert p1.fatal_reasons

    # 2nd Paryaya Vipat (Uttara Phalguni #12 -> step 11 -> Paryaya 2, Tara 3) -> CAUTION
    p2 = evaluate_partner_compatibility(
        natal=partner_a,
        muhurta_moon_longitude=155.0,  # U.Phalguni #12, Virgo (H6 good Chandra)
        jupiter_longitude=65.0,
        sun_longitude=10.0,
    )
    assert p2.tarabala_paryaya == 2
    assert p2.tara_status == "caution"
    assert not p2.fatal_reasons

    # 3rd Paryaya Vipat (Uttara Ashadha #21 -> step 20 -> Paryaya 3, Tara 3) -> CAUTION
    p3 = evaluate_partner_compatibility(
        natal=partner_a,
        muhurta_moon_longitude=275.0,  # U.Ashadha #21, Capricorn (H10 good Chandra)
        jupiter_longitude=65.0,
        sun_longitude=10.0,
    )
    assert p3.tarabala_paryaya == 3
    assert p3.tara_status == "caution"
    assert not p3.fatal_reasons

    # Bala Traya + primary_partner_role swap ("bride" vs "groom")
    # Partner A Moon Aries; Partner B Moon Taurus (58°); Sun in Aries -> H1 from A (moderate), H12 from B (weak!)
    partner_b = NatalCompatibilityInput(
        natal_moon_longitude=58.0,
        natal_lagna_rashi=Rashi.VIRGO,
        label="Partner B",
    )
    audit_a = evaluate_partner_compatibility(
        natal=partner_a,
        muhurta_moon_longitude=10.0,
        jupiter_longitude=75.0,  # H3 from Aries (moderate), H2 from Taurus (good)
        sun_longitude=10.0,  # H1 from Aries (moderate), H12 from Taurus (weak)
    )
    audit_b = evaluate_partner_compatibility(
        natal=partner_b,
        muhurta_moon_longitude=10.0,
        jupiter_longitude=75.0,
        sun_longitude=10.0,
    )
    bt_bride_first, f_b, c_b = evaluate_bala_traya(
        rule=get_event_rule(MuhurtaEventType.MARRIAGE),
        compatibilities=(audit_a, audit_b),
        primary_partner_role="bride",
    )
    assert bt_bride_first is not None and not f_b
    assert bt_bride_first.guru_bala_partner == "Partner A"
    assert bt_bride_first.surya_bala_partner == "Partner B"
    assert bt_bride_first.surya_bala_status == "weak"
    assert any("Surya Bala" in m for m in c_b)

    bt_groom_first, _, c_g = evaluate_bala_traya(
        rule=get_event_rule(MuhurtaEventType.MARRIAGE),
        compatibilities=(audit_a, audit_b),
        primary_partner_role="groom",
    )
    assert bt_groom_first is not None
    assert bt_groom_first.guru_bala_partner == "Partner B"
    assert bt_groom_first.surya_bala_partner == "Partner A"
    assert bt_groom_first.surya_bala_status == "moderate"
    assert not c_g  # Partner B Guru in H2 good & Partner A Surya in H1 moderate!

    # Also verify real April/May 2026 Taurus Groom Adhama Surya Bala cautions
    t_res = find_sumuhurtam(
        event_type=MuhurtaEventType.MARRIAGE,
        from_date=date(2026, 4, 28),
        to_date=date(2026, 5, 9),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        primary_natal=partner_a,
        secondary_natal=partner_b,
        engine=EphemerisEngine(EPHE_DIR),
    )
    assert t_res.windows
    assert all(w.verdict == MuhurtaVerdict.CAUTION for w in t_res.windows)
    assert any("Adhama Surya Bala" in c for c in t_res.windows[0].cautions)


@pytest.mark.unit
def test_m5_lagna_visha_ghatika_sankramana_tithi_gandanta_mahadoshas_and_dosha_bhanga() -> None:
    engine = EphemerisEngine(EPHE_DIR)

    # 1. Canonical Rasi Visha Ghatika across all 12 signs
    assert len(RASI_VISHA_GHATIKA_BANDS) == 12
    assert find_lagna_tyajya_band(1.5) == "0°00'-3°00'"  # Aries
    assert find_lagna_tyajya_band(75.0) == "13°30'-16°30'"  # Gemini
    assert find_lagna_tyajya_band(118.5) == "27°00'-30°00'"  # Cancer
    assert find_lagna_tyajya_band(10.0) is None

    # 2. 2026-05-14 Vrishabha Sankranti -> 16-Ghati Surya Sankramana excluded by default
    sk_res = find_sumuhurtam(
        event_type=MuhurtaEventType.GENERAL_AUSPICIOUS,
        from_date=date(2026, 5, 14),
        to_date=date(2026, 5, 15),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(include_rejected_windows=True),
        engine=engine,
    )
    assert any(w.scorecard.layer_5_mahadosha.sankranti_16_ghati for w in sk_res.windows)
    assert any(w.scorecard.layer_5_mahadosha.lagna_tyajya for w in sk_res.windows)

    # 3. Layer 5 mathematical Doshas: Krura Samyuta (#18), Papashadvarga (#9), Mahapata (#20), Ekargala (#17)
    planets_m5 = _clean_planets_dict(Rashi.TAURUS)
    # Cluster Sun + malefics in Taurus (45°) so both Sun & Saturn/Rahu/Ketu hit Taurus D1 & Varga Lagnas,
    # and Moon within +/-1 Nakshatra of Sun (#18 Krura Samyuta)
    planets_m5[PlanetBody.SUN] = 45.0
    planets_m5[PlanetBody.MOON] = 46.0
    planets_m5[PlanetBody.SATURN] = 45.1
    planets_m5[PlanetBody.RAHU] = 45.2
    planets_m5[PlanetBody.MARS] = 45.3
    m5_audit = evaluate_mahadosha_layer(
        lagna_longitude=45.0,
        planet_longitudes=planets_m5,
        yoga_name="Atiganda",
        period="day",
        equatorial_declinations={PlanetBody.SUN: 18.2, PlanetBody.MOON: 17.9},
        in_tithi_gandanta=True,
    )
    assert m5_audit.krura_samyuta is True
    assert m5_audit.papashadvarga is True and m5_audit.papashadvarga_count == 6
    assert m5_audit.mahapata_dosha is True
    assert m5_audit.ekargala_dosha is True
    assert m5_audit.tithi_gandanta is True
    assert {"#18 Krura Samyuta", "#20 Mahapata", "#17 Ekargala", "Tithi Gandanta"}.issubset(
        set(m5_audit.mahadosha_flags)
    )

    # Nighttime Atiganda -> NOT Ekargala
    m5_night = evaluate_mahadosha_layer(
        lagna_longitude=45.0,
        planet_longitudes=_clean_planets_dict(Rashi.TAURUS),
        yoga_name="Atiganda",
        period="night",
    )
    assert m5_night.ekargala_dosha is False

    # 4. Dosha Bhanga: non-Marriage Chandrashtama Parihara (Shukla + Benefic D9 + clean Tarabala)
    # Taurus 8° (38.0) rises Pisces D9; zero malefics occupy Pisces D9; Moon Taurus 15° (45.0) = Taurus D9 (benefic)
    clean_p = {
        PlanetBody.SUN: 165.0,  # Virgo H5 (keeps 2nd Dhana Bhava free of malefics for Gold test)
        PlanetBody.MOON: 45.0,  # Taurus 15° -> D9 Taurus (benefic)
        PlanetBody.MARS: 312.0,  # Aquarius H10 (D9 Capricorn)
        PlanetBody.MERCURY: 82.0,  # Gemini H2
        PlanetBody.JUPITER: 38.5,  # Taurus H1 (Benefic in Lagna)
        PlanetBody.VENUS: 138.0,  # Leo H4 (Kendra benefic)
        PlanetBody.SATURN: 341.0,  # Pisces H11 (D9 Cancer)
        PlanetBody.RAHU: 280.0,  # Capricorn H9 (D9 Aries)
        PlanetBody.KETU: 100.0,  # Cancer H3 (D9 Cancer)
    }
    natal_libra = PartnerCompatibilityAudit(
        label="Primary",
        natal_moon_nakshatra_number=14,
        natal_moon_rashi=Rashi.LIBRA,
        natal_lagna_rashi=Rashi.SAGITTARIUS,
        tara_number=2,
        tara_name="Sampat",
        tara_status="good",
        moon_house_from_natal_moon=8,
        chandrabala_status="rejected",
        is_ashtama_lagna_from_natal_lagna=False,
        is_ashtama_lagna_from_natal_moon=False,
        fatal_reasons=("Chandrashtama (Moon in 8th from natal Moon) for Primary",),
        caution_reasons=(),
        tarabala_paryaya=2,
    )
    from src.astro_engine.vedic.constants import NAKSHATRAS

    macro_clean = evaluate_macro_calendar_layer(
        rule=get_event_rule(MuhurtaEventType.GOLD_JEWELRY),
        lunar_info=LunarCalendarInfo(
            amanta_masa="Vaishakha",
            purnimanta_masa="Vaishakha",
            is_adhika_masa=False,
            ayana="Uttarayana",
            ritu="Vasanta",
            sun_rashi=Rashi.GEMINI,
            moon_rashi=Rashi.TAURUS,
            shaka_samvat=1948,
            vikram_samvat=2083,
            samvatsara="Parabhava",
        ),
        tithi_number=5,
        sun_longitude=75.0,
        jupiter_longitude=38.5,
        venus_longitude=138.0,
        venus_is_retrograde=False,
    )
    panch_shukla = evaluate_panchanga_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.GOLD_JEWELRY),
        vara=Vara.GURUVARA,
        tithi_number=5,
        tithi_name="Panchami",
        paksha=Paksha.SHUKLA,
        nakshatra=NAKSHATRAS[3],
        yoga_number=4,
        yoga_name="Saubhagya",
        karana_name="Bava",
        moon_rashi=Rashi.TAURUS,
    )
    lagna_clean = evaluate_lagna_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.GOLD_JEWELRY),
        lagna_longitude=38.0,
        planet_longitudes=clean_p,
        vara=Vara.GURUVARA,
        tithi_number=5,
        nakshatra_number=4,
    )
    mahad_clean = evaluate_mahadosha_layer(lagna_longitude=38.0, planet_longitudes=clean_p)
    boosters_sample = MicroTimingBoosters(
        pushkara_navamsha=PushkaraNavamshaInfo(False, Rashi.TAURUS, None, None, None),
        pushkara_bhaga=PushkaraBhagaInfo(False, None),
        abhijit_overlap=False,
        abhijit_avoided_wednesday=False,
        choghadiya_name="Shubh",
        choghadiya_quality="auspicious",
        hora_lord=PlanetBody.JUPITER,
        hora_aligned=True,
        booster_labels=("Shubh Choghadiya",),
    )

    v_gold, c_gold, d_gold, _, db_gold = classify_window_verdict_with_bhanga(
        macro=macro_clean,
        panchanga=panch_shukla,
        compatibilities=(natal_libra,),
        lagna=lagna_clean,
        mahadosha=mahad_clean,
        boosters=boosters_sample,
        rule=get_event_rule(MuhurtaEventType.GOLD_JEWELRY),
        planet_longitudes=clean_p,
    )
    assert v_gold == MuhurtaVerdict.CAUTION
    assert not d_gold
    assert any(db.code == "DB_WAXING_BENEFIC_D9_CHANDRASHTAMA" for db in db_gold)
    assert any("Parihara" in msg for msg in c_gold)

    # Strict Ceiling: same profile on MARRIAGE must NOT apply Chandrashtama Parihara
    v_mar, _, d_mar, _, db_mar = classify_window_verdict_with_bhanga(
        macro=macro_clean,
        panchanga=panch_shukla,
        compatibilities=(natal_libra,),
        lagna=lagna_clean,
        mahadosha=mahad_clean,
        boosters=boosters_sample,
        rule=get_event_rule(MuhurtaEventType.MARRIAGE),
        planet_longitudes=clean_p,
    )
    assert v_mar == MuhurtaVerdict.NOT_CONSIDERABLE
    assert d_mar
    assert db_mar == ()


@pytest.mark.unit
def test_m6_group_a_9_yogas_tithis_abujha_agnivasa_and_strict_purohita() -> None:
    from src.astro_engine.vedic.constants import NAKSHATRAS

    gen_rule = get_event_rule(MuhurtaEventType.GENERAL_AUSPICIOUS)
    mar_rule = get_event_rule(MuhurtaEventType.MARRIAGE)
    veh_rule = get_event_rule(MuhurtaEventType.NEW_VEHICLE)
    gold_rule = get_event_rule(MuhurtaEventType.GOLD_JEWELRY)
    rohini = NAKSHATRAS[3]

    # 1. All 9 Nitya Yogas opening-Ghati & Parigha 50% slicing logic
    for y_num, y_name, early_m, late_m in (
        (1, "Vishkambha", 60.0, 80.0),
        (6, "Atiganda", 120.0, 150.0),
        (9, "Shula", 100.0, 130.0),
        (10, "Ganda", 140.0, 150.0),
        (13, "Vyaghata", 200.0, 220.0),
        (15, "Vajra", 70.0, 80.0),
        (19, "Parigha", 600.0, 800.0),
    ):
        early = evaluate_panchanga_shuddhi_layer(
            rule=gen_rule,
            vara=Vara.SOMAVARA,
            tithi_number=5,
            tithi_name="Panchami",
            paksha=Paksha.SHUKLA,
            nakshatra=rohini,
            yoga_number=y_num,
            yoga_name=y_name,
            karana_name="Bava",
            yoga_elapsed_minutes=early_m,
            yoga_duration_minutes=1440.0,
        )
        late = evaluate_panchanga_shuddhi_layer(
            rule=gen_rule,
            vara=Vara.SOMAVARA,
            tithi_number=5,
            tithi_name="Panchami",
            paksha=Paksha.SHUKLA,
            nakshatra=rohini,
            yoga_number=y_num,
            yoga_name=y_name,
            karana_name="Bava",
            yoga_elapsed_minutes=late_m,
            yoga_duration_minutes=1440.0,
        )
        assert early.fatal_reasons, f"{y_name} opening portion must be fatal"
        assert not late.fatal_reasons and late.caution_reasons, f"{y_name} post-cutoff must survive"

    # Past-cutoff daytime Yoga clears #17 Ekargala cleanly
    assert (
        evaluate_mahadosha_layer(
            lagna_longitude=45.0,
            planet_longitudes=_clean_planets_dict(Rashi.TAURUS),
            yoga_name="Vyaghata",
            period="day",
            past_yoga_opening_cutoff=True,
        ).ekargala_dosha
        is False
    )

    # 2. Prathama (1, 16) & Ashtami (8, 23) rules + Ugadi/Bali waiver + Abujha + Dhanteras
    assert (
        detect_abujha_muhurta(amanta_masa="Chaitra", purnimanta_masa="Chaitra", tithi_number=1)
        == "Ugadi / Gudi Padwa"
    )
    assert (
        detect_abujha_muhurta(amanta_masa="Vaishakha", purnimanta_masa="Vaishakha", tithi_number=3)
        == "Akshaya Tritiya"
    )
    assert (
        detect_abujha_muhurta(amanta_masa="Ashwin", purnimanta_masa="Ashwin", tithi_number=10)
        == "Vijayadashami / Dussehra"
    )
    assert (
        detect_abujha_muhurta(
            amanta_masa="Kartika", purnimanta_masa="Kartika", tithi_number=1, is_morning_half=True
        )
        == "Bali Pratipada"
    )
    assert (
        detect_abujha_muhurta(amanta_masa="Ashwin", purnimanta_masa="Kartika", tithi_number=28)
        == "Dhanteras (Dhanatrayodashi)"
    )

    ugadi_ok = evaluate_panchanga_shuddhi_layer(
        rule=gen_rule,
        vara=Vara.GURUVARA,
        tithi_number=1,
        tithi_name="Pratipada",
        paksha=Paksha.SHUKLA,
        nakshatra=NAKSHATRAS[25],  # U.Bhadrapada
        yoga_number=24,
        yoga_name="Shukla",
        karana_name="Bava",
        amanta_masa="Chaitra",
        purnimanta_masa="Chaitra",
    )
    assert ugadi_ok.abujha_muhurta == "Ugadi / Gudi Padwa"
    assert "Abujha Muhurta: Ugadi / Gudi Padwa" in ugadi_ok.special_yogas
    assert not ugadi_ok.fatal_reasons  # Prathama waived on Ugadi

    # Non-Abujha Prathama & Shukla Ashtami rejected; Krishna Ashtami (23) cautions standard & rejects strict
    k8_std = evaluate_panchanga_shuddhi_layer(
        rule=veh_rule,
        vara=Vara.SOMAVARA,
        tithi_number=23,
        tithi_name="Ashtami",
        paksha=Paksha.KRISHNA,
        nakshatra=rohini,
        yoga_number=4,
        yoga_name="Saubhagya",
        karana_name="Bava",
        strictness_mode="standard",
    )
    k8_strict = evaluate_panchanga_shuddhi_layer(
        rule=veh_rule,
        vara=Vara.SOMAVARA,
        tithi_number=23,
        tithi_name="Ashtami",
        paksha=Paksha.KRISHNA,
        nakshatra=rohini,
        yoga_number=4,
        yoga_name="Saubhagya",
        karana_name="Bava",
        strictness_mode="strict_purohita",
    )
    assert not k8_std.fatal_reasons and any("Ashtami" in c for c in k8_std.caution_reasons)
    assert any("Ashtami" in f for f in k8_strict.fatal_reasons)

    # 3. Agnivasa formula & Parihara
    # Sunday(1) + Tithi 2 + 1 = 4 -> 0 (prithvi); Monday(2) + Tithi 4 + 1 = 7 -> 3 (prithvi);
    # Sunday(1) + Tithi 3 + 1 = 5 -> 1 (akasha); Sunday(1) + Tithi 4 + 1 = 6 -> 2 (patala)
    assert compute_agnivasa(2, Vara.RAVIVARA) == "prithvi"
    assert compute_agnivasa(3, Vara.RAVIVARA) == "akasha"
    assert compute_agnivasa(4, Vara.RAVIVARA) == "patala"
    assert (
        evaluate_panchanga_shuddhi_layer(
            rule=mar_rule,
            vara=Vara.SOMAVARA,
            tithi_number=5,
            tithi_name="Panchami",
            paksha=Paksha.SHUKLA,
            nakshatra=rohini,
            yoga_number=4,
            yoga_name="Saubhagya",
            karana_name="Bava",
        ).agnivasa_exempted_by_shastra
        is True
    )

    # 4. Strict Purohita mode escalations (Swarga Vishti + 2nd Paryaya Tara + 4th Chandrabala)
    swarga_strict = evaluate_panchanga_shuddhi_layer(
        rule=gold_rule,
        vara=Vara.GURUVARA,
        tithi_number=5,
        tithi_name="Panchami",
        paksha=Paksha.SHUKLA,
        nakshatra=rohini,
        yoga_number=4,
        yoga_name="Saubhagya",
        karana_name="Vishti",
        moon_rashi=Rashi.TAURUS,
        strictness_mode="strict_purohita",
    )
    assert swarga_strict.fatal_reasons

    partner = NatalCompatibilityInput(10.0, Rashi.LEO, "Native")  # Ashwini #1, Aries Moon
    strict_tara_chandra = evaluate_partner_compatibility(
        natal=partner,
        muhurta_moon_longitude=155.0,  # U.Phalguni #12 -> 2nd Paryaya Vipat (3), Virgo H6
        event_type=MuhurtaEventType.GENERAL_AUSPICIOUS,
        strictness_mode="strict_purohita",
    )
    assert strict_tara_chandra.tara_status == "rejected"
    strict_h4_chandra = evaluate_partner_compatibility(
        natal=partner,
        muhurta_moon_longitude=100.0,  # Cancer H4 from Aries
        event_type=MuhurtaEventType.GENERAL_AUSPICIOUS,
        strictness_mode="strict_purohita",
    )
    assert strict_h4_chandra.chandrabala_status == "rejected"


@pytest.mark.unit
def test_m6_karaka_health_lagna_lord_dusthana_and_event_deepening() -> None:
    from src.astro_engine.vedic.constants import NAKSHATRAS

    engine = EphemerisEngine(EPHE_DIR)

    # 1. Karaka Health reusing evaluate_all_dignities + detect_neecha_bhanga_reasons
    # Business Opening: Mercury debilitated in Pisces WITHOUT NB -> fatal; WITH Jupiter in H1 Kendra -> NB passes + Budha Vakri Caution!
    biz_rule = get_event_rule(MuhurtaEventType.BUSINESS_OPENING)
    planets_nb = _clean_planets_dict(Rashi.GEMINI)
    planets_nb[PlanetBody.MERCURY] = 345.0  # Pisces H10 (debilitated)
    planets_nb[PlanetBody.JUPITER] = (
        75.0  # Gemini H1 (Pisces lord in Lagna Kendra -> Neecha Bhanga!)
    )
    planets_nb[PlanetBody.SUN] = 15.0  # Aries (far from Mercury -> non-combust)
    speeds_rx = dict.fromkeys(planets_nb, 1.0)
    speeds_rx[PlanetBody.MERCURY] = -0.8
    macro_biz_nb = evaluate_macro_calendar_layer(
        rule=biz_rule,
        lunar_info=_baseline_lunar(),
        tithi_number=5,
        sun_longitude=15.0,
        jupiter_longitude=75.0,
        venus_longitude=138.0,
        venus_is_retrograde=False,
        planet_longitudes=planets_nb,
        planet_speeds=speeds_rx,
        lagna_rashi=Rashi.GEMINI,
    )
    assert not macro_biz_nb.fatal_reasons
    assert any("Neecha Bhanga" in n for n in macro_biz_nb.karaka_health_notes)
    assert any("Budha Vakri" in c for c in macro_biz_nb.caution_reasons)

    # Without Kendra/Exalter support (Aries Lagna -> Mercury Pisces in H12, Jupiter & Venus in Taurus H2, Moon in Aries H1):
    # Mercury in Pisces is truly debilitated WITHOUT Neecha Bhanga -> fatal!
    planets_no_nb = _clean_planets_dict(Rashi.ARIES)
    planets_no_nb[PlanetBody.MERCURY] = 345.0  # Pisces H12 from Aries
    planets_no_nb[PlanetBody.JUPITER] = 45.0  # Taurus H2 from Aries & Moon
    planets_no_nb[PlanetBody.VENUS] = 50.0  # Taurus H2 from Aries & Moon
    planets_no_nb[PlanetBody.MOON] = 15.0  # Aries H1
    planets_no_nb[PlanetBody.SUN] = 75.0  # Gemini H3 (far from Mercury)
    macro_biz_deb = evaluate_macro_calendar_layer(
        rule=biz_rule,
        lunar_info=_baseline_lunar(),
        tithi_number=5,
        sun_longitude=75.0,
        jupiter_longitude=45.0,
        venus_longitude=50.0,
        venus_is_retrograde=False,
        planet_longitudes=planets_no_nb,
        lagna_rashi=Rashi.ARIES,
    )
    assert any("without Neecha Bhanga" in f for f in macro_biz_deb.fatal_reasons)

    # 2. Lagna Lord Dusthana (6/8/12): Marriage fatal unless Jupiter/Venus in H1 mitigates; non-strict cautions
    mar_rule = get_event_rule(MuhurtaEventType.MARRIAGE)
    clean_mar = _clean_planets_dict(Rashi.TAURUS)
    clean_mar[PlanetBody.SUN] = 15.0
    clean_mar[PlanetBody.VENUS] = 195.0  # Libra = H6 from Taurus (Lagna lord in Dusthana H6)
    clean_mar[PlanetBody.KETU] = 105.0  # Cancer H3
    clean_mar[PlanetBody.JUPITER] = 45.0  # Taurus = H1 (Jupiter occupying Lagna!)
    lagna_ll_h6 = evaluate_lagna_shuddhi_layer(
        rule=mar_rule,
        lagna_longitude=40.0,
        planet_longitudes=clean_mar,
        vara=Vara.GURUVARA,
        tithi_number=5,
        nakshatra_number=4,
    )
    assert lagna_ll_h6.lagna_lord_house == 6
    assert any(r.startswith("Lagna lord Venus weakened") for r in lagna_ll_h6.fatal_reasons)

    # Strict Ceiling Check: if ECLIPSE blackout active, Lagna Lord Dosha Bhanga MUST NOT override it!
    v_ecl, _, disq_ecl, _, db_ecl = classify_window_verdict_with_bhanga(
        macro=MacroCalendarAudit(
            amanta_masa="Vaishakha",
            purnimanta_masa="Vaishakha",
            sun_rashi=Rashi.ARIES,
            is_adhika_masa=False,
            is_kharmas=False,
            is_chaturmas=False,
            is_pitru_paksha=False,
            guru_moudhya=False,
            shukra_moudhya=False,
            guru_sun_distance_deg=60.0,
            shukra_sun_distance_deg=180.0,
            active_flags=("Eclipse Blackout (±3d)",),
            fatal_reasons=("Eclipse Blackout (±3d)",),
            caution_reasons=(),
            eclipse_blackout=True,
        ),
        panchanga=evaluate_panchanga_shuddhi_layer(
            rule=mar_rule,
            vara=Vara.GURUVARA,
            tithi_number=5,
            tithi_name="Panchami",
            paksha=Paksha.SHUKLA,
            nakshatra=NAKSHATRAS[3],
            yoga_number=4,
            yoga_name="Saubhagya",
            karana_name="Bava",
        ),
        compatibilities=(),
        lagna=lagna_ll_h6,
        mahadosha=evaluate_mahadosha_layer(lagna_longitude=40.0, planet_longitudes=clean_mar),
        boosters=MicroTimingBoosters(
            PushkaraNavamshaInfo(False, Rashi.TAURUS, None, None, None),
            PushkaraBhagaInfo(False, None),
            False,
            False,
            "Shubh",
            "auspicious",
            PlanetBody.JUPITER,
            True,
            (),
        ),
        rule=mar_rule,
        planet_longitudes=clean_mar,
    )
    assert v_ecl == MuhurtaVerdict.NOT_CONSIDERABLE
    assert not db_ecl and disq_ecl

    # 3. Marriage deepening: Vivaha Masa, Simhastha Guru, Latta Dosha, Jamitra 7th from Moon
    assert is_simhastha_guru_longitude(121.0) is True
    assert is_simhastha_guru_longitude(119.0) is False
    latta_lbls, latta_mal, _ = compute_latta_hits(
        moon_nakshatra_number=12,
        planet_longitudes={PlanetBody.SUN: 1.0},  # Ashwini #1 + 12 = #12 U.Phalguni!
    )
    assert latta_lbls and PlanetBody.SUN in latta_mal

    # 4. Griha Pravesh deepening: Kalasha Chakra, Nutan/Jeerna, Door Facing, real 2026 dates
    assert compute_kalasha_chakra_count(1, 6) == 6 and is_kalasha_chakra_clean(6) is True
    assert compute_kalasha_chakra_count(1, 5) == 5 and is_kalasha_chakra_clean(5) is False
    assert is_kalasha_chakra_clean(14) is False and is_kalasha_chakra_clean(22) is True

    # Real 2026-04-29 (Vaishakha T13 Hasta, Kalasha 12 OK, Gemini Dual, pure H4=Moon) yields valid Griha Pravesh windows,
    # while 2026-05-08 (Kalasha 20 NO, Aries Chara / Taurus Ketu H4) is accurately rejected!
    gp_apr = find_sumuhurtam(
        event_type=MuhurtaEventType.GRIHA_PRAVESH,
        from_date=date(2026, 4, 29),
        to_date=date(2026, 5, 8),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(
            door_facing="east",
            strictness_mode="standard",
            methodology_id="legacy_v1_7",
        ),
        engine=engine,
    )
    assert any(w.local_date == date(2026, 4, 29) for w in gp_apr.windows)
    assert not any(w.local_date == date(2026, 5, 8) for w in gp_apr.windows)

    # Dakshinayana Shravana (2026-08-26): blocked in "nutan", allowed in "jeerna"!
    gp_nutan_aug = find_sumuhurtam(
        event_type=MuhurtaEventType.GRIHA_PRAVESH,
        from_date=date(2026, 8, 26),
        to_date=date(2026, 8, 26),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(house_entry_type="nutan", include_rejected_windows=True),
        engine=engine,
    )
    assert gp_nutan_aug.daily_overview[0].best_verdict == MuhurtaVerdict.NOT_CONSIDERABLE
    gp_jeerna_aug = find_sumuhurtam(
        event_type=MuhurtaEventType.GRIHA_PRAVESH,
        from_date=date(2026, 8, 26),
        to_date=date(2026, 8, 26),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(house_entry_type="jeerna"),
        engine=engine,
    )
    assert all(
        w.scorecard.layer_1_macro.griha_pravesh_masa_ok is True for w in gp_jeerna_aug.windows
    )

    # Door facing strictness check on Gemini Lagna (East requires Purna + Sun H8..12)
    east_ok = evaluate_lagna_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.GRIHA_PRAVESH),
        lagna_longitude=40.0,  # Taurus Lagna
        planet_longitudes={
            **_clean_planets_dict(Rashi.TAURUS),
            PlanetBody.SUN: 15.0,  # Aries = H12 (in 8..12!)
            PlanetBody.KETU: 105.0,  # Cancer H3
        },
        vara=Vara.BUDHAVARA,
        tithi_number=5,  # Purna!
        nakshatra_number=4,
        door_facing="east",
    )
    assert east_ok.door_facing_alignment == "aligned"
    east_bad_strict = evaluate_lagna_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.GRIHA_PRAVESH),
        lagna_longitude=40.0,
        planet_longitudes={
            **_clean_planets_dict(Rashi.TAURUS),  # Sun in H3 (not in 8..12)
            PlanetBody.KETU: 105.0,
        },
        vara=Vara.BUDHAVARA,
        tithi_number=5,
        nakshatra_number=4,
        door_facing="east",
        strictness_mode="strict_purohita",
    )
    assert east_bad_strict.door_facing_alignment == "mismatch"
    assert east_bad_strict.fatal_reasons

    # 5. New Vehicle: 13 stars, 7 Lagnas, & Janma Tara acceptable (non-fatal)
    veh_rule = get_event_rule(MuhurtaEventType.NEW_VEHICLE)
    assert len(veh_rule.allowed_nakshatras) == 13
    assert 12 not in veh_rule.allowed_nakshatras
    assert (
        evaluate_partner_compatibility(
            natal=NatalCompatibilityInput(10.0, Rashi.LEO, "Owner"),
            muhurta_moon_longitude=10.0,
            event_type=MuhurtaEventType.NEW_VEHICLE,
        ).tara_status
        == "good"
    )
    assert (
        evaluate_partner_compatibility(
            natal=NatalCompatibilityInput(10.0, Rashi.LEO, "Bride"),
            muhurta_moon_longitude=10.0,
            event_type=MuhurtaEventType.MARRIAGE,
        ).tara_status
        == "rejected"
    )

    # 6. Land & Property: Bhumi Shayana + Sankranti Day count
    bhumi_sleep = evaluate_panchanga_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.LAND_PROPERTY),
        vara=Vara.GURUVARA,
        tithi_number=5,
        tithi_name="Panchami",
        paksha=Paksha.SHUKLA,
        nakshatra=NAKSHATRAS[
            4
        ],  # Mrigashira #5 from Ashwini #1 (0 deg) -> star #5 = Bhumi sleeping!
        yoga_number=4,
        yoga_name="Saubhagya",
        karana_name="Bava",
        sun_longitude=5.0,  # Ashwini #1
        days_since_sankranti=7,
    )
    assert bhumi_sleep.bhumi_shayana_active is True
    assert bhumi_sleep.bhumi_shayana_sankranti_caution is True
    assert any("Bhumi Shayana" in f for f in bhumi_sleep.fatal_reasons)

    # 7. Real 2026-11 Simhastha Guru check on Marriage
    simh_mar = find_sumuhurtam(
        event_type=MuhurtaEventType.MARRIAGE,
        from_date=date(2026, 11, 20),
        to_date=date(2026, 11, 22),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(include_rejected_windows=True),
        engine=engine,
    )
    assert any(w.scorecard.layer_1_macro.simhastha_guru for w in simh_mar.windows)

    # 8. Standalone Abhijit Fallback (real 2026-05-10 New Vehicle daytime) + Land real scan + Marriage non-fallback guarantee
    veh_scan = find_sumuhurtam(
        event_type=MuhurtaEventType.NEW_VEHICLE,
        from_date=date(2026, 5, 10),
        to_date=date(2026, 5, 10),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(daytime_only=True),
        engine=engine,
    )
    assert any(w.is_abhijit_fallback for w in veh_scan.windows)
    land_scan = find_sumuhurtam(
        event_type=MuhurtaEventType.LAND_PROPERTY,
        from_date=date(2026, 4, 20),
        to_date=date(2026, 5, 12),
        location=HYDERABAD,
        iana_timezone="Asia/Kolkata",
        engine=engine,
    )
    assert land_scan.windows
    assert all(
        not w.is_abhijit_fallback
        for w in find_sumuhurtam(
            event_type=MuhurtaEventType.MARRIAGE,
            from_date=date(2026, 5, 8),
            to_date=date(2026, 5, 8),
            location=HYDERABAD,
            iana_timezone="Asia/Kolkata",
            engine=engine,
        ).windows
    )
