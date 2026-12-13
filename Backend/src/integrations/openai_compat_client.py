"""OpenAI-compatible fallback LLM client and multi-provider failover chain.

Supports zero-lock-in OpenAI-compatible ``/chat/completions`` endpoints such as
NVIDIA NIM, Groq, and OpenRouter, plus an ordered ``ChainedLLMProvider`` that
fails over across heterogeneous LLM backends while leaving embeddings untouched.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable, Sequence
from typing import TYPE_CHECKING, Any, Literal, TypeVar
from urllib.parse import urlparse

import httpx

from src.core.exceptions import ExternalServiceError, ValidationDomainError
from src.integrations.llm_usage import (
    record_http_attempt,
    record_http_failure,
    record_http_response,
)

if TYPE_CHECKING:
    from src.integrations.gemini_client import LLMProvider

logger = logging.getLogger("taravya.integrations.openai_compat")

_T = TypeVar("_T")

_CLOSED_THINK_RE = re.compile(r"<think\b[^>]*>[\s\S]*?</think>", re.IGNORECASE)
_ORPHAN_CLOSE_THINK_RE = re.compile(r"^[\s\S]*</think>", re.IGNORECASE)
_UNCLOSED_THINK_RE = re.compile(r"<think\b[^>]*>[\s\S]*$", re.IGNORECASE)
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*\n?([\s\S]*?)```", re.IGNORECASE)
_BEARER_TOKEN_RE = re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/=]+", re.IGNORECASE)
_KEY_PARAM_RE = re.compile(
    r"(?:api[_-]?key|token|secret)\s*[=:]\s*['\"]?[A-Za-z0-9\-._~+/=]+['\"]?",
    re.IGNORECASE,
)

_RESPONSE_FORMAT_HINTS = (
    "response_format",
    "json_object",
    "structured",
    "unsupported",
    "not supported",
)
_TRANSIENT_HTTP_STATUSES = frozenset({429, 500, 502, 503, 504})
_AUTH_HTTP_STATUSES = frozenset({401, 403})


def sanitize_error_text(raw: str, *, api_key: str, max_len: int = 300) -> str:
    """Strip credentials and collapse whitespace before surfacing upstream errors."""
    cleaned = raw or ""
    if api_key:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    cleaned = _BEARER_TOKEN_RE.sub("Bearer [REDACTED]", cleaned)
    cleaned = _KEY_PARAM_RE.sub("[REDACTED]", cleaned)
    cleaned = " ".join(cleaned.split())
    if len(cleaned) > max_len:
        return f"{cleaned[: max_len - 3]}..."
    return cleaned


def strip_reasoning_tags(text: str) -> str:
    """Remove model reasoning `<think>...</think>` blocks and trim whitespace."""
    if not text:
        return ""
    cleaned = _CLOSED_THINK_RE.sub("", text)
    if re.search(r"</think>", cleaned, re.IGNORECASE):
        cleaned = _ORPHAN_CLOSE_THINK_RE.sub("", cleaned)
    cleaned = _UNCLOSED_THINK_RE.sub("", cleaned)
    return cleaned.strip()


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Extract a JSON object from raw, reasoning-tagged, or Markdown-fenced output."""
    cleaned = strip_reasoning_tags(raw_text)
    if not cleaned:
        raise ValueError("LLM response was empty after stripping reasoning tags.")

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, dict):
        return parsed

    for match in _JSON_FENCE_RE.finditer(cleaned):
        candidate = match.group(1).strip()
        if not candidate:
            continue
        try:
            fenced_obj = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(fenced_obj, dict):
            return fenced_obj

    decoder = json.JSONDecoder()
    for index, char in enumerate(cleaned):
        if char != "{":
            continue
        try:
            candidate_obj, _ = decoder.raw_decode(cleaned, index)
        except json.JSONDecodeError:
            continue
        if isinstance(candidate_obj, dict):
            return candidate_obj

    raise ValueError("No valid JSON object found in LLM response.")


def _extract_message_content(payload: Any) -> str:
    """Pull text content from an OpenAI-compatible chat completion response body."""
    if not isinstance(payload, dict):
        raise ValueError("Response payload was not a JSON object.")
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("Response payload contained no choices.")
    first = choices[0]
    if not isinstance(first, dict):
        raise ValueError("First choice entry was not an object.")
    message = first.get("message")
    if not isinstance(message, dict):
        raise ValueError("First choice contained no message object.")
    content = message.get("content")
    reasoning_only = bool(message.get("reasoning_content"))
    if isinstance(content, str):
        if not content.strip() and reasoning_only:
            raise ValueError("Message content was empty (reasoning-only output).")
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
            elif isinstance(item, str):
                parts.append(item)
        joined = "\n".join(parts)
        if not joined.strip() and reasoning_only:
            raise ValueError("Message content parts were empty (reasoning-only output).")
        return joined
    if content is None:
        if reasoning_only:
            raise ValueError("Message content was null (reasoning-only output).")
        raise ValueError("Message content was null.")
    raise ValueError("Message content was neither text nor content parts.")


def _is_response_format_rejection(sanitized_body: str) -> bool:
    lowered = sanitized_body.lower()
    return any(hint in lowered for hint in _RESPONSE_FORMAT_HINTS)


def _normalize_models(models: Sequence[str]) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for raw_model in models:
        candidate = raw_model.strip()
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        normalized.append(candidate)
    if not normalized:
        raise ValidationDomainError(
            "OpenAICompatibleLLMProvider requires at least one non-empty model.",
            code="FALLBACK_LLM_MODELS_EMPTY",
        )
    return normalized


class OpenAICompatibleLLMProvider:
    """Async OpenAI-compatible `/chat/completions` client with model failover."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        models: Sequence[str],
        timeout_seconds: float = 45.0,
        reasoning_budget_tokens: int | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        cleaned_url = base_url.strip().rstrip("/")
        parsed = urlparse(cleaned_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValidationDomainError(
                "fallback_llm_base_url must be a valid http(s) URL.",
                code="FALLBACK_LLM_BASE_URL_INVALID",
            )
        cleaned_key = api_key.strip()
        if not cleaned_key:
            raise ExternalServiceError(
                "TARAVYA_FALLBACK_LLM_API_KEY is required when fallback LLM is configured.",
                code="FALLBACK_LLM_API_KEY_MISSING",
                status_code=503,
                is_transient=False,
            )

        self._base_url = cleaned_url
        self._api_key = cleaned_key
        self._models = _normalize_models(models)
        self._timeout_seconds = max(1.0, float(timeout_seconds))
        if reasoning_budget_tokens is not None and not 0 <= reasoning_budget_tokens <= 4096:
            raise ValidationDomainError(
                "NVIDIA reasoning budget must be between 0 and 4096.",
                code="FALLBACK_LLM_REASONING_BUDGET_INVALID",
            )
        self._reasoning_budget_tokens = reasoning_budget_tokens
        self._http_client = http_client
        self._last_used_model: str | None = None

    @property
    def model_name(self) -> str:
        """Primary model slug configured for this provider."""
        return self._models[0]

    @property
    def last_used_model(self) -> str | None:
        """Most recent model slug that completed a request successfully."""
        return self._last_used_model

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.15,
        max_output_tokens: int | None = None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None = None,
    ) -> dict[str, Any]:
        """Generate structured JSON, retrying without ``response_format`` if rejected."""
        del thinking_level  # Gemini-specific parameter; not sent to OpenAI-compat APIs.
        return await self._execute_across_models(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            use_json_response_format=True,
            parser=extract_json_object,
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
        """Generate natural-language prose with reasoning `<think>` stripped & short-output retry."""
        del thinking_level

        def _parse_text(raw: str) -> str:
            cleaned = strip_reasoning_tags(raw)
            if not cleaned:
                raise ValueError("LLM prose response was empty after stripping reasoning tags.")
            return cleaned

        return await self._execute_across_models(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            use_json_response_format=False,
            parser=_parse_text,
            min_output_chars=min_output_chars,
        )

    async def _execute_across_models(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_output_tokens: int | None,
        use_json_response_format: bool,
        parser: Callable[[str], _T],
        min_output_chars: int | None = None,
    ) -> _T:
        if self._http_client is not None:
            return await self._run_model_loop(
                client=self._http_client,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                use_json_response_format=use_json_response_format,
                parser=parser,
                min_output_chars=min_output_chars,
            )

        async with httpx.AsyncClient(
            timeout=httpx.Timeout(self._timeout_seconds),
            follow_redirects=False,
        ) as owned_client:
            return await self._run_model_loop(
                client=owned_client,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                use_json_response_format=use_json_response_format,
                parser=parser,
                min_output_chars=min_output_chars,
            )

    async def _run_model_loop(
        self,
        *,
        client: httpx.AsyncClient,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_output_tokens: int | None,
        use_json_response_format: bool,
        parser: Callable[[str], _T],
        min_output_chars: int | None = None,
    ) -> _T:
        last_error: ExternalServiceError | None = None
        for model_index, model in enumerate(self._models):
            try:
                raw_text = await self._request_completion_text(
                    client=client,
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                    use_json_response_format=use_json_response_format,
                )
                result = parser(raw_text)
                if (
                    min_output_chars is not None
                    and isinstance(result, str)
                    and len(result) < min_output_chars
                ):
                    logger.warning(
                        "fallback_llm_short_output_retry model=%s output_chars=%d min_output_chars=%d",
                        model,
                        len(result),
                        min_output_chars,
                    )
                    retry_raw = await self._request_completion_text(
                        client=client,
                        model=model,
                        system_prompt=system_prompt,
                        user_prompt=(
                            f"{user_prompt}\nProvide a complete, well-developed response."
                        ),
                        temperature=temperature,
                        max_output_tokens=max(max_output_tokens or 0, 8192),
                        use_json_response_format=use_json_response_format,
                    )
                    retry_parsed = parser(retry_raw)
                    if isinstance(retry_parsed, str) and len(retry_parsed) > len(result):
                        result = retry_parsed
                self._last_used_model = model
                if model_index > 0:
                    logger.info(
                        "fallback_llm_model_recovered model=%s primary_model=%s",
                        model,
                        self._models[0],
                    )
                return result
            except ExternalServiceError as exc:
                last_error = exc
                if exc.code == "FALLBACK_LLM_AUTH_ERROR":
                    raise
                logger.warning(
                    "fallback_llm_model_failed model=%s code=%s",
                    model,
                    exc.code,
                )
            except (ValueError, KeyError, TypeError) as exc:
                last_error = ExternalServiceError(
                    f"Fallback LLM model '{model}' returned unusable output.",
                    code="FALLBACK_LLM_INVALID_OUTPUT",
                    status_code=502,
                    is_transient=True,
                    details={"model": model, "reason": type(exc).__name__},
                )
                logger.warning(
                    "fallback_llm_output_parse_failed model=%s reason=%s",
                    model,
                    type(exc).__name__,
                )

        if last_error is not None:
            raise last_error
        raise ExternalServiceError(
            "Fallback LLM failed across all configured models.",
            code="FALLBACK_LLM_EXHAUSTED",
            status_code=503,
            is_transient=True,
        )

    async def _request_completion_text(
        self,
        *,
        client: httpx.AsyncClient,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_output_tokens: int | None,
        use_json_response_format: bool,
    ) -> str:
        endpoint = f"{self._base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        allow_json_format = use_json_response_format
        for attempt in range(2):
            payload: dict[str, Any] = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": temperature,
                "stream": False,
            }
            if max_output_tokens is not None and max_output_tokens > 0:
                payload["max_tokens"] = max_output_tokens
            # NVIDIA Nemotron Lightning supports reasoning_budget. Never send it
            # to unrelated OpenAI-compatible providers or NVIDIA models, where
            # the option may be unsupported. This is opt-in and off by default.
            if (
                self._reasoning_budget_tokens is not None
                and urlparse(self._base_url).hostname == "integrate.api.nvidia.com"
                and model == "nvidia/nemotron-3.5-lightning-30b-a3b"
                and (max_output_tokens is None or max_output_tokens > 1)
            ):
                payload["reasoning_budget"] = (
                    min(self._reasoning_budget_tokens, max_output_tokens - 1)
                    if max_output_tokens is not None
                    else self._reasoning_budget_tokens
                )
            if allow_json_format:
                payload["response_format"] = {"type": "json_object"}

            await record_http_attempt("fallback")
            try:
                response = await client.post(
                    endpoint,
                    json=payload,
                    headers=headers,
                    timeout=httpx.Timeout(self._timeout_seconds),
                )
            except httpx.TimeoutException as exc:
                await record_http_failure(was_timeout=True)
                raise ExternalServiceError(
                    f"Fallback LLM request timed out for model '{model}'.",
                    code="FALLBACK_LLM_TIMEOUT",
                    status_code=504,
                    is_transient=True,
                    details={"model": model},
                ) from exc
            except httpx.HTTPError as exc:
                await record_http_failure(was_timeout=False)
                raise ExternalServiceError(
                    f"Fallback LLM transport failure for model '{model}'.",
                    code="FALLBACK_LLM_TRANSPORT_ERROR",
                    status_code=503,
                    is_transient=True,
                    details={"model": model, "reason": type(exc).__name__},
                ) from exc

            # Do not log or persist provider responses. Only aggregate numeric
            # usage metadata and HTTP status within the current consultation.
            try:
                usage_body = response.json()
            except (ValueError, UnicodeDecodeError):
                usage_body = None
            await record_http_response(
                "fallback", status=response.status_code, body=usage_body
            )

            if response.status_code < 400:
                try:
                    body = response.json()
                    return _extract_message_content(body)
                except ValueError as exc:
                    raise ExternalServiceError(
                        f"Fallback LLM returned malformed completion payload for '{model}'.",
                        code="FALLBACK_LLM_INVALID_PAYLOAD",
                        status_code=502,
                        is_transient=True,
                        details={"model": model},
                    ) from exc

            sanitized = sanitize_error_text(response.text, api_key=self._api_key)
            if (
                response.status_code == 400
                and "degraded function cannot be invoked" in sanitized.lower()
            ):
                # NVIDIA Cloud Functions can return HTTP 400 when its hosted
                # model deployment is DEGRADED. This is a provider outage,
                # not an invalid user prompt: try the next configured model.
                raise ExternalServiceError(
                    f"Fallback LLM hosted model is degraded ('{model}').",
                    code="FALLBACK_LLM_MODEL_DEGRADED",
                    status_code=503,
                    is_transient=True,
                    details={"model": model, "upstream_status": 400},
                )
            if (
                attempt == 0
                and allow_json_format
                and response.status_code in (400, 422)
                and _is_response_format_rejection(sanitized)
            ):
                logger.info(
                    "fallback_llm_retrying_without_response_format model=%s",
                    model,
                )
                allow_json_format = False
                continue

            if response.status_code in _AUTH_HTTP_STATUSES:
                raise ExternalServiceError(
                    f"Fallback LLM authentication failed ({response.status_code}).",
                    code="FALLBACK_LLM_AUTH_ERROR",
                    status_code=502,
                    is_transient=False,
                    details={"model": model, "upstream_status": response.status_code},
                )

            raise ExternalServiceError(
                f"Fallback LLM upstream HTTP {response.status_code} for '{model}': {sanitized}",
                code="FALLBACK_LLM_UPSTREAM_ERROR",
                status_code=503 if response.status_code in _TRANSIENT_HTTP_STATUSES else 502,
                is_transient=response.status_code in _TRANSIENT_HTTP_STATUSES,
                details={"model": model, "upstream_status": response.status_code},
            )

        raise ExternalServiceError(
            f"Fallback LLM exhausted request retries for '{model}'.",
            code="FALLBACK_LLM_UPSTREAM_ERROR",
            status_code=502,
            is_transient=True,
            details={"model": model},
        )


class ChainedLLMProvider:
    """Ordered failover wrapper across heterogeneous ``LLMProvider`` backends."""

    def __init__(
        self,
        providers: Sequence[tuple[str, LLMProvider]],
        *,
        primary_attempt_timeout_seconds: float | None = None,
        total_timeout_seconds: float | None = None,
    ) -> None:
        cleaned = [(name.strip() or "provider", prov) for name, prov in providers]
        if not cleaned:
            raise ValidationDomainError(
                "ChainedLLMProvider requires at least one LLMProvider.",
                code="LLM_CHAIN_EMPTY",
            )
        if primary_attempt_timeout_seconds is not None and primary_attempt_timeout_seconds <= 0:
            raise ValidationDomainError(
                "LLM primary attempt timeout must be positive.",
                code="LLM_CHAIN_TIMEOUT_INVALID",
            )
        if total_timeout_seconds is not None and total_timeout_seconds <= 0:
            raise ValidationDomainError(
                "LLM total chain timeout must be positive.",
                code="LLM_CHAIN_TIMEOUT_INVALID",
            )
        self._providers: list[tuple[str, LLMProvider]] = cleaned
        self._primary_attempt_timeout_seconds = primary_attempt_timeout_seconds
        self._total_timeout_seconds = total_timeout_seconds
        self._last_used_model: str | None = None

    @property
    def providers(self) -> tuple[tuple[str, LLMProvider], ...]:
        """Ordered ``(provider_label, provider)`` entries tried during execution."""
        return tuple(self._providers)

    @property
    def model_name(self) -> str:
        """Primary provider's configured model (stable provider identity)."""
        return self._providers[0][1].model_name

    @property
    def last_used_model(self) -> str | None:
        """Most recent model to successfully serve a request, including fallback."""
        return self._last_used_model

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.15,
        max_output_tokens: int | None = None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None = None,
    ) -> dict[str, Any]:
        """Try each provider in order until structured JSON generation succeeds."""
        return await self._invoke_chain(
            operation="generate_json",
            invoker=lambda provider: provider.generate_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                thinking_level=thinking_level,
            ),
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
        """Try each provider in order until prose generation succeeds."""
        return await self._invoke_chain(
            operation="generate_text",
            invoker=lambda provider: provider.generate_text(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                thinking_level=thinking_level,
                min_output_chars=min_output_chars,
            ),
        )

    async def _invoke_chain(
        self,
        *,
        operation: str,
        invoker: Callable[[LLMProvider], Awaitable[_T]],
    ) -> _T:
        loop = asyncio.get_running_loop()
        deadline = (
            loop.time() + self._total_timeout_seconds
            if self._total_timeout_seconds is not None
            else None
        )
        last_error: Exception | None = None
        for index, (provider_name, provider) in enumerate(self._providers):
            remaining = deadline - loop.time() if deadline is not None else None
            if remaining is not None and remaining <= 0:
                break
            attempt_timeout = self._primary_attempt_timeout_seconds if index == 0 else None
            if remaining is not None:
                attempt_timeout = (
                    min(attempt_timeout, remaining) if attempt_timeout is not None else remaining
                )
            attempt_started = loop.time()
            try:
                if attempt_timeout is not None:
                    result = await asyncio.wait_for(invoker(provider), timeout=attempt_timeout)
                else:
                    result = await invoker(provider)
            except (ExternalServiceError, httpx.HTTPError, TimeoutError) as exc:
                last_error = exc
                error_code = (
                    exc.code if isinstance(exc, ExternalServiceError) else type(exc).__name__
                )
                logger.warning(
                    "llm_provider_attempt_failed provider=%s model=%s "
                    "operation=%s code=%s elapsed_ms=%.1f",
                    provider_name,
                    provider.model_name,
                    operation,
                    error_code,
                    (loop.time() - attempt_started) * 1000,
                    extra={
                        "provider": provider_name,
                        "model": provider.model_name,
                        "operation": operation,
                        "code": error_code,
                    },
                )
                continue

            winning_model = getattr(provider, "last_used_model", None) or provider.model_name
            self._last_used_model = winning_model
            logger.info(
                "llm_provider_selected provider=%s model=%s "
                "operation=%s fallback_used=%s elapsed_ms=%.1f",
                provider_name,
                winning_model,
                operation,
                index > 0,
                (loop.time() - attempt_started) * 1000,
                extra={
                    "provider": provider_name,
                    "model": winning_model,
                    "operation": operation,
                    "fallback_used": index > 0,
                },
            )
            return result

        if deadline is not None and loop.time() >= deadline:
            raise ExternalServiceError(
                "All available LLM providers exceeded the response deadline.",
                code="LLM_CHAIN_TIMEOUT",
                status_code=504,
                is_transient=True,
            )
        if last_error is not None:
            raise last_error
        raise ExternalServiceError(
            "No configured LLM provider succeeded.",
            code="LLM_CHAIN_EXHAUSTED",
            status_code=503,
            is_transient=True,
        )
