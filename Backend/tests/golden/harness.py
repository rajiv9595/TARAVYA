"""Arc-second, Vedic, KP, Jaimini, Numerology & Western verification harness."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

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


@dataclass(frozen=True, slots=True)
class GoldenCheckRow:
    """Single verified assertion row produced during fixture comparison."""

    field: str
    reference: str
    computed: str
    delta_arcsec: float | None
    tolerance: str
    passed: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize row for machine-readable JSON reports."""
        return {
            "field": self.field,
            "reference": self.reference,
            "computed": self.computed,
            "delta_arcsec": self.delta_arcsec,
            "tolerance": self.tolerance,
            "status": "PASS" if self.passed else "FAIL",
        }


@dataclass(frozen=True, slots=True)
class GoldenComparisonReport:
    """Structured per-fixture verification report."""

    fixture_id: str
    status: Literal["verified", "template"]
    skipped: bool
    rows: tuple[GoldenCheckRow, ...]
    total_checks: int
    passed_checks: int
    failed_checks: int
    max_delta_arcsec: float

    @property
    def all_passed(self) -> bool:
        """Return True when not skipped and zero checks failed."""
        return not self.skipped and self.failed_checks == 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize report for JSON export."""
        return {
            "fixture_id": self.fixture_id,
            "fixture_status": self.status,
            "skipped": self.skipped,
            "total_checks": self.total_checks,
            "passed_checks": self.passed_checks,
            "failed_checks": self.failed_checks,
            "max_delta_arcsec": self.max_delta_arcsec,
            "rows": [row.to_dict() for row in self.rows],
        }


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


def load_golden_fixtures(
    fixtures_dir: Path,
    *,
    include_templates: bool = False,
) -> list[GoldenChartFixture]:
    """Load and schema-validate ``*.json`` fixtures in ``fixtures_dir``."""
    if not fixtures_dir.is_dir():
        return []
    fixtures: list[GoldenChartFixture] = []
    for path in sorted(fixtures_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        parsed = GoldenChartFixture.model_validate(payload)
        if not include_templates and parsed.status == "template":
            continue
        fixtures.append(parsed)
    return fixtures


def _angle_row(
    field: str,
    actual_deg: float,
    expected_deg: float,
    tol_arcsec: float,
) -> GoldenCheckRow:
    delta = angular_distance_arcsec(actual_deg, expected_deg)
    return GoldenCheckRow(
        field=field,
        reference=f"{expected_deg:.6f}°",
        computed=f"{actual_deg:.6f}°",
        delta_arcsec=delta,
        tolerance=f'{tol_arcsec:.3f}"',
        passed=(delta <= tol_arcsec),
    )


def _exact_row(
    field: str,
    actual_val: object,
    expected_val: object,
    *,
    passed: bool | None = None,
    tolerance: str = "exact",
) -> GoldenCheckRow:
    is_ok = (actual_val == expected_val) if passed is None else passed
    return GoldenCheckRow(
        field=field,
        reference=str(expected_val),
        computed=str(actual_val),
        delta_arcsec=None,
        tolerance=tolerance,
        passed=is_ok,
    )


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


def _collect_vedic_rows(
    fixture: GoldenChartFixture,
    vedic_expected: GoldenVedicExpected,
    localized: LocalizedTimestamp,
    location: GeoLocation,
    engine: EphemerisEngine,
) -> list[GoldenCheckRow]:
    rows: list[GoldenCheckRow] = []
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
                actual_rashi = (
                    chart.lagna.rashi if key == "lagna" else chart.planets[PlanetBody(key)].rashi
                )
                rows.append(
                    _exact_row(f"vedic.{div.value}.{key}", actual_rashi.name, exp_rashi.name)
                )

    if vedic_expected.panchang is not None:
        pe = vedic_expected.panchang
        if pe.sunrise_utc is not None:
            diff_s = abs((ctx.panchang.sunrise_utc - pe.sunrise_utc).total_seconds())
            rows.append(
                _exact_row(
                    "vedic.panchang.sunrise_utc",
                    ctx.panchang.sunrise_utc.isoformat(),
                    pe.sunrise_utc.isoformat(),
                    passed=(diff_s <= fixture.tolerances.sunrise_tolerance_seconds),
                    tolerance=f"{fixture.tolerances.sunrise_tolerance_seconds}s",
                )
            )
        if pe.sunset_utc is not None:
            diff_s = abs((ctx.panchang.sunset_utc - pe.sunset_utc).total_seconds())
            rows.append(
                _exact_row(
                    "vedic.panchang.sunset_utc",
                    ctx.panchang.sunset_utc.isoformat(),
                    pe.sunset_utc.isoformat(),
                    passed=(diff_s <= fixture.tolerances.sunrise_tolerance_seconds),
                    tolerance=f"{fixture.tolerances.sunrise_tolerance_seconds}s",
                )
            )
        if pe.vara is not None:
            rows.append(_exact_row("vedic.panchang.vara", ctx.panchang.vara.value, pe.vara.value))
        if pe.tithi_number is not None:
            rows.append(
                _exact_row(
                    "vedic.panchang.tithi_number", ctx.panchang.tithi.number, pe.tithi_number
                )
            )
        if pe.paksha is not None:
            rows.append(
                _exact_row(
                    "vedic.panchang.paksha", ctx.panchang.tithi.paksha.value, pe.paksha.value
                )
            )
        if pe.nakshatra_number is not None:
            rows.append(
                _exact_row(
                    "vedic.panchang.nakshatra_number",
                    ctx.panchang.nakshatra.number,
                    pe.nakshatra_number,
                )
            )
        if pe.yoga_number is not None:
            rows.append(
                _exact_row("vedic.panchang.yoga_number", ctx.panchang.yoga.number, pe.yoga_number)
            )
        if pe.karana_name is not None:
            rows.append(
                _exact_row("vedic.panchang.karana_name", ctx.panchang.karana.name, pe.karana_name)
            )

    if vedic_expected.vimshottari_birth_lord is not None:
        rows.append(
            _exact_row(
                "vedic.vimshottari.birth_lord",
                ctx.vimshottari.birth_dasha_lord.value,
                vedic_expected.vimshottari_birth_lord.value,
            )
        )
    if vedic_expected.vimshottari_balance_years is not None:
        diff_y = abs(
            ctx.vimshottari.balance_at_birth_years - vedic_expected.vimshottari_balance_years
        )
        rows.append(
            _exact_row(
                "vedic.vimshottari.balance_years",
                f"{ctx.vimshottari.balance_at_birth_years:.6f}",
                f"{vedic_expected.vimshottari_balance_years:.6f}",
                passed=(diff_y <= fixture.tolerances.dasha_balance_tolerance_years),
                tolerance=f"{fixture.tolerances.dasha_balance_tolerance_years}y",
            )
        )
    if vedic_expected.sav_by_sign is not None:
        rows.append(
            _exact_row(
                "vedic.ashtakavarga.sav",
                ctx.ashtakavarga.sav_by_sign,
                vedic_expected.sav_by_sign,
            )
        )
    if vedic_expected.shadbala_virupas is not None:
        for body, exp_v in vedic_expected.shadbala_virupas.items():
            actual_v = ctx.shadbala.planets[body].total_virupas
            rows.append(
                _exact_row(
                    f"vedic.shadbala.{body.value}",
                    f"{actual_v:.3f}",
                    f"{exp_v:.3f}",
                    passed=(abs(actual_v - exp_v) <= fixture.tolerances.shadbala_virupa_tolerance),
                    tolerance=f"{fixture.tolerances.shadbala_virupa_tolerance}v",
                )
            )
    if vedic_expected.expected_yoga_codes is not None:
        detected_codes = {y.code for y in ctx.yogas}
        expected_set = set(vedic_expected.expected_yoga_codes)
        rows.append(
            _exact_row(
                "vedic.yogas",
                sorted(detected_codes & expected_set),
                sorted(expected_set),
                passed=expected_set.issubset(detected_codes),
            )
        )
    return rows


def _collect_kp_rows(
    fixture: GoldenChartFixture,
    kp_expected: GoldenKPExpected,
    localized: LocalizedTimestamp,
    location: GeoLocation,
    engine: EphemerisEngine,
) -> list[GoldenCheckRow]:
    rows: list[GoldenCheckRow] = []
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
            rows.append(
                _exact_row(
                    f"kp.cusp_{cusp_num}.sub_lord",
                    ctx.cusps[cusp_num - 1].lords.sub_lord.value,
                    exp_sub.value,
                )
            )
    if kp_expected.planet_sub_lords is not None:
        for body, exp_sub in kp_expected.planet_sub_lords.items():
            rows.append(
                _exact_row(
                    f"kp.planet.{body.value}.sub_lord",
                    ctx.planets[body].lords.sub_lord.value,
                    exp_sub.value,
                )
            )
    if kp_expected.ruling_day_lord is not None:
        rows.append(
            _exact_row(
                "kp.ruling.day_lord",
                ctx.ruling_planets.day_lord.value,
                kp_expected.ruling_day_lord.value,
            )
        )
    if kp_expected.house_significators is not None:
        for h_num, exp_sigs in kp_expected.house_significators.items():
            actual_sigs = set(ctx.significators.by_house[h_num].all_significators)
            exp_set = set(exp_sigs)
            rows.append(
                _exact_row(
                    f"kp.house_{h_num}.significators",
                    sorted(b.value for b in (actual_sigs & exp_set)),
                    sorted(b.value for b in exp_set),
                    passed=exp_set.issubset(actual_sigs),
                )
            )
    return rows


def _collect_jaimini_rows(
    fixture: GoldenChartFixture,
    jaimini_expected: GoldenJaiminiExpected,
    jd_ut: float,
    lagna_deg: float,
    engine: EphemerisEngine,
) -> list[GoldenCheckRow]:
    rows: list[GoldenCheckRow] = []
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
        rows.append(
            _exact_row(
                "jaimini.atmakaraka", karakas.atmakaraka.value, jaimini_expected.atmakaraka.value
            )
        )
    if jaimini_expected.karakamsha_rashi is not None:
        rows.append(
            _exact_row(
                "jaimini.karakamsha",
                karakas.karakamsha_rashi.name,
                jaimini_expected.karakamsha_rashi.name,
            )
        )
    if jaimini_expected.arudha_lagna_rashi is not None:
        rows.append(
            _exact_row(
                "jaimini.arudha_lagna",
                padas.arudha_lagna.pada_rashi.name,
                jaimini_expected.arudha_lagna_rashi.name,
            )
        )
    if jaimini_expected.upapada_lagna_rashi is not None:
        rows.append(
            _exact_row(
                "jaimini.upapada_lagna",
                padas.upapada_lagna.pada_rashi.name,
                jaimini_expected.upapada_lagna_rashi.name,
            )
        )
    return rows


def _collect_western_rows(
    fixture: GoldenChartFixture,
    western_expected: GoldenWesternExpected,
    localized: LocalizedTimestamp,
    location: GeoLocation,
    engine: EphemerisEngine,
) -> list[GoldenCheckRow]:
    rows: list[GoldenCheckRow] = []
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
        rows.append(
            _exact_row(
                "western.ascendant_sign",
                ctx.ascendant_sign.value,
                western_expected.ascendant_sign.value,
            )
        )
    if western_expected.midheaven_sign is not None:
        rows.append(
            _exact_row(
                "western.midheaven_sign",
                ctx.midheaven_sign.value,
                western_expected.midheaven_sign.value,
            )
        )
    if western_expected.tropical_planets_deg is not None:
        for body, exp_lon in western_expected.tropical_planets_deg.items():
            rows.append(
                _angle_row(
                    f"western.{body.value}",
                    ctx.planets[body].position.longitude,
                    exp_lon,
                    fixture.tolerances.planet_longitude_arcsec,
                )
            )
    return rows


def _collect_numerology_rows(
    fixture: GoldenChartFixture,
    num_expected: GoldenNumerologyExpected,
) -> list[GoldenCheckRow]:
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
    rows: list[GoldenCheckRow] = []
    if num_expected.birth_number_reduced is not None:
        rows.append(
            _exact_row(
                "numerology.birth_number",
                prof.birth_number.reduced,
                num_expected.birth_number_reduced,
            )
        )
    if num_expected.life_path_reduced is not None:
        rows.append(
            _exact_row(
                "numerology.life_path", prof.life_path.reduced, num_expected.life_path_reduced
            )
        )
    if num_expected.expression_reduced is not None:
        rows.append(
            _exact_row(
                "numerology.expression",
                prof.expression_number.reduced,
                num_expected.expression_reduced,
            )
        )
    return rows


def evaluate_golden_fixture(
    fixture: GoldenChartFixture,
    engine: EphemerisEngine,
) -> GoldenComparisonReport:
    """Evaluate all reference assertions in ``fixture`` without short-circuiting."""
    if fixture.status == "template":
        return GoldenComparisonReport(
            fixture_id=fixture.fixture_id,
            status="template",
            skipped=True,
            rows=(),
            total_checks=0,
            passed_checks=0,
            failed_checks=0,
            max_delta_arcsec=0.0,
        )

    rows: list[GoldenCheckRow] = []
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
        rows.append(
            _exact_row(
                "utc_datetime",
                localized.utc_datetime.isoformat(),
                fixture.expected.utc_datetime.isoformat(),
                passed=(localized.utc_datetime == fixture.expected.utc_datetime),
            )
        )

    jd_info = engine.compute_julian_day_info(localized.utc_datetime)
    if fixture.expected.jd_ut is not None:
        jd_diff = abs(jd_info.jd_ut - fixture.expected.jd_ut)
        rows.append(
            _exact_row(
                "jd_ut",
                f"{jd_info.jd_ut:.8f}",
                f"{fixture.expected.jd_ut:.8f}",
                passed=(jd_diff <= fixture.tolerances.jd_ut_tolerance_days),
                tolerance=f"{fixture.tolerances.jd_ut_tolerance_days}d",
            )
        )

    if fixture.expected.ayanamsa_deg is not None:
        aya = calculate_ayanamsa_ut(jd_info.jd_ut, ayanamsa=fixture.config.ayanamsa, engine=engine)
        rows.append(
            _angle_row(
                "ayanamsa",
                aya,
                fixture.expected.ayanamsa_deg,
                fixture.tolerances.ayanamsa_arcsec,
            )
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
        rows.append(
            _angle_row(
                "ascendant",
                houses.ascendant,
                fixture.expected.ascendant_deg,
                fixture.tolerances.house_cusp_arcsec,
            )
        )
    if fixture.expected.midheaven_deg is not None:
        rows.append(
            _angle_row(
                "midheaven",
                houses.midheaven,
                fixture.expected.midheaven_deg,
                fixture.tolerances.house_cusp_arcsec,
            )
        )
    if fixture.expected.house_cusps_deg is not None:
        for idx, (actual_cusp, expected_cusp) in enumerate(
            zip(houses.cusps, fixture.expected.house_cusps_deg, strict=True),
            start=1,
        ):
            rows.append(
                _angle_row(
                    f"house_cusp_{idx}",
                    actual_cusp,
                    expected_cusp,
                    fixture.tolerances.house_cusp_arcsec,
                )
            )

    retro_found: set[str] = set()
    for body, expected_lon in fixture.expected.planets_deg.items():
        pos = engine.calculate_planet_position(
            jd_info.jd_ut,
            body,
            ayanamsa=fixture.config.ayanamsa,
            node_type=fixture.config.node_type,
        )
        rows.append(
            _angle_row(
                body.value,
                pos.longitude,
                expected_lon,
                fixture.tolerances.planet_longitude_arcsec,
            )
        )
        if pos.is_retrograde:
            retro_found.add(body.value)

    if fixture.expected.retrograde_planets is not None:
        expected_retro = {b.value for b in fixture.expected.retrograde_planets}
        tested_bodies = {b.value for b in fixture.expected.planets_deg}
        rows.append(
            _exact_row(
                "retrograde_planets",
                sorted(retro_found),
                sorted(expected_retro & tested_bodies),
            )
        )

    if fixture.expected.vedic is not None:
        rows.extend(
            _collect_vedic_rows(fixture, fixture.expected.vedic, localized, location, engine)
        )
    if fixture.expected.kp is not None:
        rows.extend(_collect_kp_rows(fixture, fixture.expected.kp, localized, location, engine))
    if fixture.expected.jaimini is not None:
        rows.extend(
            _collect_jaimini_rows(
                fixture, fixture.expected.jaimini, jd_info.jd_ut, houses.ascendant, engine
            )
        )
    if fixture.expected.western is not None:
        rows.extend(
            _collect_western_rows(fixture, fixture.expected.western, localized, location, engine)
        )
    if fixture.expected.numerology is not None:
        rows.extend(_collect_numerology_rows(fixture, fixture.expected.numerology))

    passed_count = sum(1 for r in rows if r.passed)
    failed_count = len(rows) - passed_count
    deltas = [r.delta_arcsec for r in rows if r.delta_arcsec is not None]
    max_delta = max(deltas) if deltas else 0.0

    return GoldenComparisonReport(
        fixture_id=fixture.fixture_id,
        status="verified",
        skipped=False,
        rows=tuple(rows),
        total_checks=len(rows),
        passed_checks=passed_count,
        failed_checks=failed_count,
        max_delta_arcsec=max_delta,
    )


def verify_golden_fixture(fixture: GoldenChartFixture, engine: EphemerisEngine) -> None:
    """Assert every check in ``evaluate_golden_fixture`` passes."""
    report = evaluate_golden_fixture(fixture, engine)
    if report.skipped:
        return
    if not report.all_passed:
        failures = [
            f"{r.field} (ref={r.reference}, got={r.computed}, delta={r.delta_arcsec})"
            for r in report.rows
            if not r.passed
        ]
        raise AssertionError(
            f"{fixture.fixture_id}: {report.failed_checks}/{report.total_checks} checks failed:\n"
            + "\n".join(failures)
        )
