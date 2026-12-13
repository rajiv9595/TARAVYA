"""Offline tests for opt-in NVIDIA reasoning budget in the fallback adapter."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from pydantic import ValidationError
from scripts.smoke_live_provider_chain import _probe_settings
from src.core.config import Settings
from src.integrations.gemini_client import build_council_llm_provider
from src.integrations.openai_compat_client import ChainedLLMProvider, OpenAICompatibleLLMProvider


@pytest.mark.unit
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("model", "budget", "max_output_tokens", "expected"),
    [
        ("nvidia/nemotron-3.5-lightning-30b-a3b", 512, 2048, 512),
        ("nvidia/nemotron-3.5-lightning-30b-a3b", 512, 300, 299),
        ("nvidia/nemotron-3.5-lightning-30b-a3b", None, 2048, None),
        ("poolside/laguna-xs-2.1", 512, 2048, None),
    ],
)
async def test_reasoning_budget_only_on_opted_in_nvidia_lightning(
    model: str,
    budget: int | None,
    max_output_tokens: int,
    expected: int | None,
) -> None:
    observed: list[dict[str, Any]] = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "integrate.api.nvidia.com"
        assert request.headers["authorization"] == "Bearer test-nvidia-key"
        observed.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"status":"ok"}'}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        provider = OpenAICompatibleLLMProvider(
            base_url="https://integrate.api.nvidia.com/v1",
            api_key="test-nvidia-key",
            models=[model],
            reasoning_budget_tokens=budget,
            http_client=client,
        )
        result = await provider.generate_json(
            system_prompt="Return JSON only.",
            user_prompt='{"status":"ok"}',
            max_output_tokens=max_output_tokens,
        )

    assert result == {"status": "ok"}
    assert len(observed) == 1
    assert observed[0]["max_tokens"] == max_output_tokens
    if expected is None:
        assert "reasoning_budget" not in observed[0]
    else:
        assert observed[0]["reasoning_budget"] == expected


@pytest.mark.unit
@pytest.mark.asyncio
async def test_reasoning_budget_not_sent_to_unrelated_openai_compatible_endpoint() -> None:
    observed: list[dict[str, Any]] = []

    def respond(request: httpx.Request) -> httpx.Response:
        observed.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "READY"}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        provider = OpenAICompatibleLLMProvider(
            base_url="https://example.com/v1",
            api_key="example-test",
            models=["nvidia/nemotron-3.5-lightning-30b-a3b"],
            reasoning_budget_tokens=512,
            http_client=client,
        )
        assert (
            await provider.generate_text(
                system_prompt="Test", user_prompt="READY", max_output_tokens=1024
            )
            == "READY"
        )
    assert len(observed) == 1
    assert "reasoning_budget" not in observed[0]


@pytest.mark.unit
def test_reasoning_budget_is_opt_in_and_builder_wires_config() -> None:
    settings = _probe_settings("test-nvidia-key")
    assert settings.fallback_llm_reasoning_budget_tokens is None

    configured = settings.model_copy(update={"fallback_llm_reasoning_budget_tokens": 512})
    provider = build_council_llm_provider(configured)
    assert isinstance(provider, ChainedLLMProvider)
    fallback = dict(provider.providers)["fallback"]
    assert isinstance(fallback, OpenAICompatibleLLMProvider)
    assert fallback._reasoning_budget_tokens == 512


@pytest.mark.unit
def test_reasoning_budget_settings_bounds_are_validated() -> None:
    for bad in (-1, 4097):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, fallback_llm_reasoning_budget_tokens=bad)
