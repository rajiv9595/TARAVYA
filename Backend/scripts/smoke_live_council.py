"""Bounded synthetic full-Council probe: simulated Gemini 429 -> real NVIDIA.

Runs the actual LangGraph Council on a synthetic FactPack, not the production
consultation API. RAG and session access are deliberately replaced with empty
in-process stubs; Gemini is intercepted. Only NVIDIA's completion endpoint may
receive outbound requests. No real profiles, customer prompts, DB or Redis.

From a PR #9 Backend checkout, with TARAVYA_FALLBACK_LLM_API_KEY set:
    uv run python -m scripts.smoke_live_council --confirm-live
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import sys
import uuid
from dataclasses import dataclass, field
from time import perf_counter
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import httpx
from src.ai_council.graph import CouncilExecutionResult, NeuroSymbolicCouncilService
from src.core.exceptions import ExternalServiceError
from src.integrations.gemini_client import (
    DeterministicStubEmbeddingProvider,
    build_council_llm_provider,
    build_router_llm_provider,
)
from src.integrations.openai_compat_client import ChainedLLMProvider
from src.services.rag_service import HybridRAGService

from scripts.smoke_live_provider_chain import (
    GEMINI_HOST,
    LIGHTNING_MODEL,
    NVIDIA_ENDPOINT,
    _branch_runtime_available,
    _probe_settings,
)

MAX_NVIDIA_REQUESTS = 8
MAX_OUTPUT_TOKENS = 2048
NVIDIA_HTTP_TIMEOUT_SECONDS = 40.0
COUNCIL_TIMEOUT_SECONDS = 115.0
QUESTION = "Explain how my Moon placement influences my career."
TIMING_RE = re.compile(r"^ai_council_stage_duration stage=(\w+) elapsed_ms=([\d.]+)$")

logging.getLogger("httpx").setLevel(logging.ERROR)
logging.getLogger("httpcore").setLevel(logging.ERROR)


@dataclass(slots=True)
class ProbeCounts:
    gemini_429: int = 0
    nvidia_requests: int = 0
    nvidia_json: int = 0
    nvidia_text: int = 0
    rag_searches: int = 0
    case_searches: int = 0
    completed_requests: int = 0
    timed_out_requests: int = 0


@dataclass(frozen=True, slots=True)
class ProbeResult:
    consultation: CouncilExecutionResult
    direct_fact: CouncilExecutionResult
    elapsed_seconds: float
    nvidia_before_direct_fact: int
    gemini_before_direct_fact: int


@dataclass(slots=True, eq=False)
class StageTimings(logging.Handler):
    durations_ms: dict[str, list[float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        logging.Handler.__init__(self)

    def emit(self, record: logging.LogRecord) -> None:
        if record.name != "taravya.ai.council":
            return
        match = TIMING_RE.fullmatch(record.getMessage())
        if match:
            self.durations_ms.setdefault(match.group(1), []).append(float(match.group(2)))


class _NoDatabaseSession:
    async def execute(self, *_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("DATABASE_ACCESS_BLOCKED")


def _synthetic_fact_pack() -> dict[str, Any]:
    """Fictional test fixtures, never derived from any person's birth record."""
    return {
        "engine_version": "synthetic-council-probe-v1",
        "parashari": {
            "lagna_rashi": "Taurus",
            "moon_rashi": "Sagittarius",
            "active_dasha": {
                "mahadasha": "Venus",
                "antardasha": "Jupiter",
                "antardasha_end_utc": "2027-03-01T00:00:00+00:00",
            },
            "key_yogas": [],
            "ashtakavarga": {"sav_total": 337},
        },
        "kp": {
            "cusp_sub_lords": {
                "10": {"sign_lord": "Saturn", "star_lord": "Jupiter", "sub_lord": "Mercury"}
            },
            "house_significators": {"10": ["Mercury", "Saturn"]},
        },
        "jaimini": {
            "atmakaraka": "Jupiter",
            "active_chara_dasha": {"mahadasha_rashi": "Scorpio"},
        },
        "gochar": {"sade_sati": {"is_active": False, "phase": "none"}},
        "varshaphal": {"varsheshwar": "Venus"},
    }


async def _run_council(
    *, api_key: str, http_client: httpx.AsyncClient, counts: ProbeCounts
) -> ProbeResult:
    """Run the real graph/provider builder with no live storage dependencies."""
    if not _branch_runtime_available():
        raise RuntimeError("LOCAL_BACKEND_OUTDATED")

    # Diagnostic-only settings: give a realistic specialist request a bounded
    # 40-second window, while keeping the full graph below the 120-second cap.
    # Do not change production timeout configuration through this smoke script.
    settings = _probe_settings(api_key).model_copy(
        update={
            "fallback_llm_timeout_seconds": NVIDIA_HTTP_TIMEOUT_SECONDS,
            "llm_council_chain_timeout_seconds": 45.0,
        }
    )
    router = build_router_llm_provider(settings, http_client=http_client)
    judge = build_council_llm_provider(settings, http_client=http_client)
    if not isinstance(router, ChainedLLMProvider) or not isinstance(judge, ChainedLLMProvider):
        raise RuntimeError("EXPECTED_CHAINED_PROVIDERS")

    async def empty_rules(_self: Any, *_args: Any, **_kwargs: Any) -> Any:
        counts.rag_searches += 1
        return SimpleNamespace(hits=[])

    async def empty_cases(_self: Any, *_args: Any, **_kwargs: Any) -> list[Any]:
        counts.case_searches += 1
        return []

    rag = HybridRAGService(embedding_provider=DeterministicStubEmbeddingProvider())
    council = NeuroSymbolicCouncilService(
        session=_NoDatabaseSession(),  # type: ignore[arg-type]
        llm_provider=judge,
        router_llm_provider=router,
        rag_service=rag,
        total_timeout_seconds=COUNCIL_TIMEOUT_SECONDS,
    )

    with (
        patch.object(HybridRAGService, "search_rules", empty_rules),
        patch.object(HybridRAGService, "search_analog_case_studies", empty_cases),
    ):
        started = perf_counter()
        consultation = await council.consult(
            profile_id=uuid.uuid4(),
            session_id=uuid.uuid4(),
            user_message=QUESTION,
            fact_pack=_synthetic_fact_pack(),
        )
        elapsed = perf_counter() - started
        before_nvidia = counts.nvidia_requests
        before_gemini = counts.gemini_429
        direct_fact = await council.consult(
            profile_id=uuid.uuid4(),
            session_id=uuid.uuid4(),
            user_message="What is my Moon sign?",
            fact_pack=_synthetic_fact_pack(),
        )

    return ProbeResult(
        consultation=consultation,
        direct_fact=direct_fact,
        elapsed_seconds=elapsed,
        nvidia_before_direct_fact=before_nvidia,
        gemini_before_direct_fact=before_gemini,
    )


def _quality_gates(result: ProbeResult, counts: ProbeCounts) -> dict[str, bool]:
    """Check technical integration only; human answer quality still needs review."""
    answer = result.consultation
    return {
        "career_intent": answer.domain == "career",
        "focused_specialist": [item.get("system") for item in answer.specialist_summaries]
        == ["parashari"],
        "substantive_answer": len(answer.response_text.strip()) >= 120,
        "verifier_passed": answer.verification_report.get("passed") is True
        and not answer.verification_report.get("violations"),
        "winning_model_lightning": answer.model_name == LIGHTNING_MODEL,
        "provider_failover": counts.gemini_429 >= 3
        and counts.nvidia_json >= 2
        and counts.nvidia_text >= 1,
        "rag_stage_executed_without_storage": counts.rag_searches > 0 and counts.case_searches > 0,
        "direct_fact_from_engine_data": result.direct_fact.response_text
        == "Your Moon sign (Janma Rashi) is **Sagittarius**."
        and result.direct_fact.model_name == "deterministic-fact-pack"
        and result.direct_fact.verification_report.get("is_direct_fact") is True,
        "direct_fact_zero_provider_calls": counts.nvidia_requests
        == result.nvidia_before_direct_fact
        and counts.gemini_429 == result.gemini_before_direct_fact,
        "nvidia_request_budget": 1 <= counts.nvidia_requests <= MAX_NVIDIA_REQUESTS,
        "within_consultation_timeout": result.elapsed_seconds < COUNCIL_TIMEOUT_SECONDS,
    }


def _safe_completion_metadata(response: httpx.Response) -> str:
    """Summarize provider output shape only, never actual completion contents.

    An HTTP 200 is not proof of a usable message. Reasoning-heavy models may
    spend the token budget before emitting any final `content` text.
    """
    if response.status_code != 200:
        return "shape=http_non_200"
    try:
        payload = response.json()
    except ValueError:
        return "shape=invalid_json"
    if not isinstance(payload, dict):
        return "shape=not_object"
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        return "shape=no_choices"
    choice = choices[0]
    if not isinstance(choice, dict):
        return "shape=invalid_choice"
    raw_finish = choice.get("finish_reason")
    finish = (
        raw_finish
        if isinstance(raw_finish, str)
        and raw_finish in {"stop", "length", "tool_calls", "content_filter", "function_call"}
        else "other"
    )
    message = choice.get("message")
    if not isinstance(message, dict):
        return f"shape=no_message finish={finish}"

    content = message.get("content")
    if isinstance(content, str):
        content_kind = "text"
        content_chars = len(content)
    elif isinstance(content, list):
        content_kind = "parts"
        content_chars = sum(
            len(part) if isinstance(part, str) else
            len(part.get("text", "")) if isinstance(part, dict)
            and isinstance(part.get("text"), str) else 0
            for part in content
        )
    elif content is None:
        content_kind = "null"
        content_chars = 0
    else:
        content_kind = "other"
        content_chars = 0

    reasoning = message.get("reasoning")
    if not isinstance(reasoning, str):
        reasoning = message.get("reasoning_content")
    reasoning_chars = len(reasoning) if isinstance(reasoning, str) else 0

    usage = payload.get("usage")
    completion_tokens = (
        usage.get("completion_tokens") if isinstance(usage, dict) else None
    )
    if type(completion_tokens) is not int or not 0 <= completion_tokens <= 32768:
        completion_tokens = -1
    return (
        f"shape=message finish={finish} content_kind={content_kind} "
        f"content_chars={content_chars} reasoning_chars={reasoning_chars} "
        f"completion_tokens={completion_tokens}"
    )


async def _live_probe(*, api_key: str, reasoning_budget: int | None = None) -> int:
    counts = ProbeCounts()
    stages = StageTimings()
    council_logger = logging.getLogger("taravya.ai.council")
    old_level = council_logger.level
    council_logger.setLevel(logging.INFO)
    council_logger.addHandler(stages)
    try:
        async with httpx.AsyncClient(
            timeout=NVIDIA_HTTP_TIMEOUT_SECONDS, follow_redirects=False, trust_env=False
        ) as nvidia_client:

            async def gateway(request: httpx.Request) -> httpx.Response:
                if request.method == "POST" and request.url.host == GEMINI_HOST:
                    counts.gemini_429 += 1
                    return httpx.Response(
                        429,
                        json={
                            "error": {
                                "status": "RESOURCE_EXHAUSTED",
                                "message": "Simulated quota",
                            }
                        },
                    )
                if request.method != "POST" or str(request.url) != NVIDIA_ENDPOINT:
                    raise RuntimeError("UNEXPECTED_OUTBOUND_REQUEST_BLOCKED")
                if request.headers.get("authorization") != f"Bearer {api_key}":
                    raise RuntimeError("UNEXPECTED_AUTH_HEADER")
                counts.nvidia_requests += 1
                if counts.nvidia_requests > MAX_NVIDIA_REQUESTS:
                    raise RuntimeError("NVIDIA_REQUEST_BUDGET_EXCEEDED")
                payload = json.loads(request.content)
                if payload.get("model") != LIGHTNING_MODEL or payload.get("stream") is not False:
                    raise RuntimeError("UNEXPECTED_MODEL_OR_STREAMING")
                # Cap the max generated tokens in this probe, even on judge retries.
                payload["max_tokens"] = min(
                    max(1, int(payload.get("max_tokens", MAX_OUTPUT_TOKENS))),
                    MAX_OUTPUT_TOKENS,
                )
                if reasoning_budget is not None:
                    # NVIDIA's official Lightning API documents that internal
                    # reasoning consumes max_tokens; cap it for this synthetic
                    # diagnostic only. The production provider is unaffected.
                    payload["reasoning_budget"] = min(
                        reasoning_budget, payload["max_tokens"] - 1
                    )
                if "response_format" in payload:
                    counts.nvidia_json += 1
                else:
                    counts.nvidia_text += 1
                # Only safe request metadata is emitted; prompts/results stay private.
                system_prompt = str(payload.get("messages", [{}])[0].get("content", ""))
                stage = (
                    "router"
                    if "NODE0_ROUTER" in system_prompt
                    else "specialist"
                    if "SPECIALIST_" in system_prompt
                    else "judge"
                    if "CONVERGENCE_JUDGE" in system_prompt
                    else "other"
                )
                started = perf_counter()
                try:
                    response = await nvidia_client.post(
                        NVIDIA_ENDPOINT,
                        json=payload,
                        headers={
                            "Authorization": request.headers["authorization"],
                            "Content-Type": "application/json",
                            "Accept": "application/json",
                        },
                        timeout=NVIDIA_HTTP_TIMEOUT_SECONDS,
                    )
                except httpx.TimeoutException:
                    counts.timed_out_requests += 1
                    print(
                        f"PROVIDER: stage={stage} mode={'json' if 'response_format' in payload else 'text'} "
                        f"status=timeout elapsed_s={perf_counter() - started:.1f} "
                        f"max_tokens={payload['max_tokens']}"
                    )
                    raise
                counts.completed_requests += 1
                print(
                    f"PROVIDER: stage={stage} mode={'json' if 'response_format' in payload else 'text'} "
                    f"http={response.status_code} elapsed_s={perf_counter() - started:.1f} "
                    f"max_tokens={payload['max_tokens']}"
                )
                print(
                    f"PROVIDER_META: stage={stage} {_safe_completion_metadata(response)}"
                )
                return response

            async with httpx.AsyncClient(
                transport=httpx.MockTransport(gateway),
                timeout=NVIDIA_HTTP_TIMEOUT_SECONDS,
                follow_redirects=False,
                trust_env=False,
            ) as routed_client:
                try:
                    result = await _run_council(
                        api_key=api_key, http_client=routed_client, counts=counts
                    )
                except ExternalServiceError as exc:
                    print(f"FAIL: code={exc.code}")
                    return 1
                except Exception as exc:
                    print(f"FAIL: error_type={type(exc).__name__}")
                    return 1

        checks = _quality_gates(result, counts)
        for name, passed in checks.items():
            print(f"{'PASS' if passed else 'FAIL'}: {name}")
        print(
            "METRICS: "
            f"consultation_duration_s={result.elapsed_seconds:.1f} "
            f"response_chars={len(result.consultation.response_text)} "
            f"model={result.consultation.model_name}"
        )
        return 0 if all(checks.values()) else 1
    finally:
        council_logger.removeHandler(stages)
        council_logger.setLevel(old_level)
        for stage_name, duration_values in stages.durations_ms.items():
            print(
                "STAGE: "
                f"name={stage_name} "
                f"calls={len(duration_values)} "
                f"total_ms={sum(duration_values):.1f}"
            )
        print(
            "ROUTING: "
            f"simulated_gemini_429={counts.gemini_429} "
            f"real_nvidia_requests={counts.nvidia_requests} "
            f"json_requests={counts.nvidia_json} "
            f"text_requests={counts.nvidia_text} "
            f"mock_rag_searches={counts.rag_searches} "
            f"completed_nvidia={counts.completed_requests} "
            f"timed_out_nvidia={counts.timed_out_requests}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthetic real-NVIDIA Council gate.")
    parser.add_argument(
        "--confirm-live",
        action="store_true",
        help="Explicitly allow up to 8 short live NVIDIA requests.",
    )
    parser.add_argument(
        "--reasoning-budget",
        type=int,
        default=None,
        help="Optional diagnostic-only NVIDIA thinking budget (0..1024).",
    )
    args = parser.parse_args()
    if args.reasoning_budget is not None and not 0 <= args.reasoning_budget <= 1024:
        print("FAIL: INVALID_REASONING_BUDGET (must be 0..1024).")
        sys.exit(2)
    if not args.confirm_live:
        print("FAIL: LIVE_CONFIRMATION_REQUIRED (use --confirm-live).")
        sys.exit(2)
    if not _branch_runtime_available():
        print("FAIL: LOCAL_BACKEND_OUTDATED. Run from the PR #9 Backend checkout.")
        sys.exit(2)
    key = os.environ.get("TARAVYA_FALLBACK_LLM_API_KEY", "").strip()
    if not key:
        print("FAIL: TARAVYA_FALLBACK_LLM_API_KEY is missing.")
        sys.exit(2)
    try:
        sys.exit(
            asyncio.run(
                _live_probe(api_key=key, reasoning_budget=args.reasoning_budget)
            )
        )
    except Exception as exc:
        print(f"FAIL: unexpected_error_type={type(exc).__name__}")
        sys.exit(1)


if __name__ == "__main__":
    main()
