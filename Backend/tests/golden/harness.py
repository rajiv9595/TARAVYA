"""Arc-second, Vedic, KP, Jaimini, Numerology & Western verification harness."""

from __future__ import annotations

import json
from pathlib import Path

from src.astro_engine.core.ayanamsa import calculate_ayanamsa_ut
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.houses import calculate_houses
from src.astro_engine.core.timezone import LocalizedTimestamp, local_to_utc, resolve_iana_timezone
from src.astro_engine.core.types import GeoLocation, PlanetBody, normalize_degrees
from src.astro_engine.jaimini.karakas import calculate_chara_karakas
from src.astro_engine.jaimini.padas import calculate_arudha_padas
from src.astro_engine.kp.chart import compute_kp_chart_from_utc
from src.astro_engine.kp.config import KPConfig
from src.astro_engine.numerology.calculator import NumerologyConfig, calculate_numerology
from src.astro_engine.vedic.chart import compute_vedic_chart_from_utc
from src.astro_engine.vedic.config import (
    CombustionOrbs,
    CombustionRule,
    ManglikConfig,
    StationarySpeedThresholds,
    VedicConfig,
)
from src.astro_engine.vedic.constants import VEDIC_NINE_PLANETS, rashi_from_longitude
from src.astro_engine.western.chart import compute_western_chart_from_utc
from src.astro_engine.western.config import DEFAULT_WESTERN_ASPECT_ORBS, WesternConfig

from tests.golden.schema import (
    GoldenChartFixture,
    GoldenJaiminiExpected,
    GoldenJaiminiRulesConfig,
    GoldenKPExpected,
    GoldenKPRulesConfig,
    GoldenNumerologyExpected,
    GoldenVedicExpected,
    GoldenVedicRulesConfig,
    GoldenWesternExpected,
    GoldenWesternRulesConfig,
)


def angular_distance_degrees(actual_deg: float, expected_deg: float) -> float:
    """Return shortest unsigned circular separation on ``[0, 360)`` in degrees."""
    a = normalize_degrees(actual_deg)
    b = normalize_degrees(expected_deg)
    diff = abs(a - b) % 360.0
    return min(diff, 360.0 - diff)


def angular_distance_arcsec(actual_deg: float, expected_deg: float) -> float:
    """Return shortest unsigned circular separation in arc-seconds."""
    return angular_distance_degrees(actual_deg, expected_deg) * 3600.0


def assert_within_arcsec(
    actual_deg: float,
    expected_deg: float,
    max_arcsec: float,
    *,
    label: str,
) -> None:
    """Fail with detailed arc-second drift diagnostics if tolerance is exceeded."""
    drift_arcsec = angular_distance_arcsec(actual_deg, expected_deg)
    if drift_arcsec > max_arcsec:
        raise AssertionError(
            f'{label}: drift {drift_arcsec:.4f}" exceeds tolerance {max_arcsec:.4f}" '
            f"(actual={actual_deg:.8f} deg, expected={expected_deg:.8f} deg)"
        )


def load_golden_fixtures(fixtures_dir: Path) -> list[GoldenChartFixture]:
    """Load and schema-validate all ``*.json`` fixtures in ``fixtures_dir``."""
    if not fixtures_dir.is_dir():
        return []
    fixtures: list[GoldenChartFixture] = []
    for path in sorted(fixtures_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        fixtures.append(GoldenChartFixture.model_validate(payload))
    return fixtures


def _build_vedic_config(fixture: GoldenChartFixture) -> VedicConfig:
    rules = fixture.config.vedic_rules or GoldenVedicRulesConfig()
    return VedicConfig(
        ayanamsa=fixture.config.ayanamsa,
        house_system=fixture.config.house_system,
        node_type=fixture.config.node_type,
        sunrise_convention=rules.sunrise_convention,
        bhava_system=rules.bhava_system,
        hora_rule=rules.hora_rule,
        dasha_year_length=rules.dasha_year_length,
        cheshta_bala_method=rules.cheshta_bala_method,
        abda_masa_rule=rules.abda_masa_rule,
        node_dignity_rule=rules.node_dignity_rule,
        combustion_rule=CombustionRule.PARASHARI_SURYA_SIDDHANTA,
        combustion_orbs=CombustionOrbs(),
        stationary_thresholds=StationarySpeedThresholds(),
        shodhana_rule=rules.shodhana_rule,
        manglik_config=ManglikConfig(
            include_house_2=True,
            from_moon=True,
            from_venus=True,
            apply_cancellations=True,
        ),
    )


def _verify_vedic_outputs(
    fixture: GoldenChartFixture,
    vedic_expected: GoldenVedicExpected,
    localized: LocalizedTimestamp,
    location: GeoLocation,
    engine: EphemerisEngine,
) -> None:
    cfg = _build_vedic_config(fixture)
    ctx = compute_vedic_chart_from_utc(
        utc_dt=localized.utc_datetime,
        localized_birth=localized,
        location=location,
        config=cfg,
        engine=engine,
    )
    if vedic_expected.varga_signs is not None:
        for div, expected_map in vedic_expected.varga_signs.items():
            chart = ctx.vargas[div]
            for key, exp_rashi in expected_map.items():
                if key == "lagna":
                    assert chart.lagna.rashi == exp_rashi
                else:
                    assert chart.planets[PlanetBody(key)].rashi == exp_rashi

    if vedic_expected.panchang is not None:
        pe = vedic_expected.panchang
        if pe.sunrise_utc is not None:
            diff_s = abs((ctx.panchang.sunrise_utc - pe.sunrise_utc).total_seconds())
            assert diff_s <= fixture.tolerances.sunrise_tolerance_seconds
        if pe.sunset_utc is not None:
            diff_s = abs((ctx.panchang.sunset_utc - pe.sunset_utc).total_seconds())
            assert diff_s <= fixture.tolerances.sunrise_tolerance_seconds
        if pe.vara is not None:
            assert ctx.panchang.vara == pe.vara
        if pe.tithi_number is not None:
            assert ctx.panchang.tithi.number == pe.tithi_number
        if pe.paksha is not None:
            assert ctx.panchang.tithi.paksha == pe.paksha
        if pe.nakshatra_number is not None:
            assert ctx.panchang.nakshatra.number == pe.nakshatra_number
        if pe.yoga_number is not None:
            assert ctx.panchang.yoga.number == pe.yoga_number
        if pe.karana_name is not None:
            assert ctx.panchang.karana.name == pe.karana_name

    if vedic_expected.vimshottari_birth_lord is not None:
        assert ctx.vimshottari.birth_dasha_lord == vedic_expected.vimshottari_birth_lord
    if vedic_expected.vimshottari_balance_years is not None:
        diff_y = abs(
            ctx.vimshottari.balance_at_birth_years - vedic_expected.vimshottari_balance_years
        )
        assert diff_y <= fixture.tolerances.dasha_balance_tolerance_years

    if vedic_expected.sav_by_sign is not None:
        assert ctx.ashtakavarga.sav_by_sign == vedic_expected.sav_by_sign
    if vedic_expected.shadbala_virupas is not None:
        for body, exp_v in vedic_expected.shadbala_virupas.items():
            assert abs(ctx.shadbala.planets[body].total_virupas - exp_v) <= (
                fixture.tolerances.shadbala_virupa_tolerance
            )
    if vedic_expected.expected_yoga_codes is not None:
        detected_codes = {y.code for y in ctx.yogas}
        assert set(vedic_expected.expected_yoga_codes).issubset(detected_codes)


def _verify_kp_outputs(
    fixture: GoldenChartFixture,
    kp_expected: GoldenKPExpected,
    localized: LocalizedTimestamp,
    location: GeoLocation,
    engine: EphemerisEngine,
) -> None:
    rules = fixture.config.kp_rules or GoldenKPRulesConfig()
    kp_cfg = KPConfig(
        ayanamsa=rules.ayanamsa,
        node_type=rules.node_type,
        node_agent_rule=rules.node_agent_rule,
        sunrise_convention=rules.sunrise_convention,
    )
    ctx = compute_kp_chart_from_utc(
        utc_dt=localized.utc_datetime,
        localized_birth=localized,
        location=location,
        config=kp_cfg,
        engine=engine,
    )
    if kp_expected.cusp_sub_lords is not None:
        for cusp_num, exp_sub in kp_expected.cusp_sub_lords.items():
            assert ctx.cusps[cusp_num - 1].lords.sub_lord == exp_sub
    if kp_expected.planet_sub_lords is not None:
        for body, exp_sub in kp_expected.planet_sub_lords.items():
            assert ctx.planets[body].lords.sub_lord == exp_sub
    if kp_expected.ruling_day_lord is not None:
        assert ctx.ruling_planets.day_lord == kp_expected.ruling_day_lord
    if kp_expected.house_significators is not None:
        for h_num, exp_sigs in kp_expected.house_significators.items():
            assert set(exp_sigs).issubset(set(ctx.significators.by_house[h_num].all_significators))


def _verify_jaimini_outputs(
    fixture: GoldenChartFixture,
    jaimini_expected: GoldenJaiminiExpected,
    jd_ut: float,
    lagna_deg: float,
    engine: EphemerisEngine,
) -> None:
    rules = fixture.config.jaimini_rules or GoldenJaiminiRulesConfig()
    planet_lons = {
        b: engine.calculate_planet_position(
            jd_ut, b, ayanamsa=fixture.config.ayanamsa, node_type=fixture.config.node_type
        ).longitude
        for b in VEDIC_NINE_PLANETS
    }
    karakas = calculate_chara_karakas(planet_lons, scheme=rules.karaka_scheme)
    padas = calculate_arudha_padas(
        rashi_from_longitude(lagna_deg),
        planet_lons,
        dual_lord_rule=rules.arudha_dual_lord_rule,
        exception_rule=rules.arudha_exception_rule,
    )
    if jaimini_expected.atmakaraka is not None:
        assert karakas.atmakaraka == jaimini_expected.atmakaraka
    if jaimini_expected.karakamsha_rashi is not None:
        assert karakas.karakamsha_rashi == jaimini_expected.karakamsha_rashi
    if jaimini_expected.arudha_lagna_rashi is not None:
        assert padas.arudha_lagna.pada_rashi == jaimini_expected.arudha_lagna_rashi
    if jaimini_expected.upapada_lagna_rashi is not None:
        assert padas.upapada_lagna.pada_rashi == jaimini_expected.upapada_lagna_rashi


def _verify_western_outputs(
    fixture: GoldenChartFixture,
    western_expected: GoldenWesternExpected,
    localized: LocalizedTimestamp,
    location: GeoLocation,
    engine: EphemerisEngine,
) -> None:
    rules = fixture.config.western_rules or GoldenWesternRulesConfig()
    w_cfg = WesternConfig(
        house_system=rules.house_system,
        node_type=rules.node_type,
        include_minor_aspects=rules.include_minor_aspects,
        include_chiron=rules.include_chiron,
        include_lunar_nodes=rules.include_lunar_nodes,
        include_angles_in_aspects=rules.include_angles_in_aspects,
        aspect_orbs=dict(DEFAULT_WESTERN_ASPECT_ORBS),
    )
    ctx = compute_western_chart_from_utc(
        utc_dt=localized.utc_datetime,
        localized_birth=localized,
        location=location,
        config=w_cfg,
        engine=engine,
    )
    if western_expected.ascendant_sign is not None:
        assert ctx.ascendant_sign == western_expected.ascendant_sign
    if western_expected.midheaven_sign is not None:
        assert ctx.midheaven_sign == western_expected.midheaven_sign
    if western_expected.tropical_planets_deg is not None:
        for body, exp_lon in western_expected.tropical_planets_deg.items():
            assert_within_arcsec(
                ctx.planets[body].position.longitude,
                exp_lon,
                fixture.tolerances.planet_longitude_arcsec,
                label=f"{fixture.fixture_id}.western.{body.value}",
            )


def _verify_numerology_outputs(
    fixture: GoldenChartFixture,
    num_expected: GoldenNumerologyExpected,
) -> None:
    if fixture.config.numerology_input is None:
        raise AssertionError(
            f"{fixture.fixture_id}: numerology expected block requires numerology_input"
        )
    inp = fixture.config.numerology_input
    prof = calculate_numerology(
        inp.full_name,
        inp.birth_date,
        target_date=inp.target_date,
        config=NumerologyConfig(
            system=inp.system,
            vowel_rule=inp.vowel_rule,
            preserve_master_numbers=inp.preserve_master_numbers,
        ),
    )
    if num_expected.birth_number_reduced is not None:
        assert prof.birth_number.reduced == num_expected.birth_number_reduced
    if num_expected.life_path_reduced is not None:
        assert prof.life_path.reduced == num_expected.life_path_reduced
    if num_expected.expression_reduced is not None:
        assert prof.expression_number.reduced == num_expected.expression_reduced


def verify_golden_fixture(fixture: GoldenChartFixture, engine: EphemerisEngine) -> None:
    """Execute timezone -> JD -> ayanamsa/planets/houses + optional engine blocks verification."""
    zone = fixture.birth.iana_timezone or resolve_iana_timezone(
        fixture.birth.latitude,
        fixture.birth.longitude,
    )
    localized = local_to_utc(
        fixture.birth.local_date,
        fixture.birth.local_time,
        zone,
        ambiguity_policy=fixture.birth.dst_ambiguity_policy,
    )
    if fixture.expected.utc_datetime is not None:
        assert localized.utc_datetime == fixture.expected.utc_datetime

    jd_info = engine.compute_julian_day_info(localized.utc_datetime)
    if fixture.expected.jd_ut is not None:
        jd_diff = abs(jd_info.jd_ut - fixture.expected.jd_ut)
        assert jd_diff <= fixture.tolerances.jd_ut_tolerance_days

    if fixture.expected.ayanamsa_deg is not None:
        aya = calculate_ayanamsa_ut(jd_info.jd_ut, ayanamsa=fixture.config.ayanamsa, engine=engine)
        assert_within_arcsec(
            aya,
            fixture.expected.ayanamsa_deg,
            fixture.tolerances.ayanamsa_arcsec,
            label=f"{fixture.fixture_id}.ayanamsa",
        )

    location = GeoLocation(
        latitude=fixture.birth.latitude,
        longitude=fixture.birth.longitude,
        elevation_m=fixture.birth.elevation_m,
    )
    houses = calculate_houses(
        jd_info.jd_ut,
        location,
        house_system=fixture.config.house_system,
        ayanamsa=fixture.config.ayanamsa,
        engine=engine,
    )
    if fixture.expected.ascendant_deg is not None:
        assert_within_arcsec(
            houses.ascendant,
            fixture.expected.ascendant_deg,
            fixture.tolerances.house_cusp_arcsec,
            label=f"{fixture.fixture_id}.ascendant",
        )
    if fixture.expected.midheaven_deg is not None:
        assert_within_arcsec(
            houses.midheaven,
            fixture.expected.midheaven_deg,
            fixture.tolerances.house_cusp_arcsec,
            label=f"{fixture.fixture_id}.midheaven",
        )
    if fixture.expected.house_cusps_deg is not None:
        for idx, (actual_cusp, expected_cusp) in enumerate(
            zip(houses.cusps, fixture.expected.house_cusps_deg, strict=True),
            start=1,
        ):
            assert_within_arcsec(
                actual_cusp,
                expected_cusp,
                fixture.tolerances.house_cusp_arcsec,
                label=f"{fixture.fixture_id}.house_cusp_{idx}",
            )

    retro_found: set[str] = set()
    for body, expected_lon in fixture.expected.planets_deg.items():
        pos = engine.calculate_planet_position(
            jd_info.jd_ut,
            body,
            ayanamsa=fixture.config.ayanamsa,
            node_type=fixture.config.node_type,
        )
        assert_within_arcsec(
            pos.longitude,
            expected_lon,
            fixture.tolerances.planet_longitude_arcsec,
            label=f"{fixture.fixture_id}.{body.value}",
        )
        if pos.is_retrograde:
            retro_found.add(body.value)

    if fixture.expected.retrograde_planets is not None:
        expected_retro = {b.value for b in fixture.expected.retrograde_planets}
        tested_bodies = {b.value for b in fixture.expected.planets_deg}
        assert retro_found == (expected_retro & tested_bodies)

    if fixture.expected.vedic is not None:
        _verify_vedic_outputs(fixture, fixture.expected.vedic, localized, location, engine)
    if fixture.expected.kp is not None:
        _verify_kp_outputs(fixture, fixture.expected.kp, localized, location, engine)
    if fixture.expected.jaimini is not None:
        _verify_jaimini_outputs(
            fixture, fixture.expected.jaimini, jd_info.jd_ut, houses.ascendant, engine
        )
    if fixture.expected.western is not None:
        _verify_western_outputs(fixture, fixture.expected.western, localized, location, engine)
    if fixture.expected.numerology is not None:
        _verify_numerology_outputs(fixture, fixture.expected.numerology)
