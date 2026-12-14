"""Offline regression tests for opt-in Gemini chat quota cooldown."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from scripts.smoke_live_provider_chain import _probe_settings
from src.core.exceptions import ExternalServiceError
from src.integrations import gemini_client
from src.integrations.gemini_client import GeminiLLMProvider, build_council_llm_provider
from src.integrations.openai_compat_client import ChainedLLMProvider


def _gemini_success() -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": json.dumps({"status": "ok"})}]},
                }
            ]
        },
    )


@pytest.mark.unit
@pytest.mark.asyncio
async def test_chat_quota_cooldown_prevents_repeat_429_and_expires(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = [1000.0]
    monkeypatch.setattr(gemini_client, "monotonic", lambda: now[0])
    # Dedicated test-only key, never used by the application.
    key = "gemini-quota-test-a"
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == key
        seen.append(request.url.path)
        if len(seen) == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "40"},
                json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "Mock quota"}},
            )
        return _gemini_success()

    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            first = GeminiLLMProvider(
                api_key=key,
                model_name="gemini-test-alpha",
                http_client=client,
                chat_quota_cooldown_seconds=20.0,
            )
            with pytest.raises(ExternalServiceError) as first_err:
                await first.generate_json(system_prompt="Test", user_prompt="Test")
            assert first_err.value.code == "GEMINI_CHAT_ERROR"
            assert len(seen) == 1

            # New provider instance represents a separate consultation.
            second = GeminiLLMProvider(
                api_key=key,
                model_name="gemini-test-alpha",
                http_client=client,
                chat_quota_cooldown_seconds=20.0,
            )
            with pytest.raises(ExternalServiceError) as cooldown_err:
                await second.generate_json(system_prompt="Test", user_prompt="Test")
            assert cooldown_err.value.code == "GEMINI_QUOTA_COOLDOWN"
            assert len(seen) == 1

            now[0] = 1041.0
            assert await second.generate_json(system_prompt="Test", user_prompt="Test") == {
                "status": "ok"
            }
            assert len(seen) == 2
    finally:
        gemini_client._CHAT_QUOTA_COOLDOWNS.pop(
            gemini_client._chat_cooldown_key(api_key=key, model_name="gemini-test-alpha"),
            None,
        )


@pytest.mark.unit
@pytest.mark.asyncio
async def test_cooldown_isolated_by_model_and_api_key() -> None:
    seen: list[tuple[str, str]] = []
    key_a = "gemini-quota-test-model-a"
    key_b = "gemini-quota-test-model-b"

    def handler(request: httpx.Request) -> httpx.Response:
        current_key = request.headers["x-goog-api-key"]
        model = request.url.path.rsplit("/", 1)[-1].split(":")[0]
        seen.append((current_key, model))
        if current_key == key_a and model == "gemini-quota-model-1":
            return httpx.Response(
                429,
                json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "Mock quota"}},
            )
        return _gemini_success()

    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:

            async def call(key: str, model: str) -> dict[str, Any]:
                provider = GeminiLLMProvider(
                    api_key=key,
                    model_name=model,
                    http_client=client,
                    chat_quota_cooldown_seconds=30,
                )
                return await provider.generate_json(system_prompt="Test", user_prompt="Test")

            with pytest.raises(ExternalServiceError):
                await call(key_a, "gemini-quota-model-1")
            assert await call(key_a, "gemini-quota-model-2") == {"status": "ok"}
            assert await call(key_b, "gemini-quota-model-1") == {"status": "ok"}
            assert len(seen) == 3
    finally:
        for key, model in seen:
            gemini_client._CHAT_QUOTA_COOLDOWNS.pop(
                gemini_client._chat_cooldown_key(api_key=key, model_name=model), None
            )


@pytest.mark.unit
@pytest.mark.asyncio
async def test_cooldown_is_disabled_by_default() -> None:
    key = "gemini-cooldown-disabled-test"
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            429,
            json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "Mock quota"}},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = GeminiLLMProvider(
            api_key=key, model_name="gemini-test-optout", http_client=client
        )
        for _ in range(2):
            with pytest.raises(ExternalServiceError) as exc:
                await provider.generate_json(system_prompt="Test", user_prompt="Test")
            assert exc.value.code == "GEMINI_CHAT_ERROR"
    assert calls == 2


@pytest.mark.unit
def test_builder_wires_optional_chat_quota_cooldown() -> None:
    settings = _probe_settings("test-nvidia-key")
    assert settings.gemini_chat_quota_cooldown_seconds == 0
    configured = settings.model_copy(update={"gemini_chat_quota_cooldown_seconds": 60.0})
    chain = build_council_llm_provider(configured)
    assert isinstance(chain, ChainedLLMProvider)
    gemini = dict(chain.providers)["gemini"]
    assert isinstance(gemini, GeminiLLMProvider)
    assert gemini._chat_quota_cooldown_seconds == 60.0


@pytest.mark.unit
def test_retry_after_header_is_bounded() -> None:
    duration = gemini_client._chat_cooldown_duration
    assert duration(configured_seconds=20.0, retry_after="90") == 90.0
    assert duration(configured_seconds=20.0, retry_after="800") == 300.0
    assert duration(configured_seconds=20.0, retry_after="nan") == 20.0
    assert duration(configured_seconds=20.0, retry_after="invalid") == 20.0
