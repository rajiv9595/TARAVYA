"""Opt-in per-consultation LLM logical-call and requested-output guard.

The counters reserve budget *before* each logical model operation and remain
charged on failure. They do not claim to meter physical retry/failover requests
or provider-reported billable tokens. All limits are disabled unless explicitly
configured for a consultation. The guard is isolated to each conversation turn.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Literal

from src.core.exceptions import ExternalServiceError
from src.integrations.gemini_client import LLMProvider


@dataclass(slots=True)
class ConsultationLLMBudget:
    """Conservative per-turn capacity reserved across router and Council agents."""

    max_logical_calls: int | None = None
    max_requested_output_tokens: int | None = None
    logical_calls: int = 0
    requested_output_tokens: int = 0
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    async def reserve(self, *, max_output_tokens: int | None) -> None:
        """Reserve a model call atomically before any upstream request begins."""
        async with self._lock:
            if self.max_logical_calls is not None and self.logical_calls >= self.max_logical_calls:
                raise ExternalServiceError(
                    "This consultation reached its LLM request budget.",
                    code="CONSULTATION_LLM_CALL_BUDGET_EXCEEDED",
                    status_code=503,
                    is_transient=False,
                )
            if self.max_requested_output_tokens is not None:
                if max_output_tokens is None or max_output_tokens < 1:
                    raise ExternalServiceError(
                        "The consultation budget requires explicit model output limits.",
                        code="CONSULTATION_LLM_UNBOUNDED_OUTPUT",
                        status_code=503,
                        is_transient=False,
                    )
                if (
                    self.requested_output_tokens + max_output_tokens
                    > self.max_requested_output_tokens
                ):
                    raise ExternalServiceError(
                        "This consultation reached its requested output-token budget.",
                        code="CONSULTATION_LLM_TOKEN_BUDGET_EXCEEDED",
                        status_code=503,
                        is_transient=False,
                    )
            self.logical_calls += 1
            self.requested_output_tokens += max_output_tokens or 0


class BudgetedLLMProvider:
    """LLMProvider adapter sharing one budget across all Council stages."""

    def __init__(self, provider: LLMProvider, budget: ConsultationLLMBudget) -> None:
        self._provider = provider
        self._budget = budget

    @property
    def model_name(self) -> str:
        return self._provider.model_name

    @property
    def last_used_model(self) -> str | None:
        model = getattr(self._provider, "last_used_model", None)
        return model if isinstance(model, str) else None

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.15,
        max_output_tokens: int | None = None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None = None,
    ) -> dict[str, Any]:
        await self._budget.reserve(max_output_tokens=max_output_tokens)
        return await self._provider.generate_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            thinking_level=thinking_level,
        )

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
        await self._budget.reserve(max_output_tokens=max_output_tokens)
        return await self._provider.generate_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            thinking_level=thinking_level,
            min_output_chars=min_output_chars,
        )
