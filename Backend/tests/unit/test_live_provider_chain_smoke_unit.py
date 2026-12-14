"""Offline regression tests for the live-chain smoke runner.

Never makes network calls: both providers use httpx.MockTransport.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx
import pytest
from scripts.smoke_live_provider_chain import (
    GEMINI_HOST,
    LIGHTNING_MODEL,
    NVIDIA_ENDPOINT,
    _branch_runtime_available,
    _run_probes,
)
from src.integrations.openai_compat_client import ChainedLLMProvider


@pytest.mark.unit
@pytest.mark.asyncio
async def test_live_probe_script_runs_both_modes_via_real_provider_builder(
    caplog: pytest.LogCaptureFixture,
) -> None:
    observed: list[tuple[str, str]] = []

    async def mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == GEMINI_HOST:
            observed.append(("gemini", "quota"))
            return httpx.Response(
                429,
                json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "simulated"}},
            )
        assert str(request.url) == NVIDIA_ENDPOINT
        payload: dict[str, Any] = json.loads(request.content)
        assert payload["model"] == LIGHTNING_MODEL
        assert payload["stream"] is False
        assert request.headers.get("authorization") == "Bearer nvapi-test-secret-value"
        assert all(message["role"] in {"system", "user"} for message in payload["messages"])

        mode = "json" if "response_format" in payload else "text"
        observed.append(("lightning", mode))
        value = '{"status":"ok"}' if mode == "json" else "READY"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": value}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock_handler)) as client:
        with caplog.at_level(logging.INFO):
            results = await _run_probes(
                api_key="nvapi-test-secret-value",
                http_client=client,
            )

    assert [mode for mode, _ in results] == ["json", "text"]
    assert observed == [
        ("gemini", "quota"),
        ("lightning", "json"),
        ("gemini", "quota"),
        ("lightning", "text"),
    ]
    assert "nvapi-test-secret-value" not in caplog.text
    assert "SYNTHETIC_NEVER_SENT_TO_GOOGLE" not in caplog.text
    assert caplog.text.count("provider=fallback") >= 2


@pytest.mark.unit
@pytest.mark.asyncio
async def test_live_probe_refuses_piped_script_with_stale_backend(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Never send real NVIDIA calls when Python imported older main-branch code."""
    assert _branch_runtime_available() is True
    monkeypatch.delattr(ChainedLLMProvider, "last_used_model")
    assert _branch_runtime_available() is False
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: pytest.fail("No network expected"))
    ) as client:
        with pytest.raises(RuntimeError, match="LOCAL_BACKEND_OUTDATED"):
            await _run_probes(
                api_key="synthetic-do-not-send",
                http_client=client,
                modes=("json",),
            )
