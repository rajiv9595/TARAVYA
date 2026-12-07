"""Shared test fixtures for TARAVYA backend."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EPHE_DIR = Path(os.environ.get("TARAVYA_EPHE_DIR", str(BACKEND_ROOT / "ephe")))
TEST_JWT_SECRET = "taravya-test-only-jwt-signing-secret-min-32bytes"


@pytest.fixture(scope="session")
def test_jwt_secret() -> str:
    """Return an explicit non-production JWT HMAC secret for test runs."""
    return TEST_JWT_SECRET


@pytest.fixture(scope="session")
def ephe_dir() -> Path:
    """Return the path to the verified Swiss Ephemeris (.se1) directory."""
    return DEFAULT_EPHE_DIR


@pytest.fixture(scope="session")
def ephemeris_engine(ephe_dir: Path) -> EphemerisEngine:
    """Provide a session-scoped verified ``EphemerisEngine``."""
    return EphemerisEngine(ephe_dir)
