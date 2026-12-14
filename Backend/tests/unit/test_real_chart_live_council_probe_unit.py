"""Credit-free regressions for the optional computed-chart + live-LLM probe.

Real Swiss Ephemeris and real LangGraph/RRF run, but all HTTP uses MockTransport.
No NVIDIA credential, Gemini connection, database, customer profile or quota.
"""

from __future__ import annotations

import json
import logging
import sys
from typing import Any

import httpx
import pytest
from scripts.smoke_live_provider_chain import LIGHTNING_MODEL, NVIDIA_ENDPOINT
from scripts.smoke_real_chart_live_council import (
    MAX_NVIDIA_OUTPUT_TOKENS,
    MAX_NVIDIA_REQUESTS,
    REASONING_BUDGET,
    SYNTHETIC_SOURCE,
    _build_computed_pack,
    _fictional_birth_profile,
    _qa_rules,
    _quality_gates,
    _run_probe,
    main,
)
from src.integrations.gemini_client import DeterministicStubLLMProvider


@pytest.mark.unit
@pytest.mark.asyncio
async def test_real_computed_chart_and_nonempty_rag_reach_llm_and_verifier(
    caplog: pytest.LogCaptureFixture,
) -> None:
    stub = DeterministicStubLLMProvider()
    requests: list[dict[str, Any]] = []

    async def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == NVIDIA_ENDPOINT
        assert request.headers["authorization"] == "Bearer fictional-test-key"
        payload: dict[str, Any] = json.loads(request.content)
        requests.append(payload)
        assert payload["model"] == LIGHTNING_MODEL
        assert payload["reasoning_budget"] == REASONING_BUDGET
        assert 1 <= payload["max_tokens"] <= MAX_NVIDIA_OUTPUT_TOKENS
        assert payload["stream"] is False
        messages = payload["messages"]
        if "response_format" in payload:
            output = await stub.generate_json(
                system_prompt=messages[0]["content"],
                user_prompt=messages[1]["content"],
            )
            content = json.dumps(output)
        else:
            content = await stub.generate_text(
                system_prompt=messages[0]["content"],
                user_prompt=messages[1]["content"],
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": content, "role": "assistant"}}],
                "usage": {"prompt_tokens": 15, "completion_tokens": 20, "total_tokens": 35},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        with caplog.at_level(logging.INFO):
            result, counters = await _run_probe(api_key="fictional-test-key", nvidia_client=client)

    gates = _quality_gates(result, counters)
    assert all(gates.values()), gates
    assert counters.gemini_simulated_429 >= 1
    assert 1 <= len(requests) <= MAX_NVIDIA_REQUESTS
    assert counters.nvidia_requests == len(requests)
    assert counters.nvidia_json >= 2
    assert counters.nvidia_text >= 1
    assert result.before_direct_http == result.after_direct_http
    assert result.direct_fact.model_name == "deterministic-fact-pack"
    assert all(rule["source_book"] == SYNTHETIC_SOURCE for rule in result.consultation.cited_rules)
    assert "fictional-test-key" not in caplog.text
    assert "Fictional Chart For QA Only" not in caplog.text
    assert "ai_council_provider_usage" in caplog.text


@pytest.mark.unit
def test_qa_rule_provenance_explicit_and_status_approved() -> None:
    rules = _qa_rules()
    assert len(rules) == 3
    assert all(r.status == "approved" for r in rules)
    assert all(r.source_book == SYNTHETIC_SOURCE for r in rules)
    assert all(r.rule_code.startswith("QA_ONLY_") for r in rules)


@pytest.mark.unit
def test_no_live_calls_without_explicit_confirmation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "argv", ["smoke_real_chart_live_council"])
    monkeypatch.delenv("TARAVYA_FALLBACK_LLM_API_KEY", raising=False)
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2


@pytest.mark.unit
@pytest.mark.asyncio
async def test_two_wrong_moon_drafts_are_rejected_without_downgrading_verifier() -> None:
    """Real chart vs deliberately wrong two-stage LLM prose; fail closed."""
    pack = await _build_computed_pack(_fictional_birth_profile())
    actual = str(pack["parashari"]["moon_rashi"])
    incorrect = next(sign for sign in ("Aries", "Gemini") if sign != actual)
    stub = DeterministicStubLLMProvider()

    async def respond(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == NVIDIA_ENDPOINT
        body: dict[str, Any] = json.loads(request.content)
        messages = body["messages"]
        if "response_format" in body:
            result = await stub.generate_json(
                system_prompt=messages[0]["content"],
                user_prompt=messages[1]["content"],
            )
            content = json.dumps(result)
        else:
            content = (
                f"Your natal Moon sign is {incorrect}. "
                "In traditional Vedic interpretations, the Moon can be considered "
                "alongside career factors, but astrological predictions are not guaranteed. "
                "This sentence intentionally has the wrong computed sign."
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": content, "role": "assistant"}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        result, counts = await _run_probe(
            api_key="fake-offline-key", nvidia_client=client
        )
    assert counts.nvidia_text == 2  # The verifier requested exactly one revision.
    assert len(result.verifier_attempts) == 2
    assert all(
        any(code.startswith("MOON_SIGN_MISMATCH:") for code in attempt.violation_codes)
        for attempt in result.verifier_attempts
    )
    assert result.consultation.verification_report["passed"] is False
    assert result.consultation.response_text.startswith(
        "I could not reliably verify this interpretation"
    )
    assert _quality_gates(result, counts)["symbolic_verifier_passed"] is False
    # The factual direct-answer path still returns computed data without LLM.
    assert actual in result.direct_fact.response_text
