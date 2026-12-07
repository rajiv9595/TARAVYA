"""Arc-second and Vedic verification harness for Golden Test fixtures."""

from __future__ import annotations

import json
from pathlib import Path

from src.astro_engine.core.ayanamsa import calculate_ayanamsa_ut
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.houses import calculate_houses
from src.astro_engine.core.timezone import LocalizedTimestamp, local_to_utc, resolve_iana_timezone
from src.astro_engine.core.types import GeoLocation, PlanetBody, normalize_degrees
from src.astro_engine.vedic.chart import compute_vedic_chart_from_utc
from src.astro_engine.vedic.config import (
    CombustionOrbs,
    CombustionRule,
    ManglikConfig,
    StationarySpeedThresholds,
    VedicConfig,
)

from tests.golden.schema import GoldenChartFixture, GoldenVedicExpected, GoldenVedicRulesConfig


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
                    body = PlanetBody(key)
                    assert chart.planets[body].rashi == exp_rashi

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


def verify_golden_fixture(fixture: GoldenChartFixture, engine: EphemerisEngine) -> None:
    """Execute full timezone -> JD -> ayanamsa/planets/houses/vedic verification for a fixture."""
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
        assert localized.utc_datetime == fixture.expected.utc_datetime, (
            f"{fixture.fixture_id}: UTC mismatch "
            f"(actual={localized.utc_datetime.isoformat()}, "
            f"expected={fixture.expected.utc_datetime.isoformat()})"
        )

    jd_info = engine.compute_julian_day_info(localized.utc_datetime)
    if fixture.expected.jd_ut is not None:
        jd_diff = abs(jd_info.jd_ut - fixture.expected.jd_ut)
        assert jd_diff <= fixture.tolerances.jd_ut_tolerance_days, (
            f"{fixture.fixture_id}: JD_UT drift {jd_diff:.9f} > "
            f"{fixture.tolerances.jd_ut_tolerance_days}"
        )

    if fixture.expected.ayanamsa_deg is not None:
        aya = calculate_ayanamsa_ut(
            jd_info.jd_ut,
            ayanamsa=fixture.config.ayanamsa,
            engine=engine,
        )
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
        assert retro_found == (expected_retro & tested_bodies), (
            f"{fixture.fixture_id}: retrograde mismatch "
            f"(actual={sorted(retro_found)}, expected={sorted(expected_retro & tested_bodies)})"
        )

    if fixture.expected.vedic is not None:
        _verify_vedic_outputs(fixture, fixture.expected.vedic, localized, location, engine)
