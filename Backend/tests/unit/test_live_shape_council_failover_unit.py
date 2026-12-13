"""Synthetic end-to-end Council test: Gemini quota -> NVIDIA Lightning.

Mocks HTTP at the transport boundary (no network calls or real credentials)
while executing the real LangGraph, model chain, specialist and verifier code.
"""

from __future__ import annotations

import json
import logging
import uuid
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from src.ai_council.graph import NeuroSymbolicCouncilService
from src.core.config import Settings
from src.integrations.gemini_client import (
    DeterministicStubEmbeddingProvider,
    DeterministicStubLLMProvider,
    build_council_llm_provider,
    build_router_llm_provider,
)
from src.integrations.openai_compat_client import ChainedLLMProvider
from src.services.rag_service import HybridRAGService


class _DummySession:
    async def execute(self, *_args: Any, **_kwargs: Any) -> Any:
        return None


def _synthetic_fact_pack() -> dict[str, Any]:
    """Synthetic values for a routing test, NOT a verified person's chart."""
    return {
        "engine_version": "test-synthetic",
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


@pytest.mark.unit
@pytest.mark.asyncio
async def test_full_council_recovers_via_lightning_when_gemini_is_quota_exhausted(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify real agent routing, fanout, synthesis, verification and winning model."""
    settings = Settings(
        _env_file=None,
        env="test",
        database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/taravya_test",
        redis_url="redis://127.0.0.1:6379/1",
        jwt_secret_key="synthetic-test-key-not-for-any-real-deployment",
        gemini_api_key="gemini-test-private-secret",
        gemini_fallback_models=[],
        fallback_llm_base_url="https://integrate.api.nvidia.com/v1",
        fallback_llm_api_key=SecretStr("nvapi-test-private-secret"),
        fallback_llm_models=["nvidia/nemotron-3.5-lightning-30b-a3b"],
        llm_provider_order="gemini,fallback",
        llm_router_primary_attempt_timeout_seconds=1.0,
        llm_router_chain_timeout_seconds=3.0,
        llm_council_primary_attempt_timeout_seconds=1.0,
        llm_council_chain_timeout_seconds=3.0,
    )
    stub = DeterministicStubLLMProvider()
    provider_calls: list[tuple[str, str]] = []

    async def mock_provider(request: httpx.Request) -> httpx.Response:
        if request.url.host == "generativelanguage.googleapis.com":
            provider_calls.append(("gemini", "quota"))
            return httpx.Response(
                429,
                json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "Quota exhausted"}},
            )
        assert str(request.url) == "https://integrate.api.nvidia.com/v1/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == "nvidia/nemotron-3.5-lightning-30b-a3b"
        assert body["stream"] is False
        messages = body["messages"]
        system_prompt = messages[0]["content"]
        user_prompt = messages[1]["content"]
        provider_calls.append(("lightning", "json" if "response_format" in body else "text"))

        if "response_format" in body:
            output = await stub.generate_json(system_prompt=system_prompt, user_prompt=user_prompt)
            content = json.dumps(output)
        else:
            content = await stub.generate_text(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": content}}]},
        )

    async def empty_rules(_self: Any, *_args: Any, **_kwargs: Any) -> Any:
        return SimpleNamespace(hits=[])

    async def empty_cases(_self: Any, *_args: Any, **_kwargs: Any) -> list[Any]:
        return []

    monkeypatch.setattr(HybridRAGService, "search_rules", empty_rules)
    monkeypatch.setattr(HybridRAGService, "search_analog_case_studies", empty_cases)
    rag = HybridRAGService(embedding_provider=DeterministicStubEmbeddingProvider())

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock_provider)) as client:
        router = build_router_llm_provider(settings, http_client=client)
        judge = build_council_llm_provider(settings, http_client=client)
        assert isinstance(router, ChainedLLMProvider)
        assert isinstance(judge, ChainedLLMProvider)
        council = NeuroSymbolicCouncilService(
            session=_DummySession(),  # type: ignore[arg-type]
            llm_provider=judge,
            router_llm_provider=router,
            rag_service=rag,
            total_timeout_seconds=8.0,
        )

        with caplog.at_level(logging.INFO):
            result = await council.consult(
                profile_id=uuid.uuid4(),
                session_id=uuid.uuid4(),
                user_message="How might my Moon sign influence my career?",
                fact_pack=_synthetic_fact_pack(),
            )
            calls_after_career = len(provider_calls)
            direct_fact = await council.consult(
                profile_id=uuid.uuid4(),
                session_id=uuid.uuid4(),
                user_message="What is my Moon sign?",
                fact_pack=_synthetic_fact_pack(),
            )

    assert result.domain == "career"
    assert result.response_text.strip()
    assert result.specialist_summaries
    assert "passed" in result.verification_report
    assert result.model_name == "nvidia/nemotron-3.5-lightning-30b-a3b"
    assert any(p == "gemini" for p, _ in provider_calls)
    assert any(p == "lightning" and mode == "json" for p, mode in provider_calls)
    assert any(p == "lightning" and mode == "text" for p, mode in provider_calls)
    assert caplog.text.count("provider=fallback") >= 2
    assert "gemini-test-private-secret" not in caplog.text
    assert "nvapi-test-private-secret" not in caplog.text

    assert direct_fact.response_text == "Your Moon sign (Janma Rashi) is **Sagittarius**."
    assert direct_fact.model_name == "deterministic-fact-pack"
    assert direct_fact.verification_report["is_direct_fact"] is True
    assert len(provider_calls) == calls_after_career  # Zero provider calls for chart facts.
