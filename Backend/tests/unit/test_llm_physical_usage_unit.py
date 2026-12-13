"""Offline tests of physical LLM HTTP attempts, recovery and safe usage totals.

All endpoints use httpx.MockTransport: no network, keys, database, or credits.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest
from scripts.smoke_live_provider_chain import (
    GEMINI_HOST,
    LIGHTNING_MODEL,
    NVIDIA_ENDPOINT,
    _probe_settings,
)
from src.core.config import Settings
from src.core.exceptions import ExternalServiceError
from src.integrations.gemini_client import GeminiLLMProvider, build_council_llm_provider
from src.integrations.llm_usage import (
    ConsultationProviderUsage,
    active_consultation_usage,
    bind_consultation_usage,
    record_http_attempt,
)
from src.integrations.openai_compat_client import OpenAICompatibleLLMProvider


def _nvidia_json(*, usage: bool = True) -> httpx.Response:
    payload: dict[str, Any] = {
        "choices": [{"message": {"content": '{"status":"ok"}'}}]
    }
    if usage:
        payload["usage"] = {
            "prompt_tokens": 17,
            "completion_tokens": 23,
            "total_tokens": 40,
        }
    return httpx.Response(200, json=payload)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_real_chain_503_falls_back_with_physical_attempts_and_usage() -> None:
    requests: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        if request.url.host == GEMINI_HOST:
            return httpx.Response(
                503, json={"error": {"status": "UNAVAILABLE", "message": "mock outage"}}
            )
        assert str(request.url) == NVIDIA_ENDPOINT
        return _nvidia_json()

    usage = ConsultationProviderUsage(max_physical_requests=3)
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        chain = build_council_llm_provider(
            _probe_settings("test-local-key"), http_client=client
        )
        with bind_consultation_usage(usage):
            result = await chain.generate_json(
                system_prompt="test", user_prompt="test", max_output_tokens=1024
            )
    assert result == {"status": "ok"}
    assert len(requests) == 2
    assert usage.safe_snapshot() == {
        "physical_requests": 2,
        "gemini_requests": 1,
        "fallback_requests": 1,
        "http_success": 1,
        "http_429": 0,
        "http_503": 1,
        "http_other_errors": 0,
        "timeouts": 0,
        "transport_errors": 0,
        "reported_usage_responses": 1,
        "unreported_usage_responses": 0,
        "reported_input_tokens": 17,
        "reported_output_tokens": 23,
        "reported_total_tokens": 40,
    }
    assert active_consultation_usage() is None


@pytest.mark.unit
@pytest.mark.asyncio
async def test_gemini_timeout_recovers_to_nvidia_without_retry_flood() -> None:
    requests: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        if request.url.host == GEMINI_HOST:
            raise httpx.ReadTimeout("mock timeout", request=request)
        return _nvidia_json(usage=False)

    usage = ConsultationProviderUsage(max_physical_requests=2)
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        chain = build_council_llm_provider(
            _probe_settings("test-local-key"), http_client=client
        )
        with bind_consultation_usage(usage):
            assert await chain.generate_json(
                system_prompt="test", user_prompt="test", max_output_tokens=1024
            ) == {"status": "ok"}
    snapshot = usage.safe_snapshot()
    assert len(requests) == 2
    assert snapshot["physical_requests"] == 2
    assert snapshot["timeouts"] == 1
    assert snapshot["http_success"] == 1
    assert snapshot["unreported_usage_responses"] == 1
    assert snapshot["reported_total_tokens"] == 0


@pytest.mark.unit
@pytest.mark.asyncio
async def test_exhausted_chain_reports_quota_and_outage_without_extra_requests() -> None:
    requests: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        if request.url.host == GEMINI_HOST:
            return httpx.Response(
                429, json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "mock"}}
            )
        return httpx.Response(503, json={"error": {"message": "unavailable"}})

    usage = ConsultationProviderUsage(max_physical_requests=2)
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        chain = build_council_llm_provider(
            _probe_settings("test-local-key"), http_client=client
        )
        with bind_consultation_usage(usage):
            with pytest.raises(ExternalServiceError):
                await chain.generate_json(
                    system_prompt="test", user_prompt="test", max_output_tokens=1024
                )
    assert len(requests) == 2
    assert usage.physical_requests == 2
    assert usage.http_429 == 1
    assert usage.http_503 == 1


@pytest.mark.unit
@pytest.mark.asyncio
async def test_physical_cap_blocks_fallback_before_network() -> None:
    requests: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        return httpx.Response(
            503, json={"error": {"status": "UNAVAILABLE", "message": "mock"}}
        )

    usage = ConsultationProviderUsage(max_physical_requests=1)
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        chain = build_council_llm_provider(
            _probe_settings("test-local-key"), http_client=client
        )
        with bind_consultation_usage(usage):
            with pytest.raises(ExternalServiceError) as exc:
                await chain.generate_json(
                    system_prompt="test", user_prompt="test", max_output_tokens=1024
                )
    assert exc.value.code == "CONSULTATION_PHYSICAL_REQUEST_BUDGET_EXCEEDED"
    assert len(requests) == 1
    assert usage.physical_requests == 1
    assert usage.fallback_requests == 0


@pytest.mark.unit
@pytest.mark.asyncio
async def test_fallback_format_retry_counts_two_physical_attempts() -> None:
    observed: list[dict[str, Any]] = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "integrate.api.nvidia.com"
        body: dict[str, Any] = json.loads(request.content)
        observed.append(body)
        if len(observed) == 1:
            return httpx.Response(
                400, json={"error": {"message": "response_format json_object unsupported"}}
            )
        return _nvidia_json()

    usage = ConsultationProviderUsage(max_physical_requests=2)
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        provider = OpenAICompatibleLLMProvider(
            base_url="https://integrate.api.nvidia.com/v1",
            api_key="test-local-key",
            models=[LIGHTNING_MODEL],
            http_client=client,
        )
        with bind_consultation_usage(usage):
            result = await provider.generate_json(
                system_prompt="test", user_prompt="test", max_output_tokens=512
            )
    assert result == {"status": "ok"}
    assert len(observed) == 2
    assert "response_format" in observed[0]
    assert "response_format" not in observed[1]
    assert usage.physical_requests == 2
    assert usage.http_other_errors == 1
    assert usage.reported_total_tokens == 40


@pytest.mark.unit
@pytest.mark.asyncio
async def test_gemini_usage_includes_reported_thinking_tokens() -> None:
    def respond(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": '{"status":"ok"}'}]},
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 12,
                    "candidatesTokenCount": 16,
                    "thoughtsTokenCount": 3,
                    "totalTokenCount": 31,
                },
            },
        )

    usage = ConsultationProviderUsage(max_physical_requests=1)
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        gemini = GeminiLLMProvider(
            api_key="fake-test-key", model_name="gemini-test", http_client=client
        )
        with bind_consultation_usage(usage):
            result = await gemini.generate_json(system_prompt="test", user_prompt="test")
    assert result == {"status": "ok"}
    assert usage.physical_requests == 1
    assert usage.reported_input_tokens == 12
    assert usage.reported_output_tokens == 19
    assert usage.reported_total_tokens == 31


@pytest.mark.unit
@pytest.mark.asyncio
async def test_parallel_tasks_share_cap_and_context_resets() -> None:
    usage = ConsultationProviderUsage(max_physical_requests=3)
    with bind_consultation_usage(usage):
        results = await asyncio.gather(
            *(record_http_attempt("fallback") for _ in range(10)),
            return_exceptions=True,
        )
        assert active_consultation_usage() is usage
    assert sum(result is None for result in results) == 3
    assert sum(
        isinstance(result, ExternalServiceError)
        and result.code == "CONSULTATION_PHYSICAL_REQUEST_BUDGET_EXCEEDED"
        for result in results
    ) == 7
    assert usage.physical_requests == 3
    assert active_consultation_usage() is None


@pytest.mark.unit
def test_config_physical_limit_bounds() -> None:
    for value in (0, 129):
        with pytest.raises(Exception) as exc:
            Settings.model_validate({"llm_consultation_max_physical_requests": value})
        assert "llm_consultation_max_physical_requests" in str(exc.value)
