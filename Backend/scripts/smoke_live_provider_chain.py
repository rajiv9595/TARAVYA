"""Synthetic live failover smoke: mock Gemini 429, call real NVIDIA Lightning.

This verifies the actual TARAVYA provider *builder* and two response modes.
It does not touch the production API, databases, customer data or Gemini quota.

From Backend, with TARAVYA_FALLBACK_LLM_API_KEY set temporarily:
    uv run python -m scripts.smoke_live_provider_chain --confirm-live --reasoning-budget 512 --quota-cooldown 60

This probe validates the *real* fallback provider adapter (rather than
the earlier diagnostic gateway's injected reasoning parameter). It makes
two small real NVIDIA requests, while Gemini 429 remains simulated.

Only the NVIDIA completion endpoint receives network requests. Do not print keys.
The default makes two small NVIDIA requests (JSON and text).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from dataclasses import dataclass
from time import perf_counter
from typing import Any

import httpx
from pydantic import SecretStr
from src.core.config import Settings
from src.core.exceptions import ExternalServiceError
from src.integrations.gemini_client import build_council_llm_provider
from src.integrations.openai_compat_client import ChainedLLMProvider

NVIDIA_HOST = "integrate.api.nvidia.com"
NVIDIA_ENDPOINT = f"https://{NVIDIA_HOST}/v1/chat/completions"
LIGHTNING_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
GEMINI_HOST = "generativelanguage.googleapis.com"

# Keep external library logs from recording URLs, headers or details.
logging.getLogger("httpx").setLevel(logging.ERROR)
logging.getLogger("httpcore").setLevel(logging.ERROR)


def _branch_runtime_available() -> bool:
    """A piped script must not silently import stale backend code from main."""
    return "llm_council_chain_timeout_seconds" in Settings.model_fields and hasattr(
        ChainedLLMProvider, "last_used_model"
    )


@dataclass(slots=True)
class GatewayCounts:
    simulated_gemini_429: int = 0
    nvidia_requests: int = 0
    budget_checks: int = 0


MAX_REAL_NVIDIA_REQUESTS = 2


def _probe_settings(
    api_key: str,
    *,
    reasoning_budget: int | None = None,
    quota_cooldown: float = 0.0,
) -> Settings:
    """Explicit synthetic settings; no .env, production DB or Gemini credential needed."""
    return Settings(
        _env_file=None,
        env="test",
        database_url="postgresql+asyncpg://probe:probe@127.0.0.1:5432/probe_unused",
        redis_url="redis://127.0.0.1:6379/0",
        jwt_secret_key=os.urandom(32).hex(),  # Ephemeral; never used for real JWTs.
        gemini_api_key="SYNTHETIC_NEVER_SENT_TO_GOOGLE",
        gemini_council_model="gemini-3.8-flash",
        gemini_fallback_models=[],
        fallback_llm_base_url=f"https://{NVIDIA_HOST}/v1",
        fallback_llm_api_key=SecretStr(api_key),
        fallback_llm_models=[LIGHTNING_MODEL],
        fallback_llm_reasoning_budget_tokens=reasoning_budget,
        gemini_chat_quota_cooldown_seconds=quota_cooldown,
        llm_provider_order="gemini,fallback",
        gemini_council_timeout_seconds=5.0,
        gemini_transient_retry_attempts=0,
        fallback_llm_timeout_seconds=25.0,
        llm_council_primary_attempt_timeout_seconds=4.0,
        llm_council_chain_timeout_seconds=40.0,
    )


async def _run_probes(
    *,
    api_key: str,
    http_client: httpx.AsyncClient,
    modes: tuple[str, ...] = ("json", "text"),
    reasoning_budget: int | None = None,
    quota_cooldown: float = 0.0,
) -> list[tuple[str, float]]:
    """Exercise the actual configured Gemini -> NVIDIA chain through HTTP."""
    if not _branch_runtime_available():
        raise RuntimeError("LOCAL_BACKEND_OUTDATED")
    provider = build_council_llm_provider(
        _probe_settings(
            api_key,
            reasoning_budget=reasoning_budget,
            quota_cooldown=quota_cooldown,
        ),
        http_client=http_client,
    )
    if not isinstance(provider, ChainedLLMProvider):
        raise RuntimeError("Expected a chained provider. No network test was performed.")
    results: list[tuple[str, float]] = []
    for mode in modes:
        started = perf_counter()
        if mode == "json":
            value: Any = await provider.generate_json(
                system_prompt="Return one JSON object only; do not add commentary.",
                user_prompt='Return exactly {"status":"ok"} as a JSON object.',
                temperature=0.0,
                max_output_tokens=1024 if reasoning_budget is not None else 512,
            )
            valid = isinstance(value, dict) and value.get("status") == "ok"
        elif mode == "text":
            value = await provider.generate_text(
                system_prompt="You are an API connectivity test. Reply briefly.",
                user_prompt="Reply with exactly one word: READY",
                temperature=0.0,
                max_output_tokens=1024 if reasoning_budget is not None else 512,
            )
            valid = isinstance(value, str) and "READY" in value.upper() and len(value) < 500
        else:
            raise ValueError("Unsupported probe mode.")

        if not valid:
            raise RuntimeError(f"Received invalid {mode} content from the provider chain.")
        if provider.last_used_model != LIGHTNING_MODEL:
            raise RuntimeError(f"{mode} response did not come from the expected NVIDIA model.")
        results.append((mode, perf_counter() - started))
    return results


async def _live_probe(
    *,
    api_key: str,
    modes: tuple[str, ...],
    reasoning_budget: int | None = None,
    quota_cooldown: float = 0.0,
) -> int:
    counts = GatewayCounts()
    # These are the only real outbound requests. The Google host is intercepted
    # before the HTTP request can leave this process.
    async with httpx.AsyncClient(timeout=25.0, follow_redirects=False) as nvidia_client:

        async def gateway(request: httpx.Request) -> httpx.Response:
            if request.url.host == GEMINI_HOST:
                counts.simulated_gemini_429 += 1
                return httpx.Response(
                    429,
                    json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "Simulated quota"}},
                )
            if str(request.url) != NVIDIA_ENDPOINT or request.method != "POST":
                raise RuntimeError("Unexpected provider URL blocked by the smoke test.")
            if counts.nvidia_requests >= MAX_REAL_NVIDIA_REQUESTS:
                raise RuntimeError("NVIDIA_REQUEST_BUDGET_EXCEEDED")
            # Verify that the production provider actually serialized its
            # configured reasoning budget, without printing prompt content.
            payload = request.content
            try:
                body = json.loads(payload)
            except ValueError as exc:
                raise RuntimeError("INVALID_NVIDIA_REQUEST_JSON") from exc
            if not isinstance(body, dict) or body.get("model") != LIGHTNING_MODEL:
                raise RuntimeError("WRONG_NVIDIA_MODEL")
            if not isinstance(body.get("max_tokens"), int) or body["max_tokens"] > 1024:
                raise RuntimeError("NVIDIA_OUTPUT_TOKEN_LIMIT_EXCEEDED")
            expected_budget = (
                min(reasoning_budget, body["max_tokens"] - 1)
                if reasoning_budget is not None
                else None
            )
            if reasoning_budget is not None and body.get("reasoning_budget") != expected_budget:
                raise RuntimeError("NVIDIA_REASONING_BUDGET_NOT_FORWARDED")
            if reasoning_budget is None and "reasoning_budget" in body:
                raise RuntimeError("UNEXPECTED_NVIDIA_REASONING_BUDGET")
            counts.budget_checks += 1
            counts.nvidia_requests += 1
            return await nvidia_client.post(
                NVIDIA_ENDPOINT,
                content=request.content,
                headers={
                    "Authorization": request.headers["authorization"],
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                timeout=25.0,
            )

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(gateway),
            timeout=25.0,
        ) as routed_client:
            try:
                results = await _run_probes(
                    api_key=api_key,
                    http_client=routed_client,
                    modes=modes,
                    reasoning_budget=reasoning_budget,
                    quota_cooldown=quota_cooldown,
                )
            except ExternalServiceError as exc:
                # Do not display upstream responses; they might contain secrets.
                upstream = exc.details.get("upstream_status")
                status = upstream if isinstance(upstream, int) else "unknown"
                print(f"FAIL: code={exc.code} upstream_http={status}")
                return 1
            except (RuntimeError, ValueError, httpx.HTTPError, TimeoutError) as exc:
                print(f"FAIL: error_type={type(exc).__name__}")
                return 1

    for mode, duration in results:
        print(f"PASS: mode={mode} model={LIGHTNING_MODEL} duration_s={duration:.1f}")
    print(
        "ROUTING: "
        f"simulated_gemini_429={counts.simulated_gemini_429} "
        f"real_nvidia_requests={counts.nvidia_requests} "
        f"reasoning_budget_checks={counts.budget_checks}"
    )
    expected_gemini_requests = 1 if quota_cooldown > 0 else len(results)
    if (
        counts.simulated_gemini_429 != expected_gemini_requests
        or counts.nvidia_requests != len(results)
        or counts.budget_checks != len(results)
    ):
        print("FAIL: provider-routing call counts did not match the expected result.")
        return 1
    print("PASS: Gemini 429 -> NVIDIA Lightning failover using real NVIDIA API")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Live NVIDIA synthetic provider-chain smoke.")
    parser.add_argument(
        "--mode",
        choices=("json", "text", "both"),
        default="both",
        help="Run JSON, text, or both NVIDIA tests (default: both).",
    )
    parser.add_argument(
        "--reasoning-budget",
        type=int,
        default=None,
        help="Opt in to NVIDIA Lightning reasoning budget in the *actual* provider adapter.",
    )
    parser.add_argument(
        "--quota-cooldown",
        type=float,
        default=0.0,
        help="Opt in to Gemini chat 429 cooldown (seconds, 0-300) in the real provider.",
    )
    parser.add_argument(
        "--confirm-live",
        action="store_true",
        help="Required acknowledgment: makes up to two real NVIDIA requests.",
    )
    args = parser.parse_args()
    if not args.confirm_live:
        parser.error("Live requests require --confirm-live (up to two NVIDIA requests).")
    if args.reasoning_budget is not None and not 0 <= args.reasoning_budget <= 4096:
        parser.error("--reasoning-budget must be between 0 and 4096.")
    if not 0 <= args.quota_cooldown <= 300:
        parser.error("--quota-cooldown must be between 0 and 300.")
    if not _branch_runtime_available():
        print(
            "FAIL: LOCAL_BACKEND_OUTDATED. This script is from TARAVYA PR #9 but "
            "Python imported src from an older local Backend. Run the test from "
            "a PR #9 checkout, not by piping the script into an older main checkout."
        )
        sys.exit(2)
    key = os.environ.get("TARAVYA_FALLBACK_LLM_API_KEY", "").strip()
    if not key:
        print("FAIL: TARAVYA_FALLBACK_LLM_API_KEY is missing from this shell.")
        sys.exit(2)
    modes = ("json", "text") if args.mode == "both" else (args.mode,)
    try:
        sys.exit(
            asyncio.run(
                _live_probe(
                    api_key=key,
                    modes=modes,
                    reasoning_budget=args.reasoning_budget,
                    quota_cooldown=args.quota_cooldown,
                )
            )
        )
    except Exception as exc:
        # Never print exceptions that may contain private provider response data.
        print(f"FAIL: unexpected_error_type={type(exc).__name__}")
        sys.exit(1)


if __name__ == "__main__":
    main()
