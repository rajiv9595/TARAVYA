"""Unit tests for the Jagannatha Hora golden fixture calibration CLI."""

from __future__ import annotations

import io
import json
from datetime import UTC, date, datetime, time
from pathlib import Path

import pytest
from scripts.golden_fixture_cli import (
    build_template_fixture,
    format_comparison_report,
    main,
    parse_jhora_longitude,
    run_compare,
    run_interactive_add,
)
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.julian import datetime_utc_to_jd_ut
from src.astro_engine.core.types import Ayanamsa, HouseSystem, NodeType, PlanetBody, PlanetPosition
from src.astro_engine.vedic.constants import Rashi
from src.astro_engine.vedic.panchang import Vara
from src.astro_engine.vedic.vargas import VargaDivision

from tests.golden.harness import evaluate_golden_fixture
from tests.golden.schema import GoldenChartFixture


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0", 0.0),
        ("0.0", 0.0),
        ("256.515696", 256.515696),
        ("256:30:56.5", 256.0 + 30.0 / 60.0 + 56.5 / 3600.0),
        ("0:00:00", 0.0),
        ("359:59:59.9", 359.0 + 59.0 / 60.0 + 59.9 / 3600.0),
        ("256°30'56.5\"", 256.0 + 30.0 / 60.0 + 56.5 / 3600.0),
        ("359°59'59.9\"", 359.0 + 59.0 / 60.0 + 59.9 / 3600.0),
        ("16°30'56.5\" Sag", 256.0 + 30.0 / 60.0 + 56.5 / 3600.0),
        ("16:30:56.5 Sag", 256.0 + 30.0 / 60.0 + 56.5 / 3600.0),
        ("Sag 16:30:56.5", 256.0 + 30.0 / 60.0 + 56.5 / 3600.0),
        ("Sagittarius 16.5", 256.5),
        ("16 Sg 30' 56.50\"", 256.0 + 30.0 / 60.0 + 56.5 / 3600.0),
        ("0 Ar 00' 00.00\"", 0.0),
    ],
)
def test_parse_jhora_longitude_formats(raw: str, expected: float) -> None:
    """Decimal, DMS, and JHora sign-degree strings parse to exact [0, 360) degrees."""
    assert parse_jhora_longitude(raw) == pytest.approx(expected, abs=1e-9)


@pytest.mark.unit
@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "-0.1",
        "360.0",
        "30°00'00\" Ari",
        "10:60:00",
        "10:00:60",
        "10 Foo 00' 00\"",
        "nan",
        "not_a_longitude",
    ],
)
def test_parse_jhora_longitude_rejects_invalid(raw: str) -> None:
    """Out-of-range, malformed, or unknown-sign strings raise ValueError."""
    with pytest.raises(ValueError):
        parse_jhora_longitude(raw)


@pytest.mark.unit
def test_cli_template_generates_schema_valid_empty_skeleton(tmp_path: Path) -> None:
    """The `template` command writes a schema-valid empty skeleton without fake data."""
    out_file = tmp_path / "sample_tpl.json"
    code = main(
        [
            "template",
            "--id",
            "sample_tpl",
            "--out",
            str(out_file),
            "--date",
            "1995-05-15",
            "--time",
            "08:30:00",
            "--lat",
            "19.076",
            "--lon",
            "72.8777",
            "--tz",
            "Asia/Kolkata",
            "--ayanamsa",
            "krishnamurti",
            "--house-system",
            "placidus",
            "--node-type",
            "true",
        ]
    )
    assert code == 0
    assert out_file.is_file()

    payload = json.loads(out_file.read_text(encoding="utf-8"))
    fixture = GoldenChartFixture.model_validate(payload)
    assert fixture.status == "template"
    assert fixture.fixture_id == "sample_tpl"
    assert fixture.expected.planets_deg == {}
    assert fixture.expected.ascendant_deg is None
    assert fixture.expected.midheaven_deg is None
    assert fixture.config.ayanamsa == Ayanamsa.KRISHNAMURTI
    assert fixture.config.house_system == HouseSystem.PLACIDUS
    assert fixture.config.node_type == NodeType.TRUE


@pytest.mark.unit
def test_run_interactive_add_builds_verified_fixture(tmp_path: Path) -> None:
    """The interactive `add` workflow parses JHora DMS inputs and validates strictly."""
    answers = iter(
        [
            "interactive_sample",  # Fixture ID
            "",  # Description (default)
            "",  # Source software reference (default)
            "2000-01-01",  # Birth date
            "12:00:00",  # Birth time
            "28.6139",  # Latitude
            "77.2090",  # Longitude
            "UTC",  # IANA timezone
            "",  # Ayanamsa (default lahiri)
            "",  # House system (default whole_sign)
            "",  # Node type (default mean)
            "16 Sg 30' 56.50\"",  # JHora Ascendant
            "",  # JHora Midheaven (skip)
            "256:30:56.5",  # Sun
            "Sag 16:30:56.5",  # Moon
            "",  # Mars
            "",  # Mercury
            "",  # Jupiter
            "",  # Venus
            "",  # Saturn
            "",  # Rahu
            "",  # Ketu
            "leo",  # D9 Navamsa Lagna
            "10",  # Tithi
            "somavara",  # Vara
            "saturn",  # Vimshottari Mahadasha lord
            "venus",  # KP Cusp 1 Sub-lord
        ]
    )
    out_file = tmp_path / "interactive_sample.json"
    stream = io.StringIO()

    saved_path = run_interactive_add(
        out_path=out_file,
        input_fn=lambda _prompt: next(answers),
        out_stream=stream,
    )

    assert saved_path == out_file
    assert next(answers, None) is None
    assert "[SAVED]" in stream.getvalue()

    fixture = GoldenChartFixture.model_validate(json.loads(out_file.read_text(encoding="utf-8")))
    expected_dms = 256.0 + 30.0 / 60.0 + 56.5 / 3600.0
    assert fixture.status == "verified"
    assert fixture.fixture_id == "interactive_sample"
    assert fixture.expected.ascendant_deg == pytest.approx(expected_dms, abs=1e-9)
    assert fixture.expected.midheaven_deg is None
    assert fixture.expected.planets_deg[PlanetBody.SUN] == pytest.approx(expected_dms, abs=1e-9)
    assert fixture.expected.planets_deg[PlanetBody.MOON] == pytest.approx(expected_dms, abs=1e-9)
    assert fixture.expected.vedic is not None
    assert fixture.expected.vedic.varga_signs == {VargaDivision.D9: {"lagna": Rashi.LEO}}
    assert fixture.expected.vedic.panchang is not None
    assert fixture.expected.vedic.panchang.tithi_number == 10
    assert fixture.expected.vedic.panchang.vara == Vara.SOMAVARA
    assert fixture.expected.vedic.vimshottari_birth_lord == PlanetBody.SATURN
    assert fixture.expected.kp is not None
    assert fixture.expected.kp.cusp_sub_lords == {1: PlanetBody.VENUS}


@pytest.mark.unit
def test_cli_compare_pass_fail_json_out_and_template_guard(
    tmp_path: Path,
    ephe_dir: Path,
    ephemeris_engine: EphemerisEngine,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`compare` reports PASS/FAIL accurately, exports JSON, and enforces the template guard."""
    jd_ut = datetime_utc_to_jd_ut(datetime(2000, 1, 1, 12, 0, 0, tzinfo=UTC))
    sun_pos = ephemeris_engine.calculate_planet_position(
        jd_ut,
        PlanetBody.SUN,
        ayanamsa=Ayanamsa.LAHIRI,
        node_type=NodeType.MEAN,
    )

    tpl = build_template_fixture(
        fixture_id="synth_tpl",
        birth_date=date(2000, 1, 1),
        birth_time=time(12, 0, 0),
        latitude=28.6139,
        longitude=77.2090,
        iana_timezone="UTC",
        ayanamsa=Ayanamsa.LAHIRI,
        house_system=HouseSystem.WHOLE_SIGN,
        node_type=NodeType.MEAN,
    )
    scan_dir = tmp_path / "scan"
    scan_dir.mkdir()
    tpl_path = scan_dir / "01_synth_tpl.json"
    tpl_path.write_text(
        json.dumps(tpl.model_dump(mode="json", exclude_none=False), indent=2),
        encoding="utf-8",
    )

    pass_payload = tpl.model_dump(mode="json", exclude_none=True)
    pass_payload["fixture_id"] = "synth_pass"
    pass_payload["status"] = "verified"
    pass_payload["expected"] = {"planets_deg": {"sun": sun_pos.longitude}}
    pass_path = scan_dir / "02_synth_pass.json"
    pass_path.write_text(json.dumps(pass_payload, indent=2), encoding="utf-8")

    fail_payload = json.loads(json.dumps(pass_payload))
    fail_payload["fixture_id"] = "synth_fail"
    fail_payload["expected"] = {"planets_deg": {"sun": (sun_pos.longitude + 0.5) % 360.0}}
    fail_path = tmp_path / "synth_fail.json"
    fail_path.write_text(json.dumps(fail_payload, indent=2), encoding="utf-8")

    json_out = tmp_path / "report.json"

    # 1. Single-file PASS + --json-out
    exit_pass = main(
        [
            "compare",
            "--fixture",
            str(pass_path),
            "--ephe-dir",
            str(ephe_dir),
            "--json-out",
            str(json_out),
        ]
    )
    out_pass = capsys.readouterr().out
    assert exit_pass == 0
    assert "PASS" in out_pass
    assert "failed=0" in out_pass
    report_json = json.loads(json_out.read_text(encoding="utf-8"))
    assert report_json["fixtures_evaluated"] == 1
    assert report_json["passed_checks"] == 1
    assert report_json["failed_checks"] == 0
    assert report_json["max_delta_arcsec"] == pytest.approx(0.0, abs=1e-4)

    # 2. Single-file FAIL
    exit_fail = main(["compare", "--fixture", str(fail_path), "--ephe-dir", str(ephe_dir)])
    out_fail = capsys.readouterr().out
    assert exit_fail == 1
    assert "FAIL" in out_fail
    assert "failed=1" in out_fail

    # 3. Directory scan safely skips template while passing verified fixture
    exit_scan = main(["compare", "--fixtures-dir", str(scan_dir), "--ephe-dir", str(ephe_dir)])
    out_scan = capsys.readouterr().out
    assert exit_scan == 0
    assert "SKIPPED" in out_scan
    assert "PASS" in out_scan

    # 4. Explicit --fixture on a template MUST return exit 1
    exit_tpl = main(["compare", "--fixture", str(tpl_path), "--ephe-dir", str(ephe_dir)])
    out_tpl = capsys.readouterr().out
    assert exit_tpl == 1
    assert "SKIPPED" in out_tpl

    # 5. Empty directory returns exit 0 cleanly
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    exit_empty = main(["compare", "--fixtures-dir", str(empty_dir), "--ephe-dir", str(ephe_dir)])
    _ = capsys.readouterr()
    assert exit_empty == 0


@pytest.mark.unit
def test_compare_wraparound_0_360_arcsec_math(
    tmp_path: Path,
    ephe_dir: Path,
    ephemeris_engine: EphemerisEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Arc-second deltas wrap cleanly across 0°/360° in evaluation and CLI output."""
    monkeypatch.setattr(
        EphemerisEngine,
        "calculate_planet_position",
        lambda _self, _jd, body, *, ayanamsa, node_type: PlanetPosition(
            body=body,
            longitude=359.9998,
            latitude=0.0,
            distance_au=1.0,
            speed_longitude=1.0,
            speed_latitude=0.0,
            speed_distance=0.0,
            is_retrograde=False,
            ayanamsa=ayanamsa,
        ),
    )

    tpl = build_template_fixture(
        fixture_id="wrap_pass",
        birth_date=date(2000, 1, 1),
        birth_time=time(12, 0, 0),
        latitude=28.6139,
        longitude=77.2090,
        iana_timezone="UTC",
        ayanamsa=Ayanamsa.LAHIRI,
        house_system=HouseSystem.WHOLE_SIGN,
        node_type=NodeType.MEAN,
    )

    pass_payload = tpl.model_dump(mode="json", exclude_none=True)
    pass_payload["status"] = "verified"
    pass_payload["expected"] = {"planets_deg": {"sun": 0.0}}
    pass_fixture = GoldenChartFixture.model_validate(pass_payload)
    pass_report = evaluate_golden_fixture(pass_fixture, ephemeris_engine)
    assert pass_report.all_passed is True
    assert pass_report.max_delta_arcsec == pytest.approx(0.0002 * 3600.0, abs=1e-3)

    formatted_pass = format_comparison_report(pass_report)
    assert "Field" in formatted_pass
    assert "JHora Reference" in formatted_pass
    assert "TARAVYA Computed" in formatted_pass
    assert '0.7200"' in formatted_pass
    assert "PASS" in formatted_pass

    fail_payload = dict(pass_payload)
    fail_payload["fixture_id"] = "wrap_fail"
    fail_payload["expected"] = {"planets_deg": {"sun": 0.03}}
    fail_path = tmp_path / "wrap_fail.json"
    fail_path.write_text(json.dumps(fail_payload, indent=2), encoding="utf-8")

    stream = io.StringIO()
    exit_code = run_compare(
        fixture_path=fail_path,
        fixtures_dir=tmp_path,
        ephe_dir=ephe_dir,
        json_out=None,
        out_stream=stream,
    )
    assert exit_code == 1
    output = stream.getvalue()
    assert '108.7200"' in output
    assert "FAIL" in output
