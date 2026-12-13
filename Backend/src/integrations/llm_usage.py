"""Request-scoped physical HTTP attempt accounting for Council model calls.

Records numeric *provider-reported* token metadata and physical HTTP attempts
(including errors and retries) without storing prompts, responses, credentials,
profiles, or users. ContextVars propagate the same budget to concurrent Council
subtasks. Limits are optional; they are not distributed project quota tracking
or a substitute for real billing/exported provider usage.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Literal

from src.core.exceptions import ExternalServiceError

ProviderName = Literal["gemini", "fallback"]

_ACTIVE_USAGE: ContextVar[ConsultationProviderUsage | None] = ContextVar(
    "taravya_consultation_llm_usage", default=None
)


def _token_count(raw: Any) -> int | None:
    # Avoid accepting bools, negatives, strings or implausible counts.
    if type(raw) is int and 0 <= raw <= 1_000_000_000:
        return raw
    return None


def _extract_reported_usage(provider: ProviderName, body: Any) -> tuple[int, int, int] | None:
    """Parse documented usage fields, never infer billable tokens from text size."""
    if not isinstance(body, dict):
        return None
    if provider == "gemini":
        meta = body.get("usageMetadata")
        if not isinstance(meta, dict):
            return None
        prompt = _token_count(meta.get("promptTokenCount"))
        candidate = _token_count(meta.get("candidatesTokenCount"))
        thoughts = _token_count(meta.get("thoughtsTokenCount")) or 0
        total = _token_count(meta.get("totalTokenCount"))
        if prompt is None and candidate is None and total is None:
            return None
        output = (candidate or 0) + thoughts
        if total is None:
            total = (prompt or 0) + output
        return prompt or 0, output, total
    usage = body.get("usage")
    if not isinstance(usage, dict):
        return None
    prompt = _token_count(usage.get("prompt_tokens"))
    completion = _token_count(usage.get("completion_tokens"))
    total = _token_count(usage.get("total_tokens"))
    if prompt is None and completion is None and total is None:
        return None
    if total is None:
        total = (prompt or 0) + (completion or 0)
    return prompt or 0, completion or 0, total


@dataclass(slots=True)
class ConsultationProviderUsage:
    """One consultation's conservative physical-request limit and counts."""

    max_physical_requests: int | None = None
    physical_requests: int = 0
    gemini_requests: int = 0
    fallback_requests: int = 0
    http_success: int = 0
    http_429: int = 0
    http_503: int = 0
    http_other_errors: int = 0
    timeouts: int = 0
    transport_errors: int = 0
    reported_usage_responses: int = 0
    unreported_usage_responses: int = 0
    reported_input_tokens: int = 0
    reported_output_tokens: int = 0
    reported_total_tokens: int = 0
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    async def before_request(self, provider: ProviderName) -> None:
        """Reserve before I/O, even if the subsequent transport fails."""
        async with self._lock:
            if (
                self.max_physical_requests is not None
                and self.physical_requests >= self.max_physical_requests
            ):
                raise ExternalServiceError(
                    "This consultation reached its physical LLM request budget.",
                    code="CONSULTATION_PHYSICAL_REQUEST_BUDGET_EXCEEDED",
                    status_code=503,
                    is_transient=False,
                )
            self.physical_requests += 1
            if provider == "gemini":
                self.gemini_requests += 1
            else:
                self.fallback_requests += 1

    async def after_response(self, provider: ProviderName, *, status: int, body: Any) -> None:
        async with self._lock:
            if 200 <= status < 400:
                self.http_success += 1
            elif status == 429:
                self.http_429 += 1
            elif status == 503:
                self.http_503 += 1
            else:
                self.http_other_errors += 1
            if not 200 <= status < 400:
                return
            tokens = _extract_reported_usage(provider, body)
            if tokens is None:
                self.unreported_usage_responses += 1
                return
            self.reported_usage_responses += 1
            self.reported_input_tokens += tokens[0]
            self.reported_output_tokens += tokens[1]
            self.reported_total_tokens += tokens[2]

    async def after_transport_failure(self, *, was_timeout: bool) -> None:
        async with self._lock:
            if was_timeout:
                self.timeouts += 1
            else:
                self.transport_errors += 1

    def safe_snapshot(self) -> dict[str, int]:
        """Safe numeric summary for metric logs; no model prompts or secrets."""
        return {
            "physical_requests": self.physical_requests,
            "gemini_requests": self.gemini_requests,
            "fallback_requests": self.fallback_requests,
            "http_success": self.http_success,
            "http_429": self.http_429,
            "http_503": self.http_503,
            "http_other_errors": self.http_other_errors,
            "timeouts": self.timeouts,
            "transport_errors": self.transport_errors,
            "reported_usage_responses": self.reported_usage_responses,
            "unreported_usage_responses": self.unreported_usage_responses,
            "reported_input_tokens": self.reported_input_tokens,
            "reported_output_tokens": self.reported_output_tokens,
            "reported_total_tokens": self.reported_total_tokens,
        }


@contextmanager
def bind_consultation_usage(usage: ConsultationProviderUsage) -> Iterator[None]:
    """Scope accounting to an entire turn, including parallel LangGraph tasks."""
    token = _ACTIVE_USAGE.set(usage)
    try:
        yield
    finally:
        _ACTIVE_USAGE.reset(token)


def active_consultation_usage() -> ConsultationProviderUsage | None:
    return _ACTIVE_USAGE.get()


async def record_http_attempt(provider: ProviderName) -> None:
    active = active_consultation_usage()
    if active is not None:
        await active.before_request(provider)


async def record_http_response(provider: ProviderName, *, status: int, body: Any) -> None:
    active = active_consultation_usage()
    if active is not None:
        await active.after_response(provider, status=status, body=body)


async def record_http_failure(*, was_timeout: bool) -> None:
    active = active_consultation_usage()
    if active is not None:
        await active.after_transport_failure(was_timeout=was_timeout)
