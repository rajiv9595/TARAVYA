"""Unit tests for core config validation, structured JSON logging, and HMAC primitives."""

from __future__ import annotations

import asyncio
import io
import json
import logging

import pytest
from pydantic import ValidationError
from src.core.config import Settings
from src.core.exceptions import SecurityError
from src.core.logging import CorrelationIdFilter, JsonLogFormatter, correlation_context
from src.core.security import compute_hmac_sha256_hex, verify_hmac_sha256


@pytest.mark.unit
def test_settings_rejects_sync_database_driver_and_bad_redis_scheme() -> None:
    """Settings must enforce asyncpg, redis/rediss schemes, and non-dev JWT secrets."""
    with pytest.raises(ValidationError, match="asyncpg"):
        Settings(
            database_url="mysql://user:pass@localhost:5434/taravya",
            redis_url="redis://localhost:6379/0",
        )

    with pytest.raises(ValidationError, match="redis://"):
        Settings(
            database_url="postgresql+asyncpg://user:pass@localhost:5434/taravya",
            redis_url="http://localhost:6379/0",
        )

    with pytest.raises(ValidationError, match="TARAVYA_JWT_SECRET_KEY"):
        Settings(
            env="production",
            database_url="postgresql+asyncpg://user:pass@localhost:5434/taravya",
            redis_url="redis://localhost:6379/0",
            jwt_secret_key=None,
        )

    with pytest.raises(ValidationError, match="TARAVYA_JWT_SECRET_KEY"):
        Settings(
            env="staging",
            database_url="postgresql+asyncpg://user:pass@localhost:5434/taravya",
            redis_url="redis://localhost:6379/0",
            jwt_secret_key="too-short",
        )


@pytest.mark.unit
def test_settings_loads_standard_render_environment_variable_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Render's standard database, Redis, and Gemini variables map to TARAVYA settings."""
    # CI sets TARAVYA_* variables; remove them so the test isolates standard Render aliases.
    monkeypatch.delenv("TARAVYA_DATABASE_URL", raising=False)
    monkeypatch.delenv("TARAVYA_REDIS_URL", raising=False)
    monkeypatch.delenv("TARAVYA_GEMINI_API_KEY", raising=False)
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://user:pass@db.example:5432/taravya?sslmode=require",
    )
    monkeypatch.setenv("REDIS_URL", "rediss://default:pass@redis.example:6379")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv(
        "TARAVYA_JWT_SECRET_KEY", "test-only-render-settings-secret-at-least-32-chars"
    )
    monkeypatch.setenv("TARAVYA_FALLBACK_LLM_BASE_URL", "https://llm.example/v1")
    monkeypatch.setenv("TARAVYA_FALLBACK_LLM_API_KEY", "test-fallback-key")

    settings = Settings(_env_file=None)

    assert (
        settings.database_url
        == "postgresql+asyncpg://user:pass@db.example:5432/taravya?ssl=require"
    )
    assert settings.redis_url == "rediss://default:pass@redis.example:6379"
    assert settings.gemini_api_key == "test-gemini-key"
    assert settings.fallback_llm_base_url == "https://llm.example/v1"
    assert settings.fallback_llm_api_key is not None
    assert settings.fallback_llm_api_key.get_secret_value() == "test-fallback-key"


@pytest.mark.unit
def test_structured_json_logging_outputs_correlation_id() -> None:
    """JsonLogFormatter emits valid JSON containing correlation_id and extra fields."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(CorrelationIdFilter())
    handler.setFormatter(JsonLogFormatter())

    logger = logging.getLogger("taravya.test.json")
    logger.handlers.clear()
    logger.propagate = False
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)

    with correlation_context("req-abc-123"):
        logger.info("chart requested", extra={"profile_id": "p_42"})

    parsed = json.loads(stream.getvalue().strip())
    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "taravya.test.json"
    assert parsed["correlation_id"] == "req-abc-123"
    assert parsed["message"] == "chart requested"
    assert parsed["extra"]["profile_id"] == "p_42"


@pytest.mark.unit
async def test_correlation_context_isolates_concurrent_async_tasks() -> None:
    """Concurrent asyncio tasks must maintain independent correlation IDs."""
    seen: dict[str, list[str | None]] = {}

    async def worker(cid: str) -> None:
        with correlation_context(cid):
            from src.core.logging import get_correlation_id

            before = get_correlation_id()
            await asyncio.sleep(0.01)
            after = get_correlation_id()
            seen[cid] = [before, after]

    await asyncio.gather(worker("cid-one"), worker("cid-two"), worker("cid-three"))
    assert seen == {
        "cid-one": ["cid-one", "cid-one"],
        "cid-two": ["cid-two", "cid-two"],
        "cid-three": ["cid-three", "cid-three"],
    }


@pytest.mark.unit
def test_hmac_sha256_signing_and_verification() -> None:
    """Constant-time HMAC verification validates authentic digests and rejects tampering."""
    secret = b"test_webhook_secret"
    payload = b'{"event":"test"}'
    sig = compute_hmac_sha256_hex(secret, payload)
    assert verify_hmac_sha256(secret, payload, sig) is True
    assert verify_hmac_sha256(secret, payload, sig.upper()) is True
    assert verify_hmac_sha256(secret, b'{"event":"tampered"}', sig) is False
    assert verify_hmac_sha256(secret, payload, "") is False

    with pytest.raises(SecurityError):
        compute_hmac_sha256_hex(b"", payload)
