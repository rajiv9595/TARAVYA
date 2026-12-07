"""Tests for the Golden Test harness, arc-second math, schema, and fixture runner."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError
from src.astro_engine.core.ephemeris import EphemerisEngine

from tests.golden.harness import (
    angular_distance_arcsec,
    assert_within_arcsec,
    evaluate_golden_fixture,
    load_golden_fixtures,
    verify_golden_fixture,
)
from tests.golden.schema import GoldenChartFixture

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


@pytest.mark.golden
def test_circular_angular_distance_handles_0_360_wraparound() -> None:
    """359 deg 59' 59\" vs 0 deg 00' 01\" must measure exactly 2.0 arc-seconds."""
    a = 359.0 + 59.0 / 60.0 + 59.0 / 3600.0
    b = 1.0 / 3600.0
    assert angular_distance_arcsec(a, b) == pytest.approx(2.0, abs=1e-6)
    assert angular_distance_arcsec(b, a) == pytest.approx(2.0, abs=1e-6)


@pytest.mark.golden
def test_assert_within_arcsec_raises_on_drift() -> None:
    """Tolerance violation must raise AssertionError with clear arc-second diff."""
    assert_within_arcsec(120.0, 120.0 + 0.5 / 3600.0, max_arcsec=1.0, label="sun")
    with pytest.raises(AssertionError, match="exceeds tolerance"):
        assert_within_arcsec(120.0, 120.0 + 2.0 / 3600.0, max_arcsec=1.0, label="sun")


@pytest.mark.golden
def test_golden_schema_rejects_invalid_and_incomplete_fixtures() -> None:
    """Fixture schema rejects unknown fields, bad SAV sums, and out-of-range longitudes."""
    with pytest.raises(ValidationError):
        GoldenChartFixture.model_validate(
            {
                "schema_version": "1.0",
                "fixture_id": "invalid_demo",
                "description": "Missing source reference and invalid lon",
                "source_reference": "JH",
                "birth": {
                    "local_date": "2000-01-01",
                    "local_time": "12:00:00",
                    "latitude": 28.6,
                    "longitude": 77.2,
                },
                "config": {
                    "ayanamsa": "lahiri",
                    "house_system": "whole_sign",
                    "node_type": "mean",
                },
                "expected": {
                    "planets_deg": {"sun": 400.0},
                },
            }
        )

    with pytest.raises(ValidationError, match="337"):
        GoldenChartFixture.model_validate(
            {
                "schema_version": "1.0",
                "fixture_id": "invalid_sav",
                "description": "Invalid SAV total check",
                "source_reference": "JH",
                "birth": {
                    "local_date": "2000-01-01",
                    "local_time": "12:00:00",
                    "latitude": 28.6,
                    "longitude": 77.2,
                },
                "config": {
                    "ayanamsa": "lahiri",
                    "house_system": "whole_sign",
                    "node_type": "mean",
                },
                "expected": {
                    "planets_deg": {"sun": 255.0},
                    "vedic": {
                        "sav_by_sign": [28] * 12,
                    },
                },
            }
        )


@pytest.mark.golden
def test_golden_fixtures_directory(ephemeris_engine: EphemerisEngine) -> None:
    """Validate and verify all user-supplied verified fixtures in tests/golden/fixtures/."""
    fixtures = load_golden_fixtures(FIXTURES_DIR)
    for fixture in fixtures:
        verify_golden_fixture(fixture, ephemeris_engine)


@pytest.mark.golden
def test_golden_schema_supports_kp_jaimini_western_numerology_blocks() -> None:
    """Schema accepts optional KP, Jaimini, Western, and Numerology validation blocks."""
    fixture = GoldenChartFixture.model_validate(
        {
            "schema_version": "1.0",
            "fixture_id": "schema_only_m2b_check",
            "description": "Schema shape check without running reference assertions",
            "source_reference": "Schema validation only",
            "birth": {
                "local_date": "2000-01-01",
                "local_time": "12:00:00",
                "latitude": 28.6139,
                "longitude": 77.2090,
            },
            "config": {
                "ayanamsa": "krishnamurti",
                "house_system": "placidus",
                "node_type": "mean",
                "kp_rules": {"ayanamsa": "krishnamurti_vp291", "node_type": "true"},
                "jaimini_rules": {"karaka_scheme": "eight_karaka_with_rahu"},
                "western_rules": {"include_minor_aspects": True},
                "numerology_input": {
                    "full_name": "Demo Name",
                    "birth_date": "2000-01-01",
                    "target_date": "2026-12-07",
                },
            },
            "expected": {
                "planets_deg": {"sun": 255.0},
                "kp": {"ruling_day_lord": "saturn"},
                "jaimini": {"atmakaraka": "sun", "arudha_lagna_rashi": 1},
                "western": {"ascendant_sign": "aries"},
                "numerology": {"birth_number_reduced": 1},
            },
        }
    )
    assert fixture.config.kp_rules is not None
    assert fixture.expected.jaimini is not None


@pytest.mark.golden
def test_template_fixture_is_schema_valid_and_skipped_safely(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Templates allow empty planets_deg and are explicitly skipped by evaluation harness."""
    template_fixture = GoldenChartFixture.model_validate(
        {
            "schema_version": "1.0",
            "status": "template",
            "fixture_id": "blank_jhora_template",
            "description": "Empty template awaiting JHora reference values",
            "source_reference": "Jagannatha Hora template (unverified)",
            "birth": {
                "local_date": "1990-01-01",
                "local_time": "12:00:00",
                "latitude": 28.6139,
                "longitude": 77.2090,
                "iana_timezone": "Asia/Kolkata",
            },
            "config": {
                "ayanamsa": "lahiri",
                "house_system": "whole_sign",
                "node_type": "mean",
            },
            "expected": {
                "planets_deg": {},
            },
        }
    )
    report = evaluate_golden_fixture(template_fixture, ephemeris_engine)
    assert report.skipped is True
    assert report.total_checks == 0

    with pytest.raises(ValueError, match="Verified golden fixtures must supply"):
        GoldenChartFixture.model_validate(
            {
                "schema_version": "1.0",
                "status": "verified",
                "fixture_id": "empty_verified_rejected",
                "description": "Verified fixture missing planets_deg must fail",
                "source_reference": "Jagannatha Hora",
                "birth": {
                    "local_date": "1990-01-01",
                    "local_time": "12:00:00",
                    "latitude": 28.6139,
                    "longitude": 77.2090,
                },
                "config": {
                    "ayanamsa": "lahiri",
                    "house_system": "whole_sign",
                    "node_type": "mean",
                },
                "expected": {
                    "planets_deg": {},
                },
            }
        )
