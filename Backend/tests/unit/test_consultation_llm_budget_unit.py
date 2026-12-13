"""Offline safety tests for per-consultation logical-call/token reservations."""

from __future__ import annotations

import asyncio
from typing import Any, Literal

import pytest
from pydantic import ValidationError
from src.ai_council.budget import BudgetedLLMProvider, ConsultationLLMBudget
from src.core.config import Settings
from src.core.exceptions import ExternalServiceError


class _FakeLLMProvider:
    model_name = "mock-model"

    def __init__(self) -> None:
        self.calls = 0

    @property
    def last_used_model(self) -> str:
        return self.model_name

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.15,
        max_output_tokens: int | None = None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None = None,
    ) -> dict[str, Any]:
        self.calls += 1
        return {"ok": True}

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.25,
        max_output_tokens: int | None = None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None = None,
        min_output_chars: int | None = None,
    ) -> str:
        self.calls += 1
        return "ok"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_router_and_council_share_per_turn_call_cap() -> None:
    budget = ConsultationLLMBudget(max_logical_calls=2)
    fake = _FakeLLMProvider()
    router = BudgetedLLMProvider(fake, budget)
    council = BudgetedLLMProvider(fake, budget)
    assert await router.generate_json(system_prompt="route", user_prompt="q") == {"ok": True}
    assert await council.generate_text(system_prompt="judge", user_prompt="q") == "ok"
    with pytest.raises(ExternalServiceError) as exc:
        await council.generate_json(system_prompt="specialist", user_prompt="q")
    assert exc.value.code == "CONSULTATION_LLM_CALL_BUDGET_EXCEEDED"
    assert fake.calls == 2
    assert budget.logical_calls == 2
    assert council.last_used_model == "mock-model"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_output_token_reservation_is_conservative() -> None:
    budget = ConsultationLLMBudget(max_requested_output_tokens=4096)
    fake = _FakeLLMProvider()
    provider = BudgetedLLMProvider(fake, budget)
    assert await provider.generate_json(
        system_prompt="a", user_prompt="a", max_output_tokens=2048
    ) == {"ok": True}
    assert (
        await provider.generate_text(system_prompt="b", user_prompt="b", max_output_tokens=2048)
        == "ok"
    )
    with pytest.raises(ExternalServiceError) as exc:
        await provider.generate_json(system_prompt="c", user_prompt="c", max_output_tokens=1)
    assert exc.value.code == "CONSULTATION_LLM_TOKEN_BUDGET_EXCEEDED"
    assert budget.requested_output_tokens == 4096
    assert fake.calls == 2


@pytest.mark.unit
@pytest.mark.asyncio
async def test_token_budget_rejects_unspecified_output_limit() -> None:
    fake = _FakeLLMProvider()
    provider = BudgetedLLMProvider(fake, ConsultationLLMBudget(max_requested_output_tokens=4096))
    with pytest.raises(ExternalServiceError) as exc:
        await provider.generate_text(system_prompt="a", user_prompt="a")
    assert exc.value.code == "CONSULTATION_LLM_UNBOUNDED_OUTPUT"
    assert fake.calls == 0


@pytest.mark.unit
@pytest.mark.asyncio
async def test_parallel_specialists_cannot_exceed_call_budget() -> None:
    fake = _FakeLLMProvider()
    budget = ConsultationLLMBudget(max_logical_calls=3)
    provider = BudgetedLLMProvider(fake, budget)
    results = await asyncio.gather(
        *(
            provider.generate_json(system_prompt="specialist", user_prompt=str(i))
            for i in range(10)
        ),
        return_exceptions=True,
    )
    assert sum(isinstance(item, dict) for item in results) == 3
    assert (
        sum(
            isinstance(item, ExternalServiceError)
            and item.code == "CONSULTATION_LLM_CALL_BUDGET_EXCEEDED"
            for item in results
        )
        == 7
    )
    assert fake.calls == 3


@pytest.mark.unit
def test_consultation_budget_config_ranges() -> None:
    for setting in (
        {"llm_consultation_max_logical_calls": 0},
        {"llm_consultation_max_logical_calls": 65},
        {"llm_consultation_max_requested_output_tokens": 100},
        {"llm_consultation_max_requested_output_tokens": 262145},
    ):
        with pytest.raises(ValidationError) as exc:
            Settings.model_validate(setting)
        assert any(error["loc"] and error["loc"][0] in setting for error in exc.value.errors())
