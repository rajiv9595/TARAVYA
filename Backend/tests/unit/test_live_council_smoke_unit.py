"""Offline regression tests for the bounded full-Council live smoke runner.

Provider HTTP is mocked; these tests never use credentials or outbound network.
"""

from __future__ import annotations

import json
import logging
from dataclasses import replace
from typing import Any

import httpx
import pytest
from scripts.smoke_live_council import (
    MAX_NVIDIA_REQUESTS,
    ProbeCounts,
    StageTimings,
    _quality_gates,
    _run_council,
    _synthetic_fact_pack,
)
from scripts.smoke_live_provider_chain import (
    GEMINI_HOST,
    LIGHTNING_MODEL,
    NVIDIA_ENDPOINT,
    _branch_runtime_available,
)
from src.integrations.gemini_client import DeterministicStubLLMProvider
from src.integrations.openai_compat_client import ChainedLLMProvider


@pytest.mark.unit
@pytest.mark.asyncio
async def test_synthetic_full_council_uses_fallback_and_never_calls_database(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The real LangGraph executes; only model HTTP/RAG storage are mocked."""
    counts = ProbeCounts()
    stub = DeterministicStubLLMProvider()
    observed: list[tuple[str, str]] = []

    async def respond(request: httpx.Request) -> httpx.Response:
        if request.url.host == GEMINI_HOST:
            assert request.method == "POST"
            counts.gemini_429 += 1
            observed.append(("gemini", "quota"))
            return httpx.Response(
                429,
                json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "simulated"}},
            )

        assert request.method == "POST"
        assert str(request.url) == NVIDIA_ENDPOINT
        assert request.headers.get("authorization") == "Bearer nvapi-test-secret-value"
        body: dict[str, Any] = json.loads(request.content)
        assert body["model"] == LIGHTNING_MODEL
        assert body["stream"] is False
        messages = body["messages"]
        counts.nvidia_requests += 1

        if "response_format" in body:
            counts.nvidia_json += 1
            observed.append(("nvidia", "json"))
            value = await stub.generate_json(
                system_prompt=messages[0]["content"],
                user_prompt=messages[1]["content"],
            )
            content = json.dumps(value)
        else:
            counts.nvidia_text += 1
            observed.append(("nvidia", "text"))
            content = await stub.generate_text(
                system_prompt=messages[0]["content"],
                user_prompt=messages[1]["content"],
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": content}}]},
        )

    stages = StageTimings()
    council_logger = logging.getLogger("taravya.ai.council")
    previous_level = council_logger.level
    council_logger.addHandler(stages)
    council_logger.setLevel(logging.INFO)
    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            with caplog.at_level(logging.INFO):
                result = await _run_council(
                    api_key="nvapi-test-secret-value",
                    http_client=client,
                    counts=counts,
                )
    finally:
        council_logger.removeHandler(stages)
        council_logger.setLevel(previous_level)

    assert all(_quality_gates(result, counts).values())
    wrong_model = replace(
        result, consultation=replace(result.consultation, model_name="wrong-model")
    )
    assert _quality_gates(wrong_model, counts)["winning_model_lightning"] is False
    assert counts.nvidia_requests <= MAX_NVIDIA_REQUESTS
    assert counts.gemini_429 >= 3
    assert observed.count(("nvidia", "text")) >= 1
    assert "node_specialists_fanout" in stages.durations_ms
    assert "node_convergence_judge" in stages.durations_ms
    assert "node_symbolic_verifier" in stages.durations_ms
    assert "nvapi-test-secret-value" not in caplog.text
    assert "SYNTHETIC_NEVER_SENT_TO_GOOGLE" not in caplog.text


@pytest.mark.unit
def test_full_council_fixture_contains_no_personal_birth_details() -> None:
    fact_pack = _synthetic_fact_pack()
    assert fact_pack["engine_version"] == "synthetic-council-probe-v1"
    assert "birth_datetime" not in fact_pack
    assert "name" not in fact_pack


@pytest.mark.unit
@pytest.mark.asyncio
async def test_full_council_probe_refuses_stale_main_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _branch_runtime_available() is True
    monkeypatch.delattr(ChainedLLMProvider, "last_used_model")
    assert _branch_runtime_available() is False
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: pytest.fail("No HTTP expected"))
    ) as client:
        with pytest.raises(RuntimeError, match="LOCAL_BACKEND_OUTDATED"):
            await _run_council(
                api_key="synthetic-never-sent",
                http_client=client,
                counts=ProbeCounts(),
            )
