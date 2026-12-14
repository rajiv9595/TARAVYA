"""Bounded full-Council real-NVIDIA probe with a REAL calculated, fictional chart.

Unlike smoke_live_council, the FactPack is calculated by Swiss Ephemeris.
The actual HybridRAGService fuses nonempty, explicitly synthetic QA rules,
whose repository lookup is in-memory; no customer data or DB connection exists.
The real LangGraph, provider adapter, verifier and retry paths are exercised.

Gemini is *always* simulated HTTP 429. The only permitted real network target
is NVIDIA Lightning completions (<= 6 HTTP attempts, each <= 2048 max tokens).
This is NOT an assessment with real reviewed astrology books or a real DB.

From Backend with a private TARAVYA_FALLBACK_LLM_API_KEY in environment:
    uv run python -m scripts.smoke_real_chart_live_council --confirm-live
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from pathlib import Path
from time import perf_counter
from typing import Any
from unittest.mock import patch

import httpx
from src.ai_council import nodes as council_nodes
from src.ai_council.graph import CouncilExecutionResult, NeuroSymbolicCouncilService
from src.ai_council.verifier import SymbolicVerificationResult, verify_and_repair_response
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.core.exceptions import ExternalServiceError
from src.integrations.gemini_client import (
    DeterministicStubEmbeddingProvider,
    build_council_llm_provider,
    build_router_llm_provider,
)
from src.models.ai_knowledge import AstrologicalRule
from src.models.birth_profile import BirthProfile
from src.repositories.case_study_repo import CaseStudyRepository
from src.repositories.profile_repo import BirthProfileRepository
from src.repositories.rag_repo import (
    AstrologicalRuleRepository,
    DenseRuleCandidate,
    SparseRuleCandidate,
)
from src.services.ai_fact_pack import AiFactPackBuilder
from src.services.rag_service import HybridRAGService

from scripts.smoke_live_provider_chain import (
    GEMINI_HOST,
    LIGHTNING_MODEL,
    NVIDIA_ENDPOINT,
    _branch_runtime_available,
    _probe_settings,
)

EPHE_DIR = Path(__file__).resolve().parents[1] / "ephe"
MAX_NVIDIA_REQUESTS = 6
MAX_NVIDIA_OUTPUT_TOKENS = 2048
REASONING_BUDGET = 512
COUNCIL_TIMEOUT_SECONDS = 115.0
NVIDIA_TIMEOUT_SECONDS = 30.0
QUESTION = "Explain how my Moon placement relates to my career, citing only verified chart facts."
SYNTHETIC_SOURCE = "SYNTHETIC QA RULE - NOT SCHOLARLY EVIDENCE"

logging.getLogger("httpx").setLevel(logging.ERROR)
logging.getLogger("httpcore").setLevel(logging.ERROR)


class _NoDatabaseSession:
    async def execute(self, *_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("DATABASE_ACCESS_BLOCKED")


@dataclass(slots=True)
class TestCounters:
    gemini_simulated_429: int = 0
    nvidia_requests: int = 0
    nvidia_json: int = 0
    nvidia_text: int = 0
    completed_nvidia: int = 0
    rag_searches: int = 0
    case_searches: int = 0


@dataclass(frozen=True, slots=True)
class VerifierAttempt:
    """Ephemeral trace of one verification pass for fictional QA drafts only."""

    repair_requested: bool
    passed: bool
    violation_codes: tuple[str, ...]
    draft_text: str


@dataclass(frozen=True, slots=True)
class ProbeResult:
    consultation: CouncilExecutionResult
    direct_fact: CouncilExecutionResult
    actual_moon_sign: str
    rules: tuple[str, ...]
    duration_seconds: float
    before_direct_http: tuple[int, int]
    after_direct_http: tuple[int, int]
    verifier_attempts: tuple[VerifierAttempt, ...]


def _fictional_birth_profile() -> BirthProfile:
    """Manufactured QA subject: not the developer's or any customer's profile."""
    return BirthProfile(
        id=uuid.UUID("60606060-6060-6060-6060-606060606060"),
        user_id=uuid.UUID("70707070-7070-7070-7070-707070707070"),
        name="Fictional Chart For QA Only",
        birth_date=date(2001, 4, 21),
        birth_time=time(10, 30),
        latitude=18.5204,
        longitude=73.8567,
        iana_timezone="Asia/Kolkata",
        place_name="Pune fictional test profile",
        dst_ambiguity_policy="raise",
    )


def _qa_rules() -> list[AstrologicalRule]:
    """Source labels explicitly prohibit presenting these as real classical rules."""
    rows = (
        ("vedic", "Moon placement review", "Review Moon sign and house using computed data."),
        (
            "vedic",
            "Career house review",
            "Examine the computed tenth house without inventing events.",
        ),
        (
            "general",
            "Dasha evidence review",
            "Only quote actual active dasha dates from the FactPack.",
        ),
    )
    rules: list[AstrologicalRule] = []
    now = datetime(2026, 12, 13, tzinfo=UTC)
    for i, (system, title, effect) in enumerate(rows, start=1):
        rules.append(
            AstrologicalRule(
                id=uuid.UUID(f"80808080-8080-8080-8080-{i:012d}"),
                rule_code=f"QA_ONLY_MOON_CAREER_{i:03d}",
                system=system,
                domain="career",
                title=title,
                condition_json={"qa_only": True},
                effect_text=effect,
                source_book=SYNTHETIC_SOURCE,
                source_reference=f"QA-{i}",
                confidence=0.7,
                status="approved",
                created_at=now,
                updated_at=now,
            )
        )
    return rules


async def _build_computed_pack(profile: BirthProfile) -> dict[str, Any]:
    """The unmodified production calculation builder; only ownership lookup is mocked."""

    async def owned(
        _self: Any,
        profile_id: uuid.UUID,
        *,
        owner_user_id: uuid.UUID | None = None,
    ) -> BirthProfile | None:
        if profile_id == profile.id and owner_user_id == profile.user_id:
            return profile
        return None

    settings = _probe_settings("test-key-never-used-for-factpack")
    with patch.object(BirthProfileRepository, "get_by_id", owned):
        builder = AiFactPackBuilder(
            session=_NoDatabaseSession(),  # type: ignore[arg-type]
            redis=None,
            ephemeris=EphemerisEngine(EPHE_DIR),
            settings=settings,
            compute_semaphore=asyncio.Semaphore(1),
        )
        return await builder.build(
            profile_id=profile.id,
            owner_user_id=uuid.UUID("70707070-7070-7070-7070-707070707070"),
            target_utc=datetime(2026, 12, 13, 0, 0, tzinfo=UTC),
        )


async def _execute_council(
    *,
    api_key: str,
    http_client: httpx.AsyncClient,
    counts: TestCounters,
) -> ProbeResult:
    """Real chart, actual hybrid RRF, real graph; provider transport supplied externally."""
    if not _branch_runtime_available():
        raise RuntimeError("LOCAL_BACKEND_OUTDATED")

    profile = _fictional_birth_profile()
    pack = await _build_computed_pack(profile)
    moon_sign = str(pack["parashari"]["moon_rashi"])
    if not moon_sign or moon_sign == "Unknown":
        raise RuntimeError("COMPUTED_MOON_MISSING")
    if not pack["parashari"]["d10_lagna_rashi"] or not pack["kp"]["cusp_sub_lords"]["10"]:
        raise RuntimeError("COMPUTED_CROSS_SYSTEM_FACTS_MISSING")

    rules = _qa_rules()
    by_id = {rule.id: rule for rule in rules}

    async def dense(
        _self: Any,
        *,
        query_embedding: list[float],
        top_k: int,
        system: str | None = None,
        domain: str | None = None,
    ) -> list[DenseRuleCandidate]:
        counts.rag_searches += 1
        if len(query_embedding) != 768 or top_k < 1:
            raise RuntimeError("UNEXPECTED_EMBEDDING")
        selected = [
            r
            for r in rules
            if r.status == "approved"
            and (system is None or r.system == system)
            and (domain is None or r.domain == domain)
        ]
        return [
            DenseRuleCandidate(rule_id=r.id, cosine_distance=0.12, cosine_similarity=0.88)
            for r in selected
        ]

    async def sparse(
        _self: Any,
        *,
        query_text: str,
        top_k: int,
        system: str | None = None,
        domain: str | None = None,
    ) -> list[SparseRuleCandidate]:
        if top_k < 1 or not query_text:
            raise RuntimeError("RAG_QUERY_MISSING")
        selected = [
            r
            for r in rules
            if r.status == "approved"
            and (system is None or r.system == system)
            and (domain is None or r.domain == domain)
        ]
        return [SparseRuleCandidate(rule_id=r.id, bm25_score=2.0) for r in selected]

    async def hydrate(_self: Any, ids: list[uuid.UUID]) -> dict[uuid.UUID, AstrologicalRule]:
        return {rid: by_id[rid] for rid in ids if rid in by_id}

    async def no_case_studies(_self: Any, **_kwargs: Any) -> list[Any]:
        counts.case_searches += 1
        return []

    settings = _probe_settings(
        api_key, reasoning_budget=REASONING_BUDGET, quota_cooldown=60.0
    ).model_copy(
        update={
            "fallback_llm_timeout_seconds": NVIDIA_TIMEOUT_SECONDS,
            "llm_council_chain_timeout_seconds": 40.0,
        }
    )
    rag = HybridRAGService(embedding_provider=DeterministicStubEmbeddingProvider())
    council = NeuroSymbolicCouncilService(
        session=_NoDatabaseSession(),  # type: ignore[arg-type]
        llm_provider=build_council_llm_provider(settings, http_client=http_client),
        router_llm_provider=build_router_llm_provider(settings, http_client=http_client),
        rag_service=rag,
        total_timeout_seconds=COUNCIL_TIMEOUT_SECONDS,
        max_physical_llm_requests=MAX_NVIDIA_REQUESTS + 1,
    )

    verifier_attempts: list[VerifierAttempt] = []

    def trace_verifier(
        draft_text: str,
        fact_pack: dict[str, Any],
        *,
        apply_repair: bool = False,
        allowed_source_ids: set[str] | None = None,
        allowed_citations: set[str] | None = None,
    ) -> SymbolicVerificationResult:
        result = verify_and_repair_response(
            draft_text,
            fact_pack,
            apply_repair=apply_repair,
            allowed_source_ids=allowed_source_ids,
            allowed_citations=allowed_citations,
        )
        verifier_attempts.append(
            VerifierAttempt(
                repair_requested=apply_repair,
                passed=result.passed,
                violation_codes=tuple(result.violations),
                draft_text=draft_text,
            )
        )
        return result

    with (
        patch.object(council_nodes, "verify_and_repair_response", trace_verifier),
        patch.object(AstrologicalRuleRepository, "fetch_dense_candidates", dense),
        patch.object(AstrologicalRuleRepository, "fetch_sparse_candidates", sparse),
        patch.object(AstrologicalRuleRepository, "get_many_by_ids", hydrate),
        patch.object(CaseStudyRepository, "search_similar_approved", no_case_studies),
    ):
        start = perf_counter()
        consultation = await council.consult(
            profile_id=profile.id,
            session_id=uuid.uuid4(),
            user_message=QUESTION,
            fact_pack=pack,
        )
        duration = perf_counter() - start
        before = (counts.gemini_simulated_429, counts.nvidia_requests)
        direct_fact = await council.consult(
            profile_id=profile.id,
            session_id=uuid.uuid4(),
            user_message="What is my Moon sign?",
            fact_pack=pack,
        )
        after = (counts.gemini_simulated_429, counts.nvidia_requests)

    return ProbeResult(
        consultation=consultation,
        direct_fact=direct_fact,
        actual_moon_sign=moon_sign,
        rules=tuple(r.rule_code for r in rules),
        duration_seconds=duration,
        before_direct_http=before,
        after_direct_http=after,
        verifier_attempts=tuple(verifier_attempts),
    )


def _quality_gates(result: ProbeResult, counts: TestCounters) -> dict[str, bool]:
    ans = result.consultation
    cited = {str(rule.get("rule_code")) for rule in ans.cited_rules}
    approved = set(result.rules)
    return {
        "actual_swiss_ephemeris_factpack": result.actual_moon_sign not in ("", "Unknown"),
        "moon_direct_fact_matches_engine": (
            result.actual_moon_sign in result.direct_fact.response_text
            and result.direct_fact.verification_report.get("is_direct_fact") is True
        ),
        "direct_fact_zero_external_requests": result.before_direct_http == result.after_direct_http,
        "actual_rag_rrf_nonempty": counts.rag_searches >= 1 and len(cited) >= 2,
        "retrieved_source_allowlist": bool(cited) and cited <= approved,
        "career_routed": ans.domain == "career",
        "focused_specialist_ran": any(
            s.get("system") == "parashari" for s in ans.specialist_summaries
        ),
        "symbolic_verifier_passed": ans.verification_report.get("passed") is True
        and not ans.verification_report.get("violations"),
        "nonempty_final_answer": len(ans.response_text.strip()) >= 80,
        "winning_real_nvidia_adapter": ans.model_name == LIGHTNING_MODEL,
        "simulated_gemini_429_seen": counts.gemini_simulated_429 >= 1,
        "real_request_budget_respected": 1 <= counts.nvidia_requests <= MAX_NVIDIA_REQUESTS,
        "within_turn_deadline": result.duration_seconds < COUNCIL_TIMEOUT_SECONDS,
    }


async def _run_probe(
    *,
    api_key: str,
    nvidia_client: httpx.AsyncClient,
) -> tuple[ProbeResult, TestCounters]:
    """Strict external allowlist; reuse with MockTransport for zero-credit tests."""
    counts = TestCounters()

    async def gateway(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.host == GEMINI_HOST:
            counts.gemini_simulated_429 += 1
            return httpx.Response(
                429, json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "Simulated quota"}}
            )
        if request.method != "POST" or str(request.url) != NVIDIA_ENDPOINT:
            raise RuntimeError("OUTBOUND_REQUEST_BLOCKED")
        if request.headers.get("authorization") != f"Bearer {api_key}":
            raise RuntimeError("UNEXPECTED_PROVIDER_AUTH")
        if counts.nvidia_requests >= MAX_NVIDIA_REQUESTS:
            raise RuntimeError("REAL_NVIDIA_REQUEST_LIMIT_REACHED")
        payload = json.loads(request.content)
        if (
            not isinstance(payload, dict)
            or payload.get("model") != LIGHTNING_MODEL
            or payload.get("stream") is not False
        ):
            raise RuntimeError("UNEXPECTED_NVIDIA_PAYLOAD")
        if payload.get("reasoning_budget") != REASONING_BUDGET:
            raise RuntimeError("PRODUCTION_ADAPTER_DID_NOT_FORWARD_REASONING_BUDGET")
        max_tokens = payload.get("max_tokens")
        if type(max_tokens) is not int or max_tokens < 2:
            raise RuntimeError("UNBOUNDED_OUTPUT_REQUEST")
        # Enforce a small hard test-only ceiling. Does not edit the real provider.
        payload["max_tokens"] = min(max_tokens, MAX_NVIDIA_OUTPUT_TOKENS)
        payload["reasoning_budget"] = min(payload["reasoning_budget"], payload["max_tokens"] - 1)
        counts.nvidia_requests += 1
        if "response_format" in payload:
            counts.nvidia_json += 1
        else:
            counts.nvidia_text += 1
        response = await nvidia_client.post(
            NVIDIA_ENDPOINT,
            json=payload,
            headers={
                "Authorization": request.headers["authorization"],
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            timeout=NVIDIA_TIMEOUT_SECONDS,
        )
        counts.completed_nvidia += 1
        return response

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(gateway),
        timeout=NVIDIA_TIMEOUT_SECONDS,
        follow_redirects=False,
        trust_env=False,
    ) as routed:
        result = await _execute_council(api_key=api_key, http_client=routed, counts=counts)
    return result, counts


async def _live(api_key: str, *, show_answer: bool) -> int:
    async with httpx.AsyncClient(
        timeout=NVIDIA_TIMEOUT_SECONDS,
        trust_env=False,
        follow_redirects=False,
    ) as nvidia_client:
        try:
            result, counts = await _run_probe(api_key=api_key, nvidia_client=nvidia_client)
        except ExternalServiceError as exc:
            print(f"FAIL: code={exc.code}")
            return 1
        except Exception as exc:
            print(f"FAIL: error_type={type(exc).__name__}")
            return 1

    checks = _quality_gates(result, counts)
    for index, attempt in enumerate(result.verifier_attempts, start=1):
        # Report *why* the safety gate rejected the model. The source profile
        # is fictional and the trace is ephemeral; no prompt/key is persisted.
        categories = (
            ",".join(sorted({code.split(":", 1)[0] for code in attempt.violation_codes})) or "none"
        )
        print(
            f"VERIFIER: pass={index} passed={attempt.passed} "
            f"repair_requested={attempt.repair_requested} "
            f"violations={len(attempt.violation_codes)} categories={categories}"
        )
        if not attempt.passed:
            for code in attempt.violation_codes[:12]:
                print(f"VERIFIER_CODE: pass={index} {code[:220]}")
            if show_answer:
                print(f"FICTIONAL_QA_REJECTED_DRAFT_{index}_BEGIN")
                print(attempt.draft_text[:3000])
                print(f"FICTIONAL_QA_REJECTED_DRAFT_{index}_END")
    for key, value in checks.items():
        print(f"{'PASS' if value else 'FAIL'}: {key}")
    print(
        "METRICS: "
        f"duration_s={result.duration_seconds:.1f} "
        f"answer_chars={len(result.consultation.response_text)} "
        f"model={result.consultation.model_name} "
        f"simulated_gemini_429={counts.gemini_simulated_429} "
        f"real_nvidia_requests={counts.nvidia_requests} "
        f"nvidia_json={counts.nvidia_json} nvidia_text={counts.nvidia_text} "
        f"retrieved_rules={len(result.consultation.cited_rules)}"
    )
    if show_answer:
        print("FICTIONAL_QA_ANSWER_BEGIN")
        print(result.consultation.response_text[:6000])
        print("FICTIONAL_QA_ANSWER_END")
    return 0 if all(checks.values()) else 1


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fictional computed-chart + synthetic RAG + real NVIDIA Council gate."
    )
    parser.add_argument(
        "--confirm-live",
        action="store_true",
        help="Explicitly authorize up to six real NVIDIA Lightning API requests.",
    )
    parser.add_argument(
        "--show-answer",
        action="store_true",
        help="Print the fictional QA model response for human evaluation.",
    )
    args = parser.parse_args()
    if not args.confirm_live:
        parser.error("Live requests require --confirm-live.")
    if not _branch_runtime_available():
        parser.error("Run this from the current PR #9 backend checkout.")
    if not EPHE_DIR.is_dir():
        parser.error("Ephemeris directory missing; run the normal fetch_ephemeris script.")
    key = os.environ.get("TARAVYA_FALLBACK_LLM_API_KEY", "").strip()
    if not key:
        parser.error("Set TARAVYA_FALLBACK_LLM_API_KEY locally, never paste it in chat.")
    sys.exit(asyncio.run(_live(key, show_answer=args.show_answer)))


if __name__ == "__main__":
    main()
