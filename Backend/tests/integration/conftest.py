"""Fixtures for live PostgreSQL 16 and Redis 7 integration tests."""

from __future__ import annotations

import os

import pytest
from src.core.config import Settings

from tests.conftest import TEST_JWT_SECRET


@pytest.fixture(scope="session")
def integration_settings() -> Settings:
    """Build Settings pointing at the local Docker Compose or CI Postgres 16 + Redis services."""
    database_url = os.environ.get(
        "TARAVYA_DATABASE_URL",
        "postgresql+asyncpg://taravya:taravya_dev_password@localhost:5434/taravya",
    )
    redis_url = os.environ.get("TARAVYA_REDIS_URL", "redis://localhost:6379/0")
    jwt_secret = os.environ.get("TARAVYA_JWT_SECRET_KEY", TEST_JWT_SECRET)
    return Settings(
        env="test",
        database_url=database_url,
        redis_url=redis_url,
        jwt_secret_key=jwt_secret,
        db_pool_size=5,
        db_max_overflow=5,
        db_statement_timeout_ms=5000,
    )
