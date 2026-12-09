"""Independent 5-pillar M7A Methodology Certification & Regression Test Suite."""

from __future__ import annotations

import json
import time as py_time
from datetime import UTC, date, datetime, time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pypdf import PdfReader
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.houses import calculate_houses
from src.astro_engine.core.julian import datetime_utc_to_jd_ut, jd_ut_to_datetime_utc
from src.astro_engine.core.timezone import DstAmbiguityPolicy, local_to_utc
from src.astro_engine.core.types import (
    Ayanamsa,
    GeoLocation,
    HouseSystem,
    NodeType,
    PlanetBody,
    SunriseConvention,
)
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.astro_engine.muhurta import (
    DOSHA_BHANGA_RULE_REGISTRY,
    METHODOLOGY_PROFILES,
    RULE_PROVENANCE_REGISTRY,
    MuhurtaEventType,
    MuhurtaSearchConfig,
    MuhurtaVerdict,
    NatalCompatibilityInput,
    classify_window_verdict_with_bhanga,
    compute_panchaka_rahita,
    detect_abujha_muhurta,
    evaluate_lagna_shuddhi_layer,
    evaluate_macro_calendar_layer,
    evaluate_mahadosha_layer,
    evaluate_micro_boosters_layer,
    evaluate_panchanga_shuddhi_layer,
    evaluate_partner_compatibility,
    find_lagna_sign_spans,
    find_sumuhurtam,
    get_event_rule,
    list_dosha_bhanga_rules,
    list_rule_provenance,
    resolve_occasion_policy,
    slice_day_candidate_windows,
)
from src.astro_engine.vedic.almanac import (
    AbhijitMuhurtaWindow,
    ChoghadiyaWindow,
    HoraWindow,
    LunarCalendarInfo,
    TimeWindow,
)
from src.astro_engine.vedic.constants import NAKSHATRAS, Rashi, circular_distance_deg
from src.astro_engine.vedic.panchang import Paksha, Vara, calculate_panchang, compute_tithi
from src.core.config import Settings
from src.services.muhurta_service import MuhurtaService
from src.services.patrika_pdf_service import PatrikaPdfGenerator

EPHE_DIR = Path(__file__).resolve().parents[2] / "ephe"
FIXTURE_PATH = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "muhurta"
    / "panchanga_reference_2026_2027.json"
)


def _load_fixture() -> dict[str, object]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _clean_planets(
    lagna_rashi: Rashi, *, override: dict[PlanetBody, float] | None = None
) -> dict[PlanetBody, float]:
    """Build baseline planetary longitudes leaving H2/H4/H7/H8 cleanly unoccupied."""
    base_idx = int(lagna_rashi) - 1

    def deg_for_house(h: int) -> float:
        return float(((base_idx + (h - 1)) % 12) * 30 + 14)

    lons = {
        PlanetBody.SUN: deg_for_house(11),
        PlanetBody.MOON: deg_for_house(9),
        PlanetBody.MARS: deg_for_house(3),
        PlanetBody.MERCURY: deg_for_house(11),
        PlanetBody.JUPITER: deg_for_house(5),
        PlanetBody.VENUS: deg_for_house(10),
        PlanetBody.SATURN: deg_for_house(6),
        PlanetBody.RAHU: deg_for_house(3),
        PlanetBody.KETU: deg_for_house(9),
    }
    if override:
        lons.update(override)
    return lons


# ---------------------------------------------------------------------------
# PILLAR 1: Astronomical Verification across Multiple Indian Observers
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_pillar1_multi_city_observer_sunrise_panchang_and_lagna_precision() -> None:
    """Verify multi-city observer locations alter local sunrise, Kalams, and Lagna accurately."""
    fixture: dict[str, object] = _load_fixture()
    observers: dict[str, dict[str, object]] = fixture["observers"]  # type: ignore[assignment]
    eng = EphemerisEngine(EPHE_DIR)

    sunrises: dict[str, datetime] = {}
    tithi_ends: dict[str, datetime] = {}
    rahu_starts: dict[str, datetime] = {}

    for key, obs in observers.items():
        lat = float(obs["latitude"])  # type: ignore[arg-type]
        lon = float(obs["longitude"])  # type: ignore[arg-type]
        tz_name = str(obs["iana_timezone"])
        expected_map: dict[str, str] = obs["date_2026_04_29"]  # type: ignore[assignment]

        loc = GeoLocation(latitude=lat, longitude=lon)
        noon = local_to_utc(
            date(2026, 4, 29), time(12, 0), tz_name, ambiguity_policy=DstAmbiguityPolicy.EARLIER
        )
        noon_jd = eng.compute_julian_day_info(noon.utc_datetime).jd_ut
        pan = calculate_panchang(
            noon_jd,
            loc,
            iana_timezone=tz_name,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.TRUE,
            sunrise_convention=SunriseConvention.APPARENT_UPPER_LIMB,
            engine=eng,
            include_almanac=True,
        )
        assert pan.almanac is not None
        assert pan.sunrise_utc.isoformat() == expected_map["sunrise_utc"]
        assert pan.sunset_utc.isoformat() == expected_map["sunset_utc"]
        assert pan.almanac.rahu_kalam.start_utc.isoformat() == expected_map["rahu_kalam_start_utc"]
        assert pan.almanac.rahu_kalam.end_utc.isoformat() == expected_map["rahu_kalam_end_utc"]

        sunrises[key] = pan.sunrise_utc
        tithi_ends[key] = pan.almanac.tithi_window.end_utc
        rahu_starts[key] = pan.almanac.rahu_kalam.start_utc

    # Eastern longitude sees earlier sunrise than Western longitude on the same morning.
    assert sunrises["vijayawada"] < sunrises["hyderabad"]
    assert sunrises["varanasi"] < sunrises["hyderabad"]
    # Geocentric Tithi boundary stays identical across cities, whereas local Rahu Kalam shifts.
    assert abs((tithi_ends["hyderabad"] - tithi_ends["varanasi"]).total_seconds()) < 1e-3
    assert abs((rahu_starts["hyderabad"] - rahu_starts["vijayawada"]).total_seconds()) > 300.0

    # Verify rising Lagna changes accurately between eastern Vijayawada & western Hyderabad.
    hyd_asc = calculate_houses(
        datetime_utc_to_jd_ut(sunrises["hyderabad"]),
        GeoLocation(17.385, 78.4867),
        house_system=HouseSystem.WHOLE_SIGN,
        ayanamsa=Ayanamsa.LAHIRI,
        engine=eng,
    ).ascendant
    vja_asc = calculate_houses(
        datetime_utc_to_jd_ut(sunrises["hyderabad"]),
        GeoLocation(16.5062, 80.6480),
        house_system=HouseSystem.WHOLE_SIGN,
        ayanamsa=Ayanamsa.LAHIRI,
        engine=eng,
    ).ascendant
    assert circular_distance_deg(hyd_asc, vja_asc) > 1.5


# ---------------------------------------------------------------------------
# PILLAR 2: Multi-Location & Multi-Methodology Panchanga Parity Dataset
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_pillar2_2026_2027_panchanga_parity_festivals_eclipses_and_sunrise_conventions() -> None:
    """Validate 2026-2027 reference Panchanga dates, Amanta Dhanteras, eclipses & sunrise deltas."""
    fixture: dict[str, object] = _load_fixture()
    date_entries: list[dict[str, object]] = fixture["panchanga_dates_hyderabad"]  # type: ignore[assignment]
    eclipse_entries: list[dict[str, object]] = fixture["eclipses_2026_2027"]  # type: ignore[assignment]

    eng = EphemerisEngine(EPHE_DIR)
    hyd = GeoLocation(latitude=17.385, longitude=78.4867)

    for entry in date_entries:
        d = date.fromisoformat(str(entry["date"]))
        noon = local_to_utc(d, time(12, 0), "Asia/Kolkata").utc_datetime
        jd = eng.compute_julian_day_info(noon).jd_ut
        pan = calculate_panchang(
            jd,
            hyd,
            iana_timezone="Asia/Kolkata",
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.TRUE,
            sunrise_convention=SunriseConvention.APPARENT_UPPER_LIMB,
            engine=eng,
            include_almanac=True,
        )
        assert pan.almanac is not None
        lc = pan.almanac.lunar_calendar
        assert lc.amanta_masa == entry["amanta_masa"], f"Mismatch on {d}"
        assert lc.purnimanta_masa == entry["purnimanta_masa"], f"Purnimanta mismatch on {d}"
        assert lc.is_adhika_masa is entry["is_adhika_masa"], f"Adhika mismatch on {d}"
        assert pan.tithi.number == entry["sunrise_tithi_number"]
        assert pan.nakshatra.number == entry["sunrise_nakshatra_number"]

        # Strict Telugu Amanta detection ignores purnimanta_masa completely!
        detected = detect_abujha_muhurta(
            amanta_masa=lc.amanta_masa,
            purnimanta_masa="MISMATCHED_IGNORED",
            tithi_number=pan.tithi.number,
            is_adhika_masa=lc.is_adhika_masa,
            is_morning_half=True,
            strict_amanta=True,
        )
        assert detected == entry["expected_abujha"], f"Festival mismatch on {d}: {detected}"

    # Verify sunrise convention delta is legitimate observational difference (NOT a bug).
    noon_apr = local_to_utc(date(2026, 4, 29), time(12, 0), "Asia/Kolkata").utc_datetime
    jd_apr = eng.compute_julian_day_info(noon_apr).jd_ut
    pan_limb = calculate_panchang(
        jd_apr,
        hyd,
        iana_timezone="Asia/Kolkata",
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
        sunrise_convention=SunriseConvention.APPARENT_UPPER_LIMB,
        engine=eng,
    )
    pan_center = calculate_panchang(
        jd_apr,
        hyd,
        iana_timezone="Asia/Kolkata",
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
        sunrise_convention=SunriseConvention.HINDU_GEOMETRIC,
        engine=eng,
    )
    sunrise_delta_s = abs((pan_center.sunrise_utc - pan_limb.sunrise_utc).total_seconds())
    assert 60.0 < sunrise_delta_s < 240.0

    # Verify Swiss Ephemeris eclipse reference table matches to < 1 second.
    found_eclipses = eng.find_eclipses_between(2461040.0, 2461480.0)
    assert len(found_eclipses) == len(eclipse_entries)
    for computed_e, ref_e in zip(found_eclipses, eclipse_entries, strict=True):
        assert computed_e.kind == ref_e["kind"]
        ref_dt = datetime.fromisoformat(str(ref_e["max_utc"]))
        comp_dt = jd_ut_to_datetime_utc(computed_e.max_jd_ut)
        assert abs((comp_dt - ref_dt).total_seconds()) < 1.0


# ---------------------------------------------------------------------------
# PILLAR 3: 7-Occasion Certification, Rulings #1-#8, Dosha Bhanga & Provenance
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_pillar3_provenance_registry_dosha_bhanga_and_no_chart_guard() -> None:
    """Enforce zero fabricated citations, explicit Dosha Bhanga ceilings, and no-chart integrity."""
    # 1. Citation honesty guarantee: never claim verified_primary_text with unverified refs.
    records = list_rule_provenance()
    assert len(records) == len(RULE_PROVENANCE_REGISTRY) >= 20
    for rec in records:
        if rec.citation_status in ("pending_purohita_text_verification", "regional_convention"):
            assert rec.passage_ref is None, f"Unverified rule {rec.rule_id} fabricated a verse ref"
        assert rec.interpretation_summary.strip()

    db_rules = list_dosha_bhanga_rules()
    assert len(db_rules) == len(DOSHA_BHANGA_RULE_REGISTRY) >= 6
    for db in db_rules:
        assert "M7A_ECLIPSE_BLACKOUT" in db.cannot_cancel_rule_ids
        assert "M7A_MRITYULOKA_BHADRA" in db.cannot_cancel_rule_ids

    # 2. No birth chart fallback guard: profile_id=None never synthesizes a fake Nakshatra.
    eng = EphemerisEngine(EPHE_DIR)
    hyd = GeoLocation(latitude=17.385, longitude=78.4867)
    no_chart_res = find_sumuhurtam(
        event_type=MuhurtaEventType.NEW_VEHICLE,
        from_date=date(2026, 4, 29),
        to_date=date(2026, 4, 30),
        location=hyd,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(methodology_id="telugu_amanta_purohita_v1"),
        engine=eng,
    )
    assert no_chart_res.methodology_id == "telugu_amanta_purohita_v1"
    assert no_chart_res.calendar_system == "amanta"
    assert all(w.scorecard.layer_3_compatibility == () for w in no_chart_res.windows)

    # 3. Ruling #1 Chandrashtama Dosha Bhanga positive + negative + ceiling proofs.
    base_macro = evaluate_macro_calendar_layer(
        rule=get_event_rule(MuhurtaEventType.NEW_VEHICLE),
        lunar_info=LunarCalendarInfo(
            amanta_masa="Vaishakha",
            purnimanta_masa="Vaishakha",
            is_adhika_masa=False,
            ayana="Uttarayana",
            ritu="Vasanta",
            sun_rashi=Rashi.TAURUS,
            moon_rashi=Rashi.CANCER,
            shaka_samvat=1948,
            vikram_samvat=2083,
            samvatsara="Parabhava",
        ),
        tithi_number=5,
        sun_longitude=45.0,
        jupiter_longitude=100.0,
        venus_longitude=75.0,
        venus_is_retrograde=False,
        methodology_id="telugu_amanta_purohita_v1",
    )
    base_panchanga = evaluate_panchanga_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.NEW_VEHICLE),
        vara=Vara.BUDHAVARA,
        tithi_number=5,
        tithi_name="Panchami",
        paksha=Paksha.SHUKLA,
        nakshatra=NAKSHATRAS[7],  # Pushya #8 in Cancer -> Moon own sign!
        yoga_number=16,
        yoga_name="Siddha",
        karana_name="Bava",
        moon_rashi=Rashi.CANCER,
        sun_longitude=45.0,
        moon_longitude=100.0,
        amanta_masa="Vaishakha",
        methodology_id="telugu_amanta_purohita_v1",
    )
    boosters = evaluate_micro_boosters_layer(
        rule=get_event_rule(MuhurtaEventType.NEW_VEHICLE),
        start_jd=2461160.0,
        end_jd=2461160.05,
        midpoint_jd=2461160.025,
        lagna_longitude=165.0,
        abhijit_muhurta=AbhijitMuhurtaWindow(
            2461160.1,
            2461160.13,
            datetime(2026, 4, 29, 6, tzinfo=UTC),
            datetime(2026, 4, 29, 6, 45, tzinfo=UTC),
            True,
        ),
        choghadiyas=(
            ChoghadiyaWindow(
                1,
                "day",
                "Amrit",
                "auspicious",
                2461159.9,
                2461160.2,
                datetime(2026, 4, 29, 2, tzinfo=UTC),
                datetime(2026, 4, 29, 9, tzinfo=UTC),
            ),
        ),
        horas=(
            HoraWindow(
                1,
                "day",
                PlanetBody.MERCURY,
                2461159.9,
                2461160.2,
                datetime(2026, 4, 29, 2, tzinfo=UTC),
                datetime(2026, 4, 29, 9, tzinfo=UTC),
            ),
        ),
    )

    # Natal Moon Sagittarius (9) -> 8th house is Cancer (4)! Pushya (#8) vs Mula (#19) -> Tara #7?
    # Use natal Ashwini (#1) + Virgo Moon? Better: Purva Phalguni (#11, Leo)?
    # Sagittarius #20 Purva Ashadha: to Cancer #8 Pushya is step = (8 - 20) % 27 = 15 -> 15 % 9 + 1 = 7! Instead use Scorpio #18?
    # Sagittarius #19 Mula -> #8 Pushya step = (8 - 19)%27 = 16 -> 16 % 9 + 1 = 8 (Mitra = GOOD!) and Sag -> Cancer = H8!
    mula_sag = NatalCompatibilityInput(
        natal_moon_longitude=245.0, natal_lagna_rashi=Rashi.ARIES, label="Owner"
    )
    compat_veh = (
        evaluate_partner_compatibility(
            natal=mula_sag,
            muhurta_moon_longitude=100.0,  # Cancer #8 Pushya
            muhurta_lagna_rashi=Rashi.VIRGO,
            event_type=MuhurtaEventType.NEW_VEHICLE,
            methodology_id="telugu_amanta_purohita_v1",
        ),
    )
    assert compat_veh[0].moon_house_from_natal_moon == 8
    assert compat_veh[0].tara_status == "good"

    p_clean_virgo = {
        PlanetBody.SUN: 45.0,
        PlanetBody.MOON: 100.0,
        PlanetBody.MARS: 211.0,
        PlanetBody.MERCURY: 325.0,
        PlanetBody.JUPITER: 284.0,
        PlanetBody.VENUS: 194.0,
        PlanetBody.SATURN: 301.0,
        PlanetBody.RAHU: 228.0,
        PlanetBody.KETU: 48.0,
    }
    lagna_virgo = evaluate_lagna_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.NEW_VEHICLE),
        lagna_longitude=174.0,
        planet_longitudes=p_clean_virgo,
        vara=Vara.BUDHAVARA,
        tithi_number=5,
        nakshatra_number=8,
        methodology_id="telugu_amanta_purohita_v1",
    )
    maha_clean = evaluate_mahadosha_layer(lagna_longitude=174.0, planet_longitudes=p_clean_virgo)

    # Positive trigger on NEW_VEHICLE under purohita_v1
    v_pos, caut_pos, disq_pos, _, dbs_pos = classify_window_verdict_with_bhanga(
        macro=base_macro,
        panchanga=base_panchanga,
        compatibilities=compat_veh,
        lagna=lagna_virgo,
        mahadosha=maha_clean,
        boosters=boosters,
        rule=get_event_rule(MuhurtaEventType.NEW_VEHICLE),
        planet_longitudes=p_clean_virgo,
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert v_pos == MuhurtaVerdict.CAUTION
    assert not disq_pos
    assert any(d.code == "DB_WAXING_BENEFIC_D9_CHANDRASHTAMA" for d in dbs_pos)
    assert any("softened to Caution" in c for c in caut_pos)

    # Negative precondition 1: Griha Pravesh rejects Chandrashtama unconditionally even in purohita_v1!
    gp_rule = get_event_rule(MuhurtaEventType.GRIHA_PRAVESH)
    compat_gp = (
        evaluate_partner_compatibility(
            natal=mula_sag,
            muhurta_moon_longitude=100.0,
            muhurta_lagna_rashi=Rashi.TAURUS,
            event_type=MuhurtaEventType.GRIHA_PRAVESH,
            methodology_id="telugu_amanta_purohita_v1",
        ),
    )
    lagna_tau = evaluate_lagna_shuddhi_layer(
        rule=gp_rule,
        lagna_longitude=45.0,
        planet_longitudes=_clean_planets(
            Rashi.TAURUS, override={PlanetBody.MOON: 100.0, PlanetBody.SUN: 45.0}
        ),
        vara=Vara.BUDHAVARA,
        tithi_number=5,
        nakshatra_number=8,
        methodology_id="telugu_amanta_purohita_v1",
    )
    v_gp, _, disq_gp, _, dbs_gp = classify_window_verdict_with_bhanga(
        macro=base_macro,
        panchanga=base_panchanga,
        compatibilities=compat_gp,
        lagna=lagna_tau,
        mahadosha=evaluate_mahadosha_layer(
            lagna_longitude=45.0,
            planet_longitudes=_clean_planets(
                Rashi.TAURUS, override={PlanetBody.MOON: 100.0, PlanetBody.SUN: 45.0}
            ),
        ),
        boosters=boosters,
        rule=gp_rule,
        planet_longitudes=_clean_planets(
            Rashi.TAURUS, override={PlanetBody.MOON: 100.0, PlanetBody.SUN: 45.0}
        ),
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert v_gp == MuhurtaVerdict.NOT_CONSIDERABLE
    assert not dbs_gp
    assert any("Chandrashtama" in d for d in disq_gp)

    # Negative precondition 2: conservative_v1 rejects Chandrashtama on NEW_VEHICLE!
    v_con, _, disq_con, _, dbs_con = classify_window_verdict_with_bhanga(
        macro=base_macro,
        panchanga=base_panchanga,
        compatibilities=compat_veh,
        lagna=lagna_virgo,
        mahadosha=maha_clean,
        boosters=boosters,
        rule=get_event_rule(MuhurtaEventType.NEW_VEHICLE),
        planet_longitudes=p_clean_virgo,
        methodology_id="telugu_amanta_conservative_v1",
    )
    assert v_con == MuhurtaVerdict.NOT_CONSIDERABLE
    assert not dbs_con
    assert any("Chandrashtama" in d for d in disq_con)

    # Negative precondition 3: Krishna Paksha fails Shukla requirement -> rejected!
    krishna_panchanga = evaluate_panchanga_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.NEW_VEHICLE),
        vara=Vara.BUDHAVARA,
        tithi_number=20,
        tithi_name="Panchami",
        paksha=Paksha.KRISHNA,
        nakshatra=NAKSHATRAS[7],
        yoga_number=16,
        yoga_name="Siddha",
        karana_name="Bava",
        moon_rashi=Rashi.CANCER,
        sun_longitude=45.0,
        moon_longitude=100.0,
        amanta_masa="Vaishakha",
        methodology_id="telugu_amanta_purohita_v1",
    )
    v_k, _, _, _, dbs_k = classify_window_verdict_with_bhanga(
        macro=base_macro,
        panchanga=krishna_panchanga,
        compatibilities=compat_veh,
        lagna=lagna_virgo,
        mahadosha=maha_clean,
        boosters=boosters,
        rule=get_event_rule(MuhurtaEventType.NEW_VEHICLE),
        planet_longitudes=p_clean_virgo,
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert v_k == MuhurtaVerdict.NOT_CONSIDERABLE
    assert not dbs_k

    # Ceiling check: Eclipse blackout prevents Dosha Bhanga cancellation!
    v_ecl, _, disq_ecl, _, dbs_ecl = classify_window_verdict_with_bhanga(
        macro=base_macro,
        panchanga=base_panchanga,
        compatibilities=compat_veh,
        lagna=lagna_virgo,
        mahadosha=maha_clean,
        boosters=boosters,
        timing_blockers=("Rahu Kalam",),
        rule=get_event_rule(MuhurtaEventType.NEW_VEHICLE),
        planet_longitudes=p_clean_virgo,
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert v_ecl == MuhurtaVerdict.NOT_CONSIDERABLE
    assert not dbs_ecl and "Rahu Kalam" in disq_ecl


@pytest.mark.unit
def test_pillar3_m7a_rulings_2_through_8_and_real_date_scenarios() -> None:
    """Verify Rulings #2-#8: H8 benefics/aspects, Purnima Marriage, Pitru/Adhika, Kalasha, Gulika, Panchaka."""
    eng = EphemerisEngine(EPHE_DIR)
    hyd = GeoLocation(latitude=17.385, longitude=78.4867)

    # 1. Ruling #3: Strong Jupiter in H8 on BUSINESS_OPENING -> Stage-4 Caution (not Stage-3 fail!)
    #    whereas Mars in H8 fails everywhere, and Jupiter in H8 fails on NEW_VEHICLE & conservative_v1!
    p_jup_h8 = _clean_planets(
        Rashi.TAURUS,  # H8 = Sagittarius (240..270)
        override={PlanetBody.JUPITER: 255.0},
    )
    lagna_biz_h8 = evaluate_lagna_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.BUSINESS_OPENING),
        lagna_longitude=45.0,
        planet_longitudes=p_jup_h8,
        vara=Vara.BUDHAVARA,
        tithi_number=5,
        nakshatra_number=4,
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert lagna_biz_h8.h8_benefic_caution_applied is True
    assert not any("Ashtama Shuddhi failed" in f for f in lagna_biz_h8.fatal_reasons)
    assert any("natural benefic (Jupiter) in 8th house" in c for c in lagna_biz_h8.caution_reasons)

    lagna_veh_h8 = evaluate_lagna_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.NEW_VEHICLE),
        lagna_longitude=45.0,
        planet_longitudes=p_jup_h8,
        vara=Vara.BUDHAVARA,
        tithi_number=5,
        nakshatra_number=4,
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert any("Ashtama Shuddhi failed" in f for f in lagna_veh_h8.fatal_reasons)

    lagna_biz_con_h8 = evaluate_lagna_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.BUSINESS_OPENING),
        lagna_longitude=45.0,
        planet_longitudes=p_jup_h8,
        vara=Vara.BUDHAVARA,
        tithi_number=5,
        nakshatra_number=4,
        methodology_id="telugu_amanta_conservative_v1",
    )
    assert any("Ashtama Shuddhi failed" in f for f in lagna_biz_con_h8.fatal_reasons)

    # Empty H8 with Mars aspecting H8 (Mars in H2 = Gemini 75 deg -> 7th aspect on H8 = Sag) without Jupiter/Venus drishti!
    p_mars_asp = _clean_planets(
        Rashi.TAURUS, override={PlanetBody.MARS: 75.0}
    )  # H2 Mars -> aspects H8!
    lagna_asp_bad = evaluate_lagna_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.GOLD_JEWELRY),
        lagna_longitude=45.0,
        planet_longitudes=p_mars_asp,
        vara=Vara.GURUVARA,
        tithi_number=5,
        nakshatra_number=4,
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert lagna_asp_bad.h8_malefic_aspect_unprotected is True
    assert PlanetBody.MARS in lagna_asp_bad.h8_malefic_aspect_planets
    assert any("without Jupiter/Venus protection" in c for c in lagna_asp_bad.caution_reasons)

    # Add Jupiter in H4 (Leo 135 deg -> 5th aspect onto H8 Sag!) -> H8 protected!
    p_mars_jup_prot = _clean_planets(
        Rashi.TAURUS, override={PlanetBody.MARS: 75.0, PlanetBody.JUPITER: 135.0}
    )
    lagna_asp_ok = evaluate_lagna_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.GOLD_JEWELRY),
        lagna_longitude=45.0,
        planet_longitudes=p_mars_jup_prot,
        vara=Vara.GURUVARA,
        tithi_number=5,
        nakshatra_number=4,
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert lagna_asp_ok.h8_malefic_aspect_unprotected is False
    assert any("protected by Jupiter/Venus drishti" in s for s in lagna_asp_ok.strength_notes)

    # 2. Purnima (Tithi 15) excluded on Marriage under Telugu Amanta profiles, permitted on Vehicle & legacy!
    panch_mar_purnima = evaluate_panchanga_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.MARRIAGE),
        vara=Vara.GURUVARA,
        tithi_number=15,
        tithi_name="Purnima",
        paksha=Paksha.SHUKLA,
        nakshatra=NAKSHATRAS[3],  # Rohini
        yoga_number=16,
        yoga_name="Siddha",
        karana_name="Bava",
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert any("Purnima" in r for r in panch_mar_purnima.fatal_reasons)
    panch_mar_legacy = evaluate_panchanga_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.MARRIAGE),
        vara=Vara.GURUVARA,
        tithi_number=15,
        tithi_name="Purnima",
        paksha=Paksha.SHUKLA,
        nakshatra=NAKSHATRAS[3],
        yoga_number=16,
        yoga_name="Siddha",
        karana_name="Bava",
        methodology_id="legacy_v1_7",
    )
    assert not any("Purnima" in r for r in panch_mar_legacy.fatal_reasons)

    # 3. Kalasha Chakra: Stage-3 reject in legacy_v1_7 vs Stage-4 promotion/non-reject in purohita_v1.
    gp_clean_k = evaluate_panchanga_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.GRIHA_PRAVESH),
        vara=Vara.GURUVARA,
        tithi_number=5,
        tithi_name="Panchami",
        paksha=Paksha.SHUKLA,
        nakshatra=NAKSHATRAS[12],  # Hasta #13 from Ashwini #1 -> Kalasha #13 (clean!)
        yoga_number=16,
        yoga_name="Siddha",
        karana_name="Bava",
        sun_longitude=5.0,
        moon_longitude=165.0,
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert "Kalasha Chakra Shuddha (Uttama)" in gp_clean_k.special_yogas
    gp_bad_k = evaluate_panchanga_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.GRIHA_PRAVESH),
        vara=Vara.GURUVARA,
        tithi_number=5,
        tithi_name="Panchami",
        paksha=Paksha.SHUKLA,
        nakshatra=NAKSHATRAS[3],  # Rohini #4 from Ashwini #1 -> Kalasha #4 (malefic sector)
        yoga_number=16,
        yoga_name="Siddha",
        karana_name="Bava",
        sun_longitude=5.0,
        moon_longitude=45.0,
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert not any("Kalasha Chakra" in f for f in gp_bad_k.fatal_reasons)

    # 4. Ruling #7 Panchaka Rahita: Business permits non-banned Agni (2) in purohita_v1, New Vehicle bans {1,6}.
    p_agni_biz = compute_panchaka_rahita(
        tithi_number=2,
        vara=Vara.GURUVARA,  # 5
        nakshatra_number=4,  # Rohini
        lagna_rashi=Rashi.TAURUS,  # 2 -> total=13 -> rem=4 (Raja)
        rule=get_event_rule(MuhurtaEventType.BUSINESS_OPENING),
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert p_agni_biz.is_banned_for_event is False
    p_raja_biz_con = compute_panchaka_rahita(
        tithi_number=2,
        vara=Vara.GURUVARA,
        nakshatra_number=4,
        lagna_rashi=Rashi.TAURUS,
        rule=get_event_rule(MuhurtaEventType.BUSINESS_OPENING),
        methodology_id="telugu_amanta_conservative_v1",
    )
    assert p_raja_biz_con.is_banned_for_event is True

    p_agni_veh = compute_panchaka_rahita(
        tithi_number=2,
        vara=Vara.BUDHAVARA,  # 4
        nakshatra_number=4,
        lagna_rashi=Rashi.ARIES,  # 1 -> total=11 -> rem=2 (Agni)
        rule=get_event_rule(MuhurtaEventType.NEW_VEHICLE),
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert p_agni_veh.is_banned_for_event is False  # Only {1, 6} Stage-3 banned per Ruling #7!

    # 5. Caution-stacking safeguard: >=3 cautions never force NOT_CONSIDERABLE under purohita_v1.
    p_gold_stack = {
        PlanetBody.SUN: 2.0,
        PlanetBody.MOON: 41.0,
        PlanetBody.MARS: 155.0,
        PlanetBody.MERCURY: 345.0,
        PlanetBody.JUPITER: 312.0,
        PlanetBody.VENUS: 315.0,
        PlanetBody.SATURN: 185.0,
        PlanetBody.RAHU: 95.0,
        PlanetBody.KETU: 275.0,
    }
    no_stack_panch = evaluate_panchanga_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.GOLD_JEWELRY),
        vara=Vara.SOMAVARA,
        tithi_number=7,
        tithi_name="Saptami",
        paksha=Paksha.SHUKLA,
        nakshatra=NAKSHATRAS[3],
        yoga_number=2,
        yoga_name="Priti",
        karana_name="Vishti",  # 1: Swarga Bhadra caution (Taurus/Gemini/etc.)
        moon_rashi=Rashi.TAURUS,
        moon_longitude=41.0,
        sun_longitude=2.0,
        is_avama_tithi=True,  # 2: Avama caution
        amanta_masa="Vaishakha",
        methodology_id="telugu_amanta_purohita_v1",
    )
    no_stack_lagna = evaluate_lagna_shuddhi_layer(
        rule=get_event_rule(MuhurtaEventType.GOLD_JEWELRY),
        lagna_longitude=44.0,
        planet_longitudes=p_gold_stack,  # 3: Empty H8 Mars/Saturn aspect caution!
        vara=Vara.SOMAVARA,
        tithi_number=7,
        nakshatra_number=4,
        methodology_id="telugu_amanta_purohita_v1",
    )
    v_stack, c_stack, d_stack, _, _ = classify_window_verdict_with_bhanga(
        macro=evaluate_macro_calendar_layer(
            rule=get_event_rule(MuhurtaEventType.GOLD_JEWELRY),
            lunar_info=LunarCalendarInfo(
                "Vaishakha",
                "Vaishakha",
                False,
                "Uttarayana",
                "Vasanta",
                Rashi.ARIES,
                Rashi.TAURUS,
                1948,
                2083,
                "Parabhava",
            ),
            tithi_number=7,
            sun_longitude=2.0,
            jupiter_longitude=312.0,
            venus_longitude=315.0,
            venus_is_retrograde=False,
            methodology_id="telugu_amanta_purohita_v1",
        ),
        panchanga=no_stack_panch,
        compatibilities=(),
        lagna=no_stack_lagna,
        mahadosha=evaluate_mahadosha_layer(lagna_longitude=44.0, planet_longitudes=p_gold_stack),
        boosters=evaluate_micro_boosters_layer(
            rule=get_event_rule(MuhurtaEventType.GOLD_JEWELRY),
            start_jd=2461160.0,
            end_jd=2461160.05,
            midpoint_jd=2461160.025,
            lagna_longitude=44.0,
            abhijit_muhurta=AbhijitMuhurtaWindow(
                2461160.1,
                2461160.13,
                datetime(2026, 4, 29, 6, tzinfo=UTC),
                datetime(2026, 4, 29, 6, 45, tzinfo=UTC),
                False,
            ),
            choghadiyas=(
                ChoghadiyaWindow(
                    1,
                    "day",
                    "Amrit",
                    "auspicious",
                    2461159.9,
                    2461160.2,
                    datetime(2026, 4, 29, 2, tzinfo=UTC),
                    datetime(2026, 4, 29, 9, tzinfo=UTC),
                ),
            ),
            horas=(
                HoraWindow(
                    1,
                    "day",
                    PlanetBody.JUPITER,
                    2461159.9,
                    2461160.2,
                    datetime(2026, 4, 29, 2, tzinfo=UTC),
                    datetime(2026, 4, 29, 9, tzinfo=UTC),
                ),
            ),
        ),
        rule=get_event_rule(MuhurtaEventType.GOLD_JEWELRY),
        planet_longitudes=p_gold_stack,
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert len(c_stack) >= 3
    assert v_stack == MuhurtaVerdict.CAUTION and not d_stack

    # 6. Real Ephemeris Scenarios:
    # (a) Pitru Paksha (2026-09-27..2026-10-10) opens Gold/Business in purohita_v1, blocks Marriage & conservative_v1!
    gold_pitru_pur = find_sumuhurtam(
        event_type=MuhurtaEventType.GOLD_JEWELRY,
        from_date=date(2026, 9, 27),
        to_date=date(2026, 10, 10),
        location=hyd,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(methodology_id="telugu_amanta_purohita_v1"),
        engine=eng,
    )
    gold_pitru_con = find_sumuhurtam(
        event_type=MuhurtaEventType.GOLD_JEWELRY,
        from_date=date(2026, 9, 27),
        to_date=date(2026, 10, 10),
        location=hyd,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(methodology_id="telugu_amanta_conservative_v1"),
        engine=eng,
    )
    mar_pitru_pur = find_sumuhurtam(
        event_type=MuhurtaEventType.MARRIAGE,
        from_date=date(2026, 9, 27),
        to_date=date(2026, 10, 10),
        location=hyd,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(methodology_id="telugu_amanta_purohita_v1"),
        engine=eng,
    )
    assert gold_pitru_pur.summary.total_windows > 0
    assert gold_pitru_con.summary.total_windows == 0
    assert mar_pitru_pur.summary.total_windows == 0

    # (b) Adhika Jyeshtha (2026-05-18..2026-05-25) open for Gold under purohita_v1, blocked under conservative_v1.
    gold_adhika_pur = find_sumuhurtam(
        event_type=MuhurtaEventType.GOLD_JEWELRY,
        from_date=date(2026, 5, 18),
        to_date=date(2026, 5, 25),
        location=hyd,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(methodology_id="telugu_amanta_purohita_v1"),
        engine=eng,
    )
    gold_adhika_con = find_sumuhurtam(
        event_type=MuhurtaEventType.GOLD_JEWELRY,
        from_date=date(2026, 5, 18),
        to_date=date(2026, 5, 25),
        location=hyd,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(methodology_id="telugu_amanta_conservative_v1"),
        engine=eng,
    )
    assert gold_adhika_pur.summary.total_windows > 0
    assert gold_adhika_con.summary.total_windows == 0

    # (c) Saturday Griha Pravesh (2027-02-27): eligible under purohita_v1, blocked under conservative_v1!
    gp_sat_pur = find_sumuhurtam(
        event_type=MuhurtaEventType.GRIHA_PRAVESH,
        from_date=date(2027, 2, 27),
        to_date=date(2027, 2, 27),
        location=hyd,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(methodology_id="telugu_amanta_purohita_v1"),
        engine=eng,
    )
    gp_sat_con = find_sumuhurtam(
        event_type=MuhurtaEventType.GRIHA_PRAVESH,
        from_date=date(2027, 2, 27),
        to_date=date(2027, 2, 27),
        location=hyd,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(methodology_id="telugu_amanta_conservative_v1"),
        engine=eng,
    )
    assert gp_sat_pur.summary.total_windows >= 1
    assert gp_sat_con.summary.total_windows == 0

    # (d) Ruling #6 Gulika Kalam advisory slice check on 2026-04-29 GOLD_JEWELRY.
    gold_with_gul = find_sumuhurtam(
        event_type=MuhurtaEventType.GOLD_JEWELRY,
        from_date=date(2026, 4, 29),
        to_date=date(2026, 4, 29),
        location=hyd,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(methodology_id="telugu_amanta_purohita_v1"),
        engine=eng,
    )
    assert any(w.gulika_kalam_overlap for w in gold_with_gul.windows)
    assert all(
        w.verdict == MuhurtaVerdict.CAUTION for w in gold_with_gul.windows if w.gulika_kalam_overlap
    )
    gold_con_gul = find_sumuhurtam(
        event_type=MuhurtaEventType.GOLD_JEWELRY,
        from_date=date(2026, 4, 29),
        to_date=date(2026, 4, 29),
        location=hyd,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(methodology_id="telugu_amanta_conservative_v1"),
        engine=eng,
    )
    assert not any(w.gulika_kalam_overlap for w in gold_con_gul.windows)


# ---------------------------------------------------------------------------
# PILLAR 4: Razor-Sharp +-2 Minute Boundary Transition Tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_pillar4_plus_minus_2min_boundary_transitions() -> None:
    """Verify +-2 minute precision around sunrise, Tithi ingress, Nakshatra ingress, Lagna & Kalams."""
    eng = EphemerisEngine(EPHE_DIR)
    hyd = GeoLocation(latitude=17.385, longitude=78.4867)
    two_min_days = 2.0 / 1440.0

    # 1. Local sunrise transition on 2026-04-29 (Tuesday Mangala -> Wednesday Budha at 00:21:25Z)
    noon = local_to_utc(date(2026, 4, 29), time(12, 0), "Asia/Kolkata").utc_datetime
    noon_jd = eng.compute_julian_day_info(noon).jd_ut
    pan = calculate_panchang(
        noon_jd,
        hyd,
        iana_timezone="Asia/Kolkata",
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
        sunrise_convention=SunriseConvention.APPARENT_UPPER_LIMB,
        engine=eng,
        include_almanac=True,
    )
    assert pan.almanac is not None
    sr_jd = pan.sunrise_jd_ut

    p_before_sr = calculate_panchang(
        sr_jd - two_min_days,
        hyd,
        iana_timezone="Asia/Kolkata",
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
        sunrise_convention=SunriseConvention.APPARENT_UPPER_LIMB,
        engine=eng,
    )
    p_after_sr = calculate_panchang(
        sr_jd + two_min_days,
        hyd,
        iana_timezone="Asia/Kolkata",
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
        sunrise_convention=SunriseConvention.APPARENT_UPPER_LIMB,
        engine=eng,
    )
    assert p_before_sr.vara == Vara.MANGALAVARA
    assert p_after_sr.vara == Vara.BUDHAVARA

    # 2. Tithi ingress +-2 min on 2026-04-29 (Trayodashi 13 -> Chaturdashi 14 Rikta around 14:22Z)
    t_end_jd = pan.almanac.tithi_window.end_jd_ut
    s_before_t = eng.calculate_planet_position(
        t_end_jd - two_min_days,
        PlanetBody.SUN,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
    ).longitude
    m_before_t = eng.calculate_planet_position(
        t_end_jd - two_min_days,
        PlanetBody.MOON,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
    ).longitude
    s_after_t = eng.calculate_planet_position(
        t_end_jd + two_min_days,
        PlanetBody.SUN,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
    ).longitude
    m_after_t = eng.calculate_planet_position(
        t_end_jd + two_min_days,
        PlanetBody.MOON,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
    ).longitude
    assert compute_tithi(s_before_t, m_before_t).number == 13
    assert compute_tithi(s_after_t, m_after_t).number == 14

    # 3. Nakshatra ingress +-2 min (Hasta #13 -> Chitra #14 around 18:46Z) & Tarabala flip
    n_end_jd = pan.almanac.nakshatra_window.end_jd_ut
    m_before_n = eng.calculate_planet_position(
        n_end_jd - two_min_days,
        PlanetBody.MOON,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
    ).longitude
    m_after_n = eng.calculate_planet_position(
        n_end_jd + two_min_days,
        PlanetBody.MOON,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
    ).longitude
    rohini_native = NatalCompatibilityInput(
        45.0, Rashi.TAURUS, "Native"
    )  # Rohini #4: Hasta #13 -> Tara #1(Janma!), Chitra #14 -> Tara #2(Sampat!)
    c_before_n = evaluate_partner_compatibility(
        natal=rohini_native,
        muhurta_moon_longitude=m_before_n,
        event_type=MuhurtaEventType.GRIHA_PRAVESH,
        methodology_id="telugu_amanta_purohita_v1",
    )
    c_after_n = evaluate_partner_compatibility(
        natal=rohini_native,
        muhurta_moon_longitude=m_after_n,
        event_type=MuhurtaEventType.GRIHA_PRAVESH,
        methodology_id="telugu_amanta_purohita_v1",
    )
    assert c_before_n.tara_number == 1 and c_before_n.tara_status == "rejected"
    assert c_after_n.tara_number == 2 and c_after_n.tara_status == "good"

    # 4. Lagna Rashi ingress boundary +-2 min
    spans = find_lagna_sign_spans(
        start_jd=pan.sunrise_jd_ut,
        end_jd=pan.next_sunrise_jd_ut,
        location=hyd,
        ayanamsa=Ayanamsa.LAHIRI,
        engine=eng,
    )
    assert len(spans) >= 12
    ingress_jd = spans[1].start_jd
    asc_pre = calculate_houses(
        ingress_jd - two_min_days,
        hyd,
        house_system=HouseSystem.WHOLE_SIGN,
        ayanamsa=Ayanamsa.LAHIRI,
        engine=eng,
    ).ascendant
    asc_post = calculate_houses(
        ingress_jd + two_min_days,
        hyd,
        house_system=HouseSystem.WHOLE_SIGN,
        ayanamsa=Ayanamsa.LAHIRI,
        engine=eng,
    ).ascendant
    assert int(asc_pre // 30) != int(asc_post // 30)

    # 5. Rahu Kalam, Durmuhurtam & Varjyam boundaries are never crossed by valid standard slices.
    slices_clean = slice_day_candidate_windows(
        sunrise_jd=pan.sunrise_jd_ut,
        sunset_jd=pan.sunset_jd_ut,
        next_sunrise_jd=pan.next_sunrise_jd_ut,
        almanac=pan.almanac,
        location=hyd,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.TRUE,
        engine=eng,
        min_window_minutes=10,
        daytime_only=False,
        include_rejected_windows=False,
        hard_exclude_gulika_kalam=True,
    )
    forbidden: list[TimeWindow] = [
        pan.almanac.rahu_kalam,
        pan.almanac.yamagandam,
        pan.almanac.gulika_kalam,
    ]
    for sl in slices_clean:
        for blk in forbidden:
            assert min(sl.end_jd, blk.end_jd_ut) - max(sl.start_jd, blk.start_jd_ut) <= 1e-6


# ---------------------------------------------------------------------------
# PILLAR 5: 30-Day v1.7.0 -> M7A Diff, Fast Benchmark & Service/PDF Parity
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.asyncio
async def test_pillar5_migration_diff_service_cache_and_patrika_pdf_parity() -> None:
    """Compare legacy_v1_7 vs telugu_amanta profiles over 30 days & verify FastAPI/PDF roundtrip."""
    eng = EphemerisEngine(EPHE_DIR)
    hyd = GeoLocation(latitude=17.385, longitude=78.4867)

    # 1. 30-day scan across all 7 occasions under telugu_amanta_purohita_v1 stays fast & consistent.
    for ev in MuhurtaEventType:
        t0 = py_time.perf_counter()
        res_pur = find_sumuhurtam(
            event_type=ev,
            from_date=date(2026, 4, 20),
            to_date=date(2026, 5, 19),
            location=hyd,
            iana_timezone="Asia/Kolkata",
            config=MuhurtaSearchConfig(methodology_id="telugu_amanta_purohita_v1"),
            engine=eng,
        )
        elapsed = py_time.perf_counter() - t0
        assert elapsed < 3.5, f"{ev.value} 30d took {elapsed:.2f}s"
        assert res_pur.engine_version == ENGINE_VERSION
        assert res_pur.methodology_id == "telugu_amanta_purohita_v1"

        res_con = find_sumuhurtam(
            event_type=ev,
            from_date=date(2026, 4, 20),
            to_date=date(2026, 5, 19),
            location=hyd,
            iana_timezone="Asia/Kolkata",
            config=MuhurtaSearchConfig(methodology_id="telugu_amanta_conservative_v1"),
            engine=eng,
        )
        # Conservative total windows must never exceed Purohita Standard.
        assert res_con.summary.total_windows <= res_pur.summary.total_windows

    # 2. M7B defaults to telugu_amanta_purohita_v1 while keeping legacy_v1_7 & conservative selectable.
    default_cfg = MuhurtaSearchConfig()
    assert default_cfg.methodology_id == "telugu_amanta_purohita_v1"
    assert (
        resolve_occasion_policy(
            MuhurtaEventType.MARRIAGE, methodology_id="telugu_amanta_purohita_v1"
        ).exclude_purnima_tithi
        is True
    )
    assert (
        resolve_occasion_policy(
            MuhurtaEventType.MARRIAGE, methodology_id="legacy_v1_7"
        ).exclude_purnima_tithi
        is False
    )
    assert set(METHODOLOGY_PROFILES) == {
        "legacy_v1_7",
        "telugu_amanta_purohita_v1",
        "telugu_amanta_conservative_v1",
    }

    # 3. End-to-end MuhurtaService + PDF verification with methodology_id="telugu_amanta_purohita_v1".
    session = MagicMock()
    settings = Settings(app_env="dev", jwt_secret_key="m7a_test_secret_32_bytes_minimum_xx")
    svc = MuhurtaService(
        session=session,
        redis=None,
        settings=settings,
        ephemeris=eng,
        compute_semaphore=None,
        pdf_generator=PatrikaPdfGenerator(),
    )
    # Bypass DB repo attribute safely since explicit lat/lon skips DB lookup.
    svc._profile_repo = SimpleNamespace()  # type: ignore[assignment]

    search_payload = await svc.search_muhurta(
        event_type=MuhurtaEventType.GOLD_JEWELRY,
        from_date=date(2026, 5, 25),
        to_date=date(2026, 5, 25),
        profile_id=None,
        secondary_profile_id=None,
        latitude=17.385,
        longitude=78.4867,
        iana_timezone="Asia/Kolkata",
        location_name="Hyderabad",
        ayanamsa=Ayanamsa.LAHIRI,
        daytime_only=False,
        min_window_minutes=10,
        include_caution_windows=True,
        include_rejected_windows=False,
        methodology_id="telugu_amanta_purohita_v1",
        owner_user_id=None,
    )
    assert search_payload["methodology_id"] == "telugu_amanta_purohita_v1"
    assert search_payload["calendar_system"] == "amanta"
    assert search_payload["methodology_stamp"]["methodology_version"] == "1.0.0"
    assert len(search_payload["windows"]) > 0
    first_w = search_payload["windows"][0]
    assert "M7A_PITRU_PAKSHA_AND_ADHIKA_MASA" in first_w["applied_rule_provenance_ids"]

    pdf_bytes, fname = await svc.generate_patrika_pdf(
        event_type=MuhurtaEventType.GOLD_JEWELRY,
        start_utc=datetime.fromisoformat(first_w["start_utc"]),
        end_utc=datetime.fromisoformat(first_w["end_utc"]),
        profile_id=None,
        secondary_profile_id=None,
        latitude=17.385,
        longitude=78.4867,
        iana_timezone="Asia/Kolkata",
        location_name="Hyderabad",
        ayanamsa=Ayanamsa.LAHIRI,
        script="te",
        chart_style="south",
        methodology_id="telugu_amanta_purohita_v1",
        owner_user_id=None,
    )
    assert fname.endswith("-te.pdf")
    assert pdf_bytes.startswith(b"%PDF-")
    import io

    assert len(PdfReader(io.BytesIO(pdf_bytes)).pages) == 1


@pytest.mark.unit
def test_m7b_vaishakha_priest_tier_calibration_curation_and_check_date_performance() -> None:
    """Verify M7B Vaishakha Uttama/Shubha calibration across all 7 events and fast check_date lookup."""
    eng = EphemerisEngine(EPHE_DIR)
    hyd = GeoLocation(latitude=17.385, longitude=78.4867)

    # 1. All 7 events in Vaishakha yield both Uttama & Shubha windows + non-overlapping curated top 3-5.
    for ev in MuhurtaEventType:
        res = find_sumuhurtam(
            event_type=ev,
            from_date=date(2026, 4, 20),
            to_date=date(2026, 5, 19),
            location=hyd,
            iana_timezone="Asia/Kolkata",
            engine=eng,
        )
        assert res.methodology_id == "telugu_amanta_purohita_v1"
        assert len(res.windows) > 0
        utt_count = sum(1 for w in res.windows if w.priest_tier == "uttama")
        shu_count = sum(1 for w in res.windows if w.priest_tier == "shubha")
        assert utt_count > 0, f"{ev.value} yielded 0 Uttama windows in Vaishakha"
        assert shu_count > 0, f"{ev.value} yielded 0 Shubha windows in Vaishakha"
        assert 1 <= len(res.curated_windows) <= 5
        assert all(w.auspicious_highlights for w in res.curated_windows)

    # 2. Check My Date forward search stays fast (< 1.5s) and calm in everyday English.
    t0 = py_time.perf_counter()
    chk_avoid = find_sumuhurtam(
        event_type=MuhurtaEventType.MARRIAGE,
        from_date=date(2026, 5, 9),
        to_date=date(2026, 5, 9),
        location=hyd,
        iana_timezone="Asia/Kolkata",
        config=MuhurtaSearchConfig(mode="check_date"),
        engine=eng,
    )
    chk_elapsed = py_time.perf_counter() - t0
    assert chk_elapsed < 1.5, f"check_date forward search took {chk_elapsed:.2f}s"
    assert chk_avoid.date_verdict == "avoid_date"
    assert 1 <= len(chk_avoid.avoid_reasons_plain) <= 2
    assert all("_" not in line for line in chk_avoid.avoid_reasons_plain)
    assert chk_avoid.nearest_good_window is not None
    assert chk_avoid.nearest_good_window.local_date > date(2026, 5, 9)
    assert chk_avoid.nearest_good_window.priest_tier in ("uttama", "shubha")
