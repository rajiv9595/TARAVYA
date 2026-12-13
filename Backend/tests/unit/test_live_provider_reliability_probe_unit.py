"""Offline verification of the bounded real-provider adapter smoke fixture.

The test simulates BOTH provider HTTP endpoints and cannot spend API credits.
It verifies that the real TARAVYA builder, not the diagnostic gateway, inserts
the opt-in NVIDIA reasoning budget, and that a Gemini 429 cooldown is reused.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from scripts.smoke_live_provider_chain import (
    GEMINI_HOST,
    LIGHTNING_MODEL,
    NVIDIA_ENDPOINT,
    _run_probes,
)
from src.integrations.gemini_client import _CHAT_QUOTA_COOLDOWNS, _chat_cooldown_key


@pytest.mark.unit
@pytest.mark.asyncio
async def test_actual_provider_builder_serializes_reasoning_budget_and_skips_429() -> None:
    gemini_calls = 0
    nvidia_calls: list[dict[str, Any]] = []

    def mock(request: httpx.Request) -> httpx.Response:
        nonlocal gemini_calls
        if request.url.host == GEMINI_HOST:
            gemini_calls += 1
            return httpx.Response(
                429,
                json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "Simulated quota"}},
            )
        assert str(request.url) == NVIDIA_ENDPOINT
        assert request.method == "POST"
        body: dict[str, Any] = json.loads(request.content)
        nvidia_calls.append(body)
        assert body["model"] == LIGHTNING_MODEL
        assert body["reasoning_budget"] == 512
        assert body["max_tokens"] == 1024
        response_format = body.get("response_format")
        content = '{"status":"ok"}' if response_format else "READY"
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
            result = await _run_probes(
                api_key="test-api-key-never-used",
                http_client=client,
                modes=("json", "text"),
                reasoning_budget=512,
                quota_cooldown=60.0,
            )
        assert [mode for mode, _ in result] == ["json", "text"]
        assert gemini_calls == 1
        assert len(nvidia_calls) == 2
    finally:
        _CHAT_QUOTA_COOLDOWNS.pop(
            _chat_cooldown_key(
                api_key="SYNTHETIC_NEVER_SENT_TO_GOOGLE",
                model_name="gemini-3.8-flash",
            ),
            None,
        )


@pytest.mark.unit
@pytest.mark.asyncio
async def test_default_probe_preserves_no_nvidia_reasoning_budget() -> None:
    observed: list[dict[str, Any]] = []

    def mock(request: httpx.Request) -> httpx.Response:
        if request.url.host == GEMINI_HOST:
            return httpx.Response(429, json={"error": {"status": "RESOURCE_EXHAUSTED"}})
        observed.append(json.loads(request.content))
        return httpx.Response(
            200, json={"choices": [{"message": {"content": '{"status":"ok"}'}}]}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        result = await _run_probes(
            api_key="test-api-key-never-used", http_client=client, modes=("json",)
        )
    assert len(result) == 1
    assert len(observed) == 1
    assert observed[0]["max_tokens"] == 512
    assert "reasoning_budget" not in observed[0]
