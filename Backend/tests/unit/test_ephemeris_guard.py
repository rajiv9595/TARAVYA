"""Tests for strict Swiss Ephemeris .se1 guards, range errors, and C-state concurrency."""

from __future__ import annotations

import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pytest
import swisseph as swe
from src.astro_engine.core.ephemeris import REQUIRED_EPHE_FILES, EphemerisEngine
from src.astro_engine.core.exceptions import (
    EphemerisFallbackError,
    EphemerisFileError,
    EphemerisRangeError,
)
from src.astro_engine.core.julian import datetime_utc_to_jd_ut
from src.astro_engine.core.types import Ayanamsa, NodeType, PlanetBody


@pytest.mark.unit
def test_missing_ephemeris_directory_raises_explicit_error(tmp_path: Path) -> None:
    """Non-existent ephe directory must fail immediately."""
    with pytest.raises(EphemerisFileError, match="does not exist"):
        EphemerisEngine(tmp_path / "nonexistent_ephe")


@pytest.mark.unit
@pytest.mark.parametrize("omitted_file", REQUIRED_EPHE_FILES)
def test_missing_required_se1_file_raises_explicit_error(
    tmp_path: Path,
    ephe_dir: Path,
    omitted_file: str,
) -> None:
    """Missing any single .se1 file must raise EphemerisFileError (never fall back)."""
    for filename in REQUIRED_EPHE_FILES:
        if filename != omitted_file:
            shutil.copy2(ephe_dir / filename, tmp_path / filename)

    with pytest.raises(EphemerisFileError, match=omitted_file):
        EphemerisEngine(tmp_path)


@pytest.mark.unit
def test_empty_se1_file_raises_explicit_error(tmp_path: Path, ephe_dir: Path) -> None:
    """Zero-byte .se1 file must be rejected."""
    for filename in REQUIRED_EPHE_FILES:
        shutil.copy2(ephe_dir / filename, tmp_path / filename)
    (tmp_path / "sepl_18.se1").write_bytes(b"")

    with pytest.raises(EphemerisFileError, match="empty"):
        EphemerisEngine(tmp_path)


@pytest.mark.unit
def test_moshier_fallback_flag_is_explicitly_rejected(
    ephemeris_engine: EphemerisEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If libswisseph ever returns FLG_MOSEPH, raise EphemerisFallbackError."""
    jd = datetime_utc_to_jd_ut(datetime(2000, 1, 1, 12, 0, tzinfo=UTC))

    def fake_calc_ut(
        _jd: float,
        _body: int,
        _flags: int,
    ) -> tuple[tuple[float, float, float, float, float, float], int]:
        return ((100.0, 0.0, 1.0, 1.0, 0.0, 0.0), swe.FLG_MOSEPH | swe.FLG_SPEED)

    monkeypatch.setattr(swe, "calc_ut", fake_calc_ut)
    with pytest.raises(EphemerisFallbackError, match="Moshier"):
        ephemeris_engine.calculate_planet_position(
            jd,
            PlanetBody.SUN,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
        )


@pytest.mark.unit
@pytest.mark.parametrize(
    "dt_utc",
    [
        datetime(1799, 12, 31, 12, 0, tzinfo=UTC),
        datetime(1800, 1, 1, 0, 0, tzinfo=UTC),
        datetime(2400, 1, 1, 0, 0, tzinfo=UTC),
        datetime(2450, 6, 15, 12, 0, tzinfo=UTC),
    ],
)
def test_out_of_range_dates_raise_ephemeris_range_error(
    ephemeris_engine: EphemerisEngine,
    dt_utc: datetime,
) -> None:
    """Dates outside the 1800-2399 V1 .se1 bounds must raise EphemerisRangeError."""
    jd = datetime_utc_to_jd_ut(dt_utc)
    with pytest.raises(EphemerisRangeError):
        ephemeris_engine.calculate_planet_position(
            jd,
            PlanetBody.SUN,
            ayanamsa=Ayanamsa.LAHIRI,
            node_type=NodeType.MEAN,
        )


@pytest.mark.unit
def test_valid_boundary_dates_succeed(ephemeris_engine: EphemerisEngine) -> None:
    """Dates within [1800-01-01 12:00 UTC, 2399-12-31 12:00 UTC] compute without fallback."""
    for dt_utc in (
        datetime(1800, 1, 1, 12, 0, tzinfo=UTC),
        datetime(2399, 12, 31, 12, 0, tzinfo=UTC),
    ):
        jd_info = ephemeris_engine.compute_julian_day_info(dt_utc)
        for body in (PlanetBody.SUN, PlanetBody.MOON, PlanetBody.CHIRON, PlanetBody.RAHU):
            pos = ephemeris_engine.calculate_planet_position(
                jd_info.jd_ut,
                body,
                ayanamsa=Ayanamsa.LAHIRI,
                node_type=NodeType.TRUE,
            )
            assert 0.0 <= pos.longitude < 360.0


@pytest.mark.unit
def test_concurrent_mixed_ayanamsas_do_not_corrupt_c_state(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Concurrent threads alternating ayanamsas must match single-threaded baselines exactly."""
    jd = datetime_utc_to_jd_ut(datetime(1992, 8, 15, 14, 30, tzinfo=UTC))
    configs = [
        (Ayanamsa.LAHIRI, NodeType.MEAN),
        (Ayanamsa.KRISHNAMURTI, NodeType.TRUE),
        (Ayanamsa.RAMAN, NodeType.MEAN),
        (Ayanamsa.TROPICAL, NodeType.TRUE),
    ]
    bodies = (
        PlanetBody.SUN,
        PlanetBody.MOON,
        PlanetBody.SATURN,
        PlanetBody.RAHU,
        PlanetBody.CHIRON,
    )

    baselines: dict[tuple[Ayanamsa, NodeType, PlanetBody], float] = {
        (aya, node, body): ephemeris_engine.calculate_planet_position(
            jd, body, ayanamsa=aya, node_type=node
        ).longitude
        for aya, node in configs
        for body in bodies
    }

    def worker(idx: int) -> tuple[tuple[Ayanamsa, NodeType, PlanetBody], float]:
        aya, node = configs[idx % len(configs)]
        body = bodies[idx % len(bodies)]
        pos = ephemeris_engine.calculate_planet_position(jd, body, ayanamsa=aya, node_type=node)
        return (aya, node, body), pos.longitude

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(worker, range(160)))

    for key, actual_lon in results:
        assert actual_lon == pytest.approx(baselines[key], abs=1e-12)
