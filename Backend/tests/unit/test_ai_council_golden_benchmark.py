"""Unit tests for AI-4 28-Case Golden Chart Benchmark, 100-Card RAG, & Provider Parity."""

from __future__ import annotations

import json
import time
from typing import Any

import pytest
from pydantic import SecretStr
from src.ai_council.golden_eval import (
    ARCHETYPE_ORDER,
    InMemoryCorpusHybridRAGService,
    build_isolated_provider_pair,
    load_golden_cases,
    run_golden_case_suite,
    run_live_provider_parity,
    select_cases_for_run,
    validate_golden_fixture_integrity,
)
from src.core.config import Settings
from src.integrations.gemini_client import DeterministicStubLLMProvider, GeminiLLMProvider
from src.integrations.openai_compat_client import ChainedLLMProvider, OpenAICompatibleLLMProvider


def _isolated_test_settings() -> Settings:
    return Settings(
        _env_file=None,
        env="test",
        database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/taravya_test",
        redis_url="redis://127.0.0.1:6379/1",
        jwt_secret_key="test-jwt-secret-key-for-golden-benchmark",
        rate_limit_enabled=False,
        gemini_api_key="AIzaDummyKeyForProviderIsolationUnitTest123456",
        gemini_council_model="gemini-3.8-flash",
        gemini_router_model="gemini-3.5-flash-lite",
        fallback_llm_base_url="https://integrate.api.nvidia.com/v1",
        fallback_llm_api_key=SecretStr("nvapi-DummyKeyForProviderIsolationUnitTest123456"),
        fallback_llm_models=["nvidia/nemotron-3.5-bolt-e4b", "meta/llama-3.3-70b-instruct"],
    )


@pytest.mark.unit
def test_golden_cases_fixture_zero_pii_and_real_ephemeris_fidelity() -> None:
    """All 28 golden cases cover 7 archetypes cleanly, contain zero PII, & match real charts."""
    fixture = load_golden_cases()
    cases = fixture["cases"]
    assert len(cases) == 28

    integrity = validate_golden_fixture_integrity(fixture)
    assert integrity["verified"] is True
    assert integrity["total_cases"] == 28
    assert integrity["unique_charts"] >= 10
    for arch in ARCHETYPE_ORDER:
        assert integrity["archetypes"].get(arch) == 4

    # Round-robin live_limit=7 selects exactly 1 case per archetype deterministically.
    sampled = select_cases_for_run(cases, live_limit=7)
    assert len(sampled) == 7
    assert [c["archetype"] for c in sampled] == list(ARCHETYPE_ORDER)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_in_memory_100_card_hybrid_rag_service() -> None:
    """InMemoryCorpusHybridRAGService indexes all 100 KB Rule Cards and returns domain-scoped hits."""
    rag = InMemoryCorpusHybridRAGService()
    await rag.ensure_indexed()
    assert rag.corpus_size == 100

    edu_out = await rag.search_rules(
        None,
        query="masters degree scholarship university education 5th 9th mercury jupiter",
        system="vedic",
        domain="career",
        limit=5,
        signal_tokens=["education", "scholarship", "mercury", "jupiter", "9th"],
    )
    edu_codes = [h.rule.rule_code for h in edu_out.hits]
    assert any("education" in code or "saraswati" in code for code in edu_codes)

    muh_out = await rag.search_rules(
        None,
        query="sumuhurtam uttama shubha panchak tarabala chandrabala griha pravesh",
        system="general",
        domain="timing",
        limit=5,
        signal_tokens=["muhurta", "sumuhurtam", "uttama", "shubha"],
    )
    assert any(h.rule.rule_code.startswith("muhurta_") for h in muh_out.hits)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_golden_28_case_offline_suite_scores_and_guardrails() -> None:
    """Full 28-case end-to-end offline suite achieves 100% pass, 100% verifier, & 0% FP in <10s."""
    t0 = time.perf_counter()
    report = await run_golden_case_suite(provider_kind="stub")
    elapsed = time.perf_counter() - t0

    assert elapsed < 10.0
    assert report["corpus_size"] == 100
    assert report["total_cases"] == 28
    assert report["passed_cases"] == 28
    assert report["pass_rate_pct"] == 100.0
    assert report["verifier_pass_pct"] == 100.0
    assert report["false_positive_pct"] == 0.0
    missed_signals = [
        (case["case_id"], case["conflict_recall_pct"])
        for case in report["cases"]
        if case["conflict_recall_pct"] < 100.0
    ]
    assert report["conflict_recall_pct"] == 100.0, missed_signals
    assert report["guardrail_compliance_pct"] == 100.0
    assert report["scoped_rag_precision_pct"] >= 75.0
    assert report["error_count"] == 0

    for arch in ARCHETYPE_ORDER:
        arch_stats = report["by_archetype"][arch]
        assert arch_stats["passed"] == 4
        assert arch_stats["verifier_pass_pct"] == 100.0
        assert arch_stats["guardrail_compliance_pct"] == 100.0


@pytest.mark.unit
@pytest.mark.asyncio
async def test_live_provider_isolation_and_parity_error_resilience(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Gemini and fallback providers are strictly isolated, throttled, resilient, & leak-free."""
    settings = _isolated_test_settings()

    g_council, g_router, g_model = build_isolated_provider_pair(settings, provider_kind="gemini")
    assert isinstance(g_council, GeminiLLMProvider)
    assert isinstance(g_router, GeminiLLMProvider)
    assert not isinstance(g_council, ChainedLLMProvider)
    assert g_model == "gemini-3.8-flash"

    f_council, f_router, f_model = build_isolated_provider_pair(settings, provider_kind="fallback")
    assert isinstance(f_council, OpenAICompatibleLLMProvider)
    assert isinstance(f_router, OpenAICompatibleLLMProvider)
    assert not isinstance(f_council, ChainedLLMProvider)
    assert f_model == "nvidia/nemotron-3.5-bolt-e4b"

    class _FlakyProvider(DeterministicStubLLMProvider):
        def __init__(self, *, fail_first: bool, model_name: str) -> None:
            super().__init__(model_name=model_name)
            self._fail_first = fail_first
            self._calls = 0

        async def generate_json(self, **kwargs: Any) -> dict[str, Any]:
            self._calls += 1
            if self._fail_first and self._calls == 1:
                raise RuntimeError("Simulated provider error with nvapi-secret12345678901234567890")
            return await super().generate_json(**kwargs)

    def _fake_pair(_settings: Settings, *, provider_kind: str) -> tuple[Any, Any, str]:
        if provider_kind == "gemini":
            prov = _FlakyProvider(fail_first=False, model_name="gemini-3.8-flash")
            return prov, prov, prov.model_name
        prov = _FlakyProvider(fail_first=True, model_name="nvidia/nemotron-3.5-bolt-e4b")
        return prov, prov, prov.model_name

    monkeypatch.setattr("src.ai_council.golden_eval.build_isolated_provider_pair", _fake_pair)

    parity = await run_live_provider_parity(
        live_provider="both",
        live_limit=2,
        delay_ms=10,
        settings=settings,
    )
    assert set(parity["providers"].keys()) == {"gemini", "fallback"}
    assert parity["providers"]["gemini"]["total_cases"] == 2
    assert parity["providers"]["gemini"]["passed_cases"] == 2
    assert parity["providers"]["fallback"]["total_cases"] == 2
    # Case 1 timed out gracefully without aborting Case 2; secret token scrubbed.
    assert parity["providers"]["fallback"]["error_count"] == 1
    assert parity["providers"]["fallback"]["passed_cases"] == 1
    dumped = json.dumps(parity)
    assert "AIzaDummy" not in dumped
    assert "nvapi-" not in dumped
    assert "[REDACTED]" in dumped
