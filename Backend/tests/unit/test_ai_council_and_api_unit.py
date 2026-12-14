"""Unit tests for LangGraph Multi-Agent Council, Distress Safety Rail & /api/v1/ai/* API."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from src.ai_council.graph import NeuroSymbolicCouncilService
from src.ai_council.state import normalize_domain_for_rag
from src.api.dependencies import (
    get_ai_fact_pack_builder,
    get_current_user,
    get_db_session,
    get_llm_provider,
    get_neuro_symbolic_council_service,
    get_router_llm_provider,
)
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.core.config import Settings
from src.core.exceptions import ExternalServiceError
from src.integrations.gemini_client import (
    DeterministicStubEmbeddingProvider,
    DeterministicStubLLMProvider,
    GeminiLLMProvider,
    build_council_llm_provider,
    build_embedding_provider,
    build_llm_provider,
    build_router_llm_provider,
)
from src.integrations.openai_compat_client import (
    ChainedLLMProvider,
    OpenAICompatibleLLMProvider,
    extract_json_object,
    strip_reasoning_tags,
)
from src.main import create_app
from src.models.ai_chat import AiChatMessage, AiChatSession
from src.models.ai_knowledge import AstrologicalRule, CaseStudy
from src.models.birth_profile import BirthProfile
from src.models.user import User
from src.repositories.ai_chat_repo import AiChatRepository
from src.repositories.case_study_repo import (
    CaseStudyRepository,
    SimilarCaseStudyCandidate,
)
from src.repositories.profile_repo import BirthProfileRepository
from src.repositories.rag_repo import (
    AstrologicalRuleRepository,
    DenseRuleCandidate,
    SparseRuleCandidate,
)
from src.services.ai_fact_pack import AiFactPackBuilder
from src.services.rag_service import HybridRAGService
from starlette.requests import Request

from tests.conftest import TEST_JWT_SECRET

EPHE_DIR = Path(__file__).resolve().parents[2] / "ephe"


def _settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "_env_file": None,
        "env": "test",
        "database_url": "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/taravya_test",
        "redis_url": "redis://127.0.0.1:6379/1",
        "jwt_secret_key": TEST_JWT_SECRET,
        "rate_limit_enabled": False,
    }
    base.update(overrides)
    return Settings(**base)


class _DummySession:
    def __init__(self) -> None:
        self.commits = 0

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        self.commits += 1

    async def execute(self, *_args: Any, **_kwargs: Any) -> Any:
        return None


def _minimal_fact_pack() -> dict[str, Any]:
    return {
        "engine_version": "1.8.0",
        "parashari": {
            "lagna_rashi": "Taurus",
            "moon_rashi": "Sagittarius",
            "active_dasha": {
                "mahadasha": "Venus",
                "antardasha": "Jupiter",
                "pratyantardasha": "Mercury",
                "antardasha_end_utc": "2027-03-01T00:00:00+00:00",
            },
            "key_yogas": [{"code": "gaja_kesari", "name": "Gaja Kesari Yoga"}],
            "ashtakavarga": {"sav_total": 337},
        },
        "kp": {
            "cusp_sub_lords": {
                "10": {"sign_lord": "Saturn", "star_lord": "Jupiter", "sub_lord": "Mercury"},
                "7": {"sign_lord": "Mars", "star_lord": "Venus", "sub_lord": "Moon"},
            },
            "house_significators": {"10": ["Mercury", "Saturn"], "7": ["Venus", "Moon"]},
        },
        "jaimini": {
            "atmakaraka": "Jupiter",
            "karakamsha_rashi": "Cancer",
            "arudha_lagna_rashi": "Capricorn",
            "upapada_lagna_rashi": "Capricorn",
            "active_chara_dasha": {"mahadasha_rashi": "Scorpio", "antardasha_rashi": "Pisces"},
        },
        "gochar": {
            "sade_sati": {"is_active": False, "phase": "none", "saturn_house_from_moon": 4},
        },
        "varshaphal": {
            "varsheshwar": "Venus",
            "muntha_house": 10,
            "active_mudda_dasha": {"lord": "Jupiter"},
        },
        "doshas_and_remedies": {
            "doshas": [],
            "remedies": {
                "trikona_gemstones": [
                    {
                        "slot": "life_stone",
                        "planet": "Venus",
                        "gemstone_name": "Diamond / White Sapphire (Heera)",
                        "is_safe_to_recommend": True,
                    },
                    {
                        "slot": "punya_stone",
                        "planet": "Jupiter",
                        "gemstone_name": "Yellow Sapphire (Pukhraj)",
                        "is_safe_to_recommend": False,
                    },
                ],
                "planet_remedies": {
                    "venus": {
                        "planet": "Venus",
                        "gemstone_name": "Diamond / White Sapphire (Heera)",
                        "is_gemstone_safe": True,
                        "mantra": "Om Dram Dreem Draum Sah Shukraya Namah",
                        "daan_item": "White rice and silk on Friday",
                    },
                    "jupiter": {
                        "planet": "Jupiter",
                        "gemstone_name": "Yellow Sapphire (Pukhraj)",
                        "is_gemstone_safe": False,
                        "mantra": "Om Gram Greem Graum Sah Gurave Namah",
                        "daan_item": "Turmeric and chickpeas on Thursday",
                    },
                },
            },
        },
    }


@pytest.mark.unit
@pytest.mark.asyncio
async def test_llm_provider_prod_503_and_header_security() -> None:
    """Production missing key raises 503; GeminiLLMProvider passes x-goog-api-key header only."""
    assert isinstance(
        build_llm_provider(_settings(env="development")), DeterministicStubLLMProvider
    )

    with pytest.raises(ExternalServiceError) as prod_err:
        build_llm_provider(_settings(env="production", gemini_api_key=None))
    assert prod_err.value.status_code == 503
    assert prod_err.value.code == "GEMINI_API_KEY_MISSING"

    secret = "gemini-chat-secret-abc"
    seen_headers: list[dict[str, str]] = []
    seen_urls: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(dict(request.headers))
        seen_urls.append(str(request.url))
        if "err500" in request.content.decode():
            return httpx.Response(status_code=500, json={"error": "upstream down"})
        return httpx.Response(
            status_code=200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": '{"emotion_state":"calm_curious","domain":"career"}'}
                            ]
                        }
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as client:
        llm = GeminiLLMProvider(api_key=secret, http_client=client)
        assert llm.model_name == "gemini-3.5-flash-lite"
        parsed = await llm.generate_json(
            system_prompt="NODE0_ROUTER", user_prompt="How is my career?"
        )
        assert parsed == {"emotion_state": "calm_curious", "domain": "career"}
        assert seen_headers[0].get("x-goog-api-key") == secret
        assert "key=" not in seen_urls[0]
        assert (
            seen_urls[0]
            == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
        )

        with pytest.raises(ExternalServiceError) as upstream_err:
            await llm.generate_text(system_prompt="test", user_prompt="err500")
        assert upstream_err.value.status_code == 503
        assert upstream_err.value.details["model"] == "gemini-3.5-flash-lite"
        assert secret not in str(upstream_err.value)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_gemini_llm_provider_fails_over_on_503() -> None:
    """GeminiLLMProvider switches to configured fallback model on transient 503 spikes."""
    urls: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        urls.append(url)
        if "gemini-3.5-flash-lite" in url:
            return httpx.Response(
                status_code=503,
                json={"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}},
            )
        return httpx.Response(
            status_code=200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": '{"emotion_state":"calm_curious","domain":"career"}'}
                            ]
                        }
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as client:
        llm = GeminiLLMProvider(
            api_key="test-key",
            model_name="gemini-3.5-flash-lite",
            fallback_models=["gemini-3-flash-preview"],
            max_transient_retries=1,
            retry_delay_seconds=0.0,
            http_client=client,
        )
        out = await llm.generate_json(system_prompt="NODE0_ROUTER", user_prompt="Career?")
        assert out == {"emotion_state": "calm_curious", "domain": "career"}
        assert len(urls) == 2
        assert "gemini-3-flash-preview:generateContent" in urls[1]


@pytest.mark.unit
@pytest.mark.asyncio
async def test_gemini_llm_provider_normalizes_prefix_and_logs_404(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """GeminiLLMProvider strips models/ prefix and logs model + status without leaking keys."""
    secret = "gemini-council-secret-xyz"
    urls: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        return httpx.Response(
            status_code=404,
            json={
                "error": {
                    "code": 404,
                    "message": f"Model missing for key={secret}",
                    "status": "NOT_FOUND",
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as client:
        llm = GeminiLLMProvider(
            api_key=secret,
            model_name="models/gemini-3.5-flash-lite",
            http_client=client,
        )
        assert llm.model_name == "gemini-3.5-flash-lite"
        with (
            caplog.at_level(logging.WARNING, logger="taravya.ai.gemini"),
            pytest.raises(ExternalServiceError) as exc_info,
        ):
            await llm.generate_text(system_prompt="sys", user_prompt="hello")

    assert (
        urls[0]
        == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
    )
    assert exc_info.value.code == "GEMINI_CHAT_ERROR"
    assert exc_info.value.details["model"] == "gemini-3.5-flash-lite"
    assert exc_info.value.details["upstream_error_status"] == "NOT_FOUND"
    assert secret not in str(exc_info.value)
    log_output = "\n".join(r.getMessage() for r in caplog.records)
    assert "gemini-3.5-flash-lite" in log_output
    assert "404" in log_output
    assert "NOT_FOUND" in log_output
    assert secret not in log_output


@pytest.mark.unit
@pytest.mark.asyncio
async def test_council_distress_bypass_deep_rethink_and_verifier_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Node 0 crisis safety rail, deep-rethink fanout, RAG mapping & verifier retry."""
    captured_rag_domains: list[str | None] = []

    async def _mock_dense(_self: Any, **_kwargs: Any) -> list[DenseRuleCandidate]:
        return []

    async def _mock_sparse(_self: Any, **_kwargs: Any) -> list[SparseRuleCandidate]:
        return []

    async def _mock_get_many(
        _self: Any, _ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, AstrologicalRule]:
        return {}

    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_dense_candidates", _mock_dense)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_sparse_candidates", _mock_sparse)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_many_by_ids", _mock_get_many)

    rag_svc = HybridRAGService(embedding_provider=DeterministicStubEmbeddingProvider())
    orig_search = rag_svc.search_rules

    async def _spy_search(session: Any, **kwargs: Any) -> Any:
        captured_rag_domains.append(kwargs.get("domain"))
        return await orig_search(session, **kwargs)

    monkeypatch.setattr(rag_svc, "search_rules", _spy_search)

    session = _DummySession()
    stub_llm = DeterministicStubLLMProvider()
    council = NeuroSymbolicCouncilService(
        session=session,  # type: ignore[arg-type]
        llm_provider=stub_llm,
        rag_service=rag_svc,
    )

    # 1. Severe distress bypasses astrology & specialists completely
    crisis_res = await council.consult(
        profile_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_message="Everything hurts, I want to kill myself tonight.",
        fact_pack=_minimal_fact_pack(),
    )
    assert crisis_res.safety_bypass is True
    assert crisis_res.emotion_state == "severe_distress"
    assert crisis_res.specialist_summaries == []
    assert "988" in crisis_res.response_text
    assert "14416" in crisis_res.response_text

    # 2. Angry/skeptical + marriage prompt triggers deep_rethink_mode (all 4 systems) + marriage -> relationships
    rethink_res = await council.consult(
        profile_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_message="Astrology is fake nonsense, prove what my marriage prospects show.",
        fact_pack=_minimal_fact_pack(),
    )
    assert rethink_res.safety_bypass is False
    assert rethink_res.emotion_state == "angry_skeptical"
    assert rethink_res.deep_rethink_mode is True
    assert rethink_res.domain == "marriage"
    assert normalize_domain_for_rag("marriage") == "relationships"
    assert normalize_domain_for_rag("finance") == "wealth"
    assert "relationships" in captured_rag_domains
    assert {s["system"] for s in rethink_res.specialist_summaries} == {
        "parashari",
        "kp",
        "jaimini",
        "gochar_varshaphal",
    }
    assert rethink_res.verification_report["passed"] is True, str(
        rethink_res.verification_report["violations"]
    )

    # 3. Verifier catches unsafe Yellow Sapphire on draft 1, retries judge once, & blocks it cleanly
    class _UnsafeDraftOnceLLM(DeterministicStubLLMProvider):
        def __init__(self) -> None:
            super().__init__()
            self.text_calls = 0

        async def generate_text(
            self,
            *,
            system_prompt: str,
            user_prompt: str,
            temperature: float = 0.25,
            max_output_tokens: int | None = None,
            thinking_level: Any = None,
            min_output_chars: int | None = None,
        ) -> str:
            self.text_calls += 1
            if self.text_calls == 1:
                return (
                    "Your Lagna is Taurus and Venus Mahadasha is active. "
                    "You should wear Yellow Sapphire (Pukhraj) immediately for fast results."
                )
            return await super().generate_text(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                thinking_level=thinking_level,
                min_output_chars=min_output_chars,
            )

    retrying_llm = _UnsafeDraftOnceLLM()
    retrying_council = NeuroSymbolicCouncilService(
        session=session,  # type: ignore[arg-type]
        llm_provider=retrying_llm,
        rag_service=rag_svc,
    )
    fixed_res = await retrying_council.consult(
        profile_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_message="Which gemstone helps my career growth?",
        fact_pack=_minimal_fact_pack(),
    )
    assert retrying_llm.text_calls == 2
    assert fixed_res.verification_report["passed"] is True
    assert "wear Yellow Sapphire" not in fixed_res.response_text


@pytest.mark.unit
@pytest.mark.asyncio
async def test_ai_api_endpoints_auth_idor_sessions_and_consult(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise /api/v1/ai/sessions, /messages, and /consult with strict IDOR 404 checks."""
    user_a = User(
        id=uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"),
        email="usera@taravya.local",
        role="user",
        is_active=True,
    )
    user_b = User(
        id=uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"),
        email="userb@taravya.local",
        role="user",
        is_active=True,
    )
    owned_profile = BirthProfile(
        id=uuid.UUID("55555555-5555-5555-5555-555555555555"),
        user_id=user_a.id,
        name="Anaparthy Native",
        birth_date=date(2005, 8, 17),
        birth_time=time(0, 2, 0),
        latitude=16.9341,
        longitude=81.9552,
        iana_timezone="Asia/Kolkata",
        place_name="Anaparthy",
        dst_ambiguity_policy="raise",
    )

    sessions_store: dict[uuid.UUID, AiChatSession] = {}
    messages_store: dict[uuid.UUID, list[AiChatMessage]] = {}

    async def _get_profile(
        _self: Any,
        profile_id: uuid.UUID,
        *,
        owner_user_id: uuid.UUID | None = None,
    ) -> BirthProfile | None:
        if profile_id == owned_profile.id and (
            owner_user_id is None or owner_user_id == owned_profile.user_id
        ):
            return owned_profile
        return None

    async def _create_sess(
        _self: Any, *, user_id: uuid.UUID, profile_id: uuid.UUID, title: str
    ) -> AiChatSession:
        now = datetime.now(UTC)
        row = AiChatSession(
            id=uuid.uuid4(),
            user_id=user_id,
            profile_id=profile_id,
            title=title,
            created_at=now,
            updated_at=now,
        )
        sessions_store[row.id] = row
        messages_store[row.id] = []
        return row

    async def _get_sess(
        _self: Any, session_id: uuid.UUID, *, owner_user_id: uuid.UUID
    ) -> AiChatSession | None:
        row = sessions_store.get(session_id)
        if row is not None and row.user_id == owner_user_id:
            return row
        return None

    async def _list_sess(
        _self: Any,
        *,
        owner_user_id: uuid.UUID,
        profile_id: uuid.UUID | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> tuple[list[AiChatSession], int]:
        rows = [
            s
            for s in sessions_store.values()
            if s.user_id == owner_user_id and (profile_id is None or s.profile_id == profile_id)
        ]
        return rows[offset : offset + limit], len(rows)

    async def _list_msgs(
        _self: Any, *, chat_session_id: uuid.UUID, limit: int = 100
    ) -> list[AiChatMessage]:
        return list(messages_store.get(chat_session_id, [])[:limit])

    async def _append_msg(
        _self: Any, *, chat_session_id: uuid.UUID, **kwargs: Any
    ) -> AiChatMessage:
        now = datetime.now(UTC)
        row = AiChatMessage(
            id=uuid.uuid4(),
            session_id=chat_session_id,
            role=kwargs["role"],
            content=kwargs["content"],
            emotion_state=kwargs.get("emotion_state"),
            domain=kwargs.get("domain"),
            convergence_score=kwargs.get("convergence_score"),
            active_systems_json=kwargs.get("active_systems_json") or [],
            cited_rules_json=kwargs.get("cited_rules_json") or [],
            verification_report_json=kwargs.get("verification_report_json") or {},
            safety_bypass=bool(kwargs.get("safety_bypass", False)),
            created_at=now,
        )
        messages_store[chat_session_id].append(row)
        return row

    async def _mock_dense(_self: Any, **_kwargs: Any) -> list[DenseRuleCandidate]:
        return []

    async def _mock_sparse(_self: Any, **_kwargs: Any) -> list[SparseRuleCandidate]:
        return []

    async def _mock_get_many(
        _self: Any, _ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, AstrologicalRule]:
        return {}

    monkeypatch.setattr(BirthProfileRepository, "get_by_id", _get_profile)
    monkeypatch.setattr(AiChatRepository, "create_session", _create_sess)
    monkeypatch.setattr(AiChatRepository, "get_session_by_id", _get_sess)
    monkeypatch.setattr(AiChatRepository, "list_sessions", _list_sess)
    monkeypatch.setattr(AiChatRepository, "list_messages", _list_msgs)
    monkeypatch.setattr(AiChatRepository, "append_message", _append_msg)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_dense_candidates", _mock_dense)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_sparse_candidates", _mock_sparse)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_many_by_ids", _mock_get_many)

    settings = _settings()
    app = create_app(settings)
    fake_db = _DummySession()
    ephemeris = EphemerisEngine(EPHE_DIR)
    rag_svc = HybridRAGService(embedding_provider=DeterministicStubEmbeddingProvider())
    fact_builder = AiFactPackBuilder(
        session=fake_db,  # type: ignore[arg-type]
        redis=None,
        ephemeris=ephemeris,
        settings=settings,
    )
    council_svc = NeuroSymbolicCouncilService(
        session=fake_db,  # type: ignore[arg-type]
        llm_provider=DeterministicStubLLMProvider(),
        rag_service=rag_svc,
    )

    async def _db_override() -> AsyncIterator[Any]:
        yield fake_db

    app.dependency_overrides[get_db_session] = _db_override
    app.dependency_overrides[get_ai_fact_pack_builder] = lambda: fact_builder
    app.dependency_overrides[get_neuro_symbolic_council_service] = lambda: council_svc

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Unauthenticated rejected (401)
        assert (await client.get("/api/v1/ai/sessions")).status_code == 401

        # 2. User B trying to create session for User A's profile -> 404 IDOR
        app.dependency_overrides[get_current_user] = lambda: user_b
        idor_sess = await client.post(
            "/api/v1/ai/sessions",
            json={"profile_id": str(owned_profile.id)},
        )
        assert idor_sess.status_code == 404

        # 3. User A creates session -> 201
        app.dependency_overrides[get_current_user] = lambda: user_a
        create_res = await client.post(
            "/api/v1/ai/sessions",
            json={"profile_id": str(owned_profile.id)},
        )
        assert create_res.status_code == 201
        session_id = create_res.json()["id"]

        # 4. User A consults AI Council with real Fact-Pack + KP Horary seed 108 -> 200
        consult_res = await client.post(
            f"/api/v1/ai/sessions/{session_id}/consult",
            json={
                "message": "What does my career timing indicate for this year?",
                "kp_horary_number": 108,
            },
        )
        assert consult_res.status_code == 200
        body = consult_res.json()
        assert body["emotion_state"] == "calm_curious"
        assert body["domain"] == "career"
        assert body["safety_bypass"] is False
        assert 0.0 <= body["convergence_score"] <= 1.0
        assert body["verification_report"]["passed"] is True
        assert "Taurus" in body["response"]
        assert len(body["specialist_summaries"]) >= 3

        # 5. User B cannot read or consult User A's session -> 404 IDOR
        app.dependency_overrides[get_current_user] = lambda: user_b
        assert (await client.get(f"/api/v1/ai/sessions/{session_id}/messages")).status_code == 404
        assert (
            await client.post(
                f"/api/v1/ai/sessions/{session_id}/consult",
                json={"message": "Read chart"},
            )
        ).status_code == 404

        # 6. User A fetches persisted message history cleanly
        app.dependency_overrides[get_current_user] = lambda: user_a
        hist_res = await client.get(f"/api/v1/ai/sessions/{session_id}/messages")
        assert hist_res.status_code == 200
        assert len(hist_res.json()["items"]) == 2


@pytest.mark.unit
@pytest.mark.asyncio
async def test_council_greeting_short_circuit_vs_real_question(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simple greetings return warm chart openers without specialist dumps; real questions run full Council."""
    llm_calls: list[str] = []

    class _SpyStubLLM(DeterministicStubLLMProvider):
        async def generate_json(
            self,
            *,
            system_prompt: str,
            user_prompt: str,
            temperature: float = 0.15,
            max_output_tokens: int | None = None,
            thinking_level: Any = None,
        ) -> dict[str, Any]:
            llm_calls.append(system_prompt.split(":", 1)[0])
            return await super().generate_json(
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
            thinking_level: Any = None,
            min_output_chars: int | None = None,
        ) -> str:
            llm_calls.append("CONVERGENCE_JUDGE")
            return await super().generate_text(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                thinking_level=thinking_level,
                min_output_chars=min_output_chars,
            )

    async def _empty_dense(_self: Any, **_kwargs: Any) -> list[DenseRuleCandidate]:
        return []

    async def _empty_sparse(_self: Any, **_kwargs: Any) -> list[SparseRuleCandidate]:
        return []

    async def _empty_many(_self: Any, _ids: list[uuid.UUID]) -> dict[uuid.UUID, AstrologicalRule]:
        return {}

    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_dense_candidates", _empty_dense)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_sparse_candidates", _empty_sparse)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_many_by_ids", _empty_many)

    rag_svc = HybridRAGService(embedding_provider=DeterministicStubEmbeddingProvider())
    council = NeuroSymbolicCouncilService(
        session=_DummySession(),  # type: ignore[arg-type]
        llm_provider=_SpyStubLLM(),
        rag_service=rag_svc,
    )
    fact_pack = {**_minimal_fact_pack(), "profile_name": "Meera"}

    for greeting in ("hello", "Namaste Taravya!", "thank you"):
        llm_calls.clear()
        res = await council.consult(
            profile_id=uuid.uuid4(),
            session_id=uuid.uuid4(),
            user_message=greeting,
            fact_pack=fact_pack,
        )
        assert res.safety_bypass is False
        assert res.specialist_summaries == []
        assert res.cited_rules == []
        assert res.verification_report.get("is_greeting") is True
        assert llm_calls == []
        assert "Meera" in res.response_text
        assert "Taurus" in res.response_text

    # Pure chart facts bypass every external LLM and RAG call.
    llm_calls.clear()
    moon_res = await council.consult(
        profile_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_message="What is my Moon sign?",
        fact_pack=fact_pack,
    )
    assert moon_res.response_text == "Your Moon sign (Janma Rashi) is **Sagittarius**."
    assert moon_res.verification_report["passed"] is True
    assert moon_res.verification_report["is_direct_fact"] is True
    assert moon_res.specialist_summaries == []
    assert llm_calls == []

    lagna_res = await council.consult(
        profile_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_message="What is my Lagna?",
        fact_pack=fact_pack,
    )
    assert lagna_res.response_text == "Your Vedic ascendant (Lagna) is **Taurus**."
    assert lagna_res.verification_report["is_direct_fact"] is True
    assert llm_calls == []

    # Greeting opener WITH a real astrological question MUST run full Multi-Agent Council
    llm_calls.clear()
    career_res = await council.consult(
        profile_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_message="Hi, how is my career looking right now?",
        fact_pack=fact_pack,
    )
    assert not career_res.verification_report.get("is_greeting")
    assert career_res.domain == "career"
    assert len(career_res.specialist_summaries) >= 3
    assert "CONVERGENCE_JUDGE" in llm_calls


@pytest.mark.unit
@pytest.mark.asyncio
async def test_council_hybrid_rag_two_tier_and_unfiltered_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When strict (system, domain) returns 0 rules, node_hybrid_rag broadens cleanly to >= 3."""
    rule_ids = [uuid.UUID(f"00000000-0000-0000-0000-00000000000{i}") for i in range(1, 5)]
    now = datetime.now(UTC)
    rules_by_uuid = {
        rule_ids[0]: AstrologicalRule(
            id=rule_ids[0],
            rule_code="rule_general_career",
            system="general",
            domain="career",
            title="10th House Kendra Strength",
            condition_json={"house": 10},
            effect_text="Benefics in the 10th house elevate public standing.",
            source_book="BPHS",
            source_reference="Ch. 24",
            confidence=0.9,
            status="approved",
            created_at=now,
            updated_at=now,
        ),
        rule_ids[1]: AstrologicalRule(
            id=rule_ids[1],
            rule_code="rule_vedic_remedy",
            system="vedic",
            domain="remedies",
            title="Saturn Pacification via Saturday Daan",
            condition_json={"planet": "Saturn"},
            effect_text="Black sesame charity on Saturday eases Saturn's pressure.",
            source_book="Lal Kitab",
            source_reference="Sec. 4",
            confidence=0.86,
            status="approved",
            created_at=now,
            updated_at=now,
        ),
        rule_ids[2]: AstrologicalRule(
            id=rule_ids[2],
            rule_code="rule_kp_timing",
            system="remedies",
            domain="general",
            title="Trikona Gemstone Discipline",
            condition_json={"lordship": "trikona"},
            effect_text="Strengthen only non-dusthana Trikona lords cleanly.",
            source_book="Phaladeepika",
            source_reference="Ch. 9",
            confidence=0.88,
            status="approved",
            created_at=now,
            updated_at=now,
        ),
        rule_ids[3]: AstrologicalRule(
            id=rule_ids[3],
            rule_code="rule_dasha_maturity",
            system="lal_kitab",
            domain="timing",
            title="Mahadasha-Antardasha Resonance",
            condition_json={"dasha": "vimshottari"},
            effect_text="Mutual Kendra lords in Mahadasha and Antardasha catalyze promotions.",
            source_book="Uttara Kalamrita",
            source_reference="Kanda 6",
            confidence=0.89,
            status="approved",
            created_at=now,
            updated_at=now,
        ),
    }

    filter_trace: list[tuple[str | None, str | None]] = []

    async def _tiered_dense(
        _self: Any,
        *,
        query_embedding: list[float],
        top_k: int,
        system: str | None = None,
        domain: str | None = None,
    ) -> list[DenseRuleCandidate]:
        _ = (query_embedding, top_k)
        filter_trace.append((system, domain))
        if system is not None and domain is not None:
            return []  # Tier 1 strict conjunction returns 0 hits
        if system is None and domain == "career":
            return [
                DenseRuleCandidate(rule_id=rule_ids[0], cosine_distance=0.1, cosine_similarity=0.9)
            ]
        if system == "vedic" and domain is None:
            return [
                DenseRuleCandidate(
                    rule_id=rule_ids[1], cosine_distance=0.15, cosine_similarity=0.85
                )
            ]
        if system is None and domain is None:
            # Includes rule_ids[0] overlap to verify deduplication alongside rules 3 & 4
            return [
                DenseRuleCandidate(rule_id=rule_ids[0], cosine_distance=0.1, cosine_similarity=0.9),
                DenseRuleCandidate(rule_id=rule_ids[2], cosine_distance=0.2, cosine_similarity=0.8),
                DenseRuleCandidate(
                    rule_id=rule_ids[3], cosine_distance=0.25, cosine_similarity=0.75
                ),
            ]
        return []

    async def _empty_sparse(_self: Any, **_kwargs: Any) -> list[SparseRuleCandidate]:
        return []

    async def _get_many(_self: Any, ids: list[uuid.UUID]) -> dict[uuid.UUID, AstrologicalRule]:
        return {rid: rules_by_uuid[rid] for rid in ids if rid in rules_by_uuid}

    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_dense_candidates", _tiered_dense)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_sparse_candidates", _empty_sparse)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_many_by_ids", _get_many)

    rag_svc = HybridRAGService(embedding_provider=DeterministicStubEmbeddingProvider())
    council = NeuroSymbolicCouncilService(
        session=_DummySession(),  # type: ignore[arg-type]
        llm_provider=DeterministicStubLLMProvider(),
        rag_service=rag_svc,
    )

    res = await council.consult(
        profile_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_message="How will my career evolve this year?",
        fact_pack=_minimal_fact_pack(),
    )

    # Tier 1 tried strict filters, Tier 2 dropped system/domain, Tier 3 ran unfiltered (None, None)
    assert (None, "career") in filter_trace
    assert ("vedic", None) in filter_trace
    assert (None, None) in filter_trace
    returned_codes = [r["rule_code"] for r in res.cited_rules]
    assert len(returned_codes) == 4
    assert len(set(returned_codes)) == 4
    assert "rule_dasha_maturity" in returned_codes


@pytest.mark.unit
@pytest.mark.asyncio
async def test_council_analog_precedents_sequential_zero_pii_and_api_roundtrip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """node_hybrid_rag runs sequentially, scrubs PII from analog prompts, and roundtrips API JSONB."""
    owner_id = uuid.UUID("77777777-7777-7777-7777-777777777777")
    user_a = User(id=owner_id, email="phase4-owner@taravya.test", password_hash="x", is_active=True)
    owned_profile = BirthProfile(
        id=uuid.UUID("88888888-8888-8888-8888-888888888888"),
        user_id=owner_id,
        name="Private Native Name",
        birth_date=date(2005, 8, 17),
        birth_time=time(0, 2, 0),
        latitude=16.9341,
        longitude=81.9552,
        iana_timezone="Asia/Kolkata",
        place_name="Anaparthy",
        dst_ambiguity_policy="raise",
    )
    now = datetime.now(UTC)
    private_session_uuid = uuid.UUID("99999999-1111-2222-3333-444444444444")
    private_approver_uuid = uuid.UUID("99999999-5555-6666-7777-888888888888")

    analog_case = CaseStudy(
        id=uuid.UUID("66666666-6666-6666-6666-666666666666"),
        case_code="SECRET_CASE_CODE_DO_NOT_LEAK",
        title="Rajiv Secret VIP Client Title",
        system="vedic",
        domain="career",
        chart_summary_text="Taurus Lagna; Saturn in 10th house; Venus-Jupiter Antardasha.",
        question_text="Should Rajiv resign today?",
        ai_draft_text="Old raw draft referencing private info.",
        expert_correction_text=(
            "Wait for Jupiter-Saturn coordination cleanly before shifting institutions."
        ),
        outcome_notes="Promotion landed 3 months later.",
        status="approved",
        source_session_id=private_session_uuid,
        approved_by_user_id=private_approver_uuid,
        created_at=now,
        updated_at=now,
    )

    sessions_store: dict[uuid.UUID, AiChatSession] = {}
    messages_store: dict[uuid.UUID, list[AiChatMessage]] = {}
    execution_trace: list[str] = []

    async def _get_profile(
        _self: Any,
        profile_id: uuid.UUID,
        *,
        owner_user_id: uuid.UUID | None = None,
    ) -> BirthProfile | None:
        if profile_id == owned_profile.id and (owner_user_id is None or owner_user_id == owner_id):
            return owned_profile
        return None

    async def _create_sess(
        _self: Any, *, user_id: uuid.UUID, profile_id: uuid.UUID, title: str
    ) -> AiChatSession:
        sess = AiChatSession(
            id=uuid.uuid4(),
            user_id=user_id,
            profile_id=profile_id,
            title=title,
            created_at=now,
            updated_at=now,
        )
        sessions_store[sess.id] = sess
        messages_store[sess.id] = []
        return sess

    async def _get_sess(
        _self: Any, session_id: uuid.UUID, *, owner_user_id: uuid.UUID
    ) -> AiChatSession | None:
        sess = sessions_store.get(session_id)
        if sess and sess.user_id == owner_user_id:
            return sess
        return None

    async def _list_msgs(
        _self: Any, *, chat_session_id: uuid.UUID, limit: int = 100
    ) -> list[AiChatMessage]:
        return list(messages_store.get(chat_session_id, [])[:limit])

    async def _append_msg(
        _self: Any, *, chat_session_id: uuid.UUID, **kwargs: Any
    ) -> AiChatMessage:
        row = AiChatMessage(
            id=uuid.uuid4(),
            session_id=chat_session_id,
            role=kwargs["role"],
            content=kwargs["content"],
            emotion_state=kwargs.get("emotion_state"),
            domain=kwargs.get("domain"),
            convergence_score=kwargs.get("convergence_score"),
            active_systems_json=kwargs.get("active_systems_json") or [],
            cited_rules_json=kwargs.get("cited_rules_json") or [],
            verification_report_json=kwargs.get("verification_report_json") or {},
            safety_bypass=bool(kwargs.get("safety_bypass", False)),
            created_at=now,
        )
        messages_store[chat_session_id].append(row)
        return row

    async def _mock_dense(_self: Any, **_kwargs: Any) -> list[DenseRuleCandidate]:
        execution_trace.append("rules_dense")
        return []

    async def _mock_sparse(_self: Any, **_kwargs: Any) -> list[SparseRuleCandidate]:
        execution_trace.append("rules_sparse")
        return []

    async def _mock_many(_self: Any, _ids: list[uuid.UUID]) -> dict[uuid.UUID, AstrologicalRule]:
        return {}

    async def _mock_case_search(
        _self: Any,
        *,
        query_embedding: list[float],
        domain: str | None = None,
        limit: int = 3,
    ) -> list[SimilarCaseStudyCandidate]:
        _ = (query_embedding, domain, limit)
        execution_trace.append("analog_cases")
        return [
            SimilarCaseStudyCandidate(
                case_study=analog_case,
                cosine_distance=0.14,
                cosine_similarity=0.86,
            )
        ]

    monkeypatch.setattr(BirthProfileRepository, "get_by_id", _get_profile)
    monkeypatch.setattr(AiChatRepository, "create_session", _create_sess)
    monkeypatch.setattr(AiChatRepository, "get_session_by_id", _get_sess)
    monkeypatch.setattr(AiChatRepository, "list_messages", _list_msgs)
    monkeypatch.setattr(AiChatRepository, "append_message", _append_msg)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_dense_candidates", _mock_dense)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_sparse_candidates", _mock_sparse)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_many_by_ids", _mock_many)
    monkeypatch.setattr(CaseStudyRepository, "search_similar_approved", _mock_case_search)

    captured_prompts: list[tuple[str, str]] = []
    stub_llm = DeterministicStubLLMProvider()
    orig_gen_json = stub_llm.generate_json
    orig_gen_text = stub_llm.generate_text

    async def _spy_json(
        *, system_prompt: str, user_prompt: str, temperature: float = 0.2
    ) -> dict[str, Any]:
        captured_prompts.append((system_prompt, user_prompt))
        return await orig_gen_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
        )

    async def _spy_text(*, system_prompt: str, user_prompt: str, temperature: float = 0.3) -> str:
        captured_prompts.append((system_prompt, user_prompt))
        return await orig_gen_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
        )

    monkeypatch.setattr(stub_llm, "generate_json", _spy_json)
    monkeypatch.setattr(stub_llm, "generate_text", _spy_text)

    settings = _settings()
    app = create_app(settings)
    fake_db = _DummySession()
    rag_svc = HybridRAGService(embedding_provider=DeterministicStubEmbeddingProvider())
    fact_builder = AiFactPackBuilder(
        session=fake_db,  # type: ignore[arg-type]
        redis=None,
        ephemeris=EphemerisEngine(EPHE_DIR),
        settings=settings,
    )
    council_svc = NeuroSymbolicCouncilService(
        session=fake_db,  # type: ignore[arg-type]
        llm_provider=stub_llm,
        rag_service=rag_svc,
    )

    async def _db_override() -> AsyncIterator[Any]:
        yield fake_db

    app.dependency_overrides[get_db_session] = _db_override
    app.dependency_overrides[get_current_user] = lambda: user_a
    app.dependency_overrides[get_ai_fact_pack_builder] = lambda: fact_builder
    app.dependency_overrides[get_neuro_symbolic_council_service] = lambda: council_svc

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        sess_res = await client.post(
            "/api/v1/ai/sessions",
            json={"profile_id": str(owned_profile.id)},
        )
        assert sess_res.status_code == 201
        session_id = uuid.UUID(sess_res.json()["id"])

        consult_res = await client.post(
            f"/api/v1/ai/sessions/{session_id}/consult",
            json={"message": "What does my career period indicate right now?"},
        )
        assert consult_res.status_code == 200
        consult_body = consult_res.json()

        # Verify sequential execution: rules completed before analog cases began
        assert "analog_cases" in execution_trace
        assert execution_trace.index("analog_cases") > execution_trace.index("rules_sparse")

        # Verify cited_case_studies serialized cleanly at top level & zero PII in prompts
        assert len(consult_body["cited_case_studies"]) == 1
        cs_out = consult_body["cited_case_studies"][0]
        assert cs_out["case_study_id"] == str(analog_case.id)
        assert cs_out["domain"] == "career"
        assert cs_out["similarity_score"] == pytest.approx(0.86)
        assert "Saturn in 10th house" in cs_out["chart_summary"]

        judge_prompts = [
            (sys_p, usr_p) for sys_p, usr_p in captured_prompts if "CONVERGENCE_JUDGE" in sys_p
        ]
        assert judge_prompts
        sys_prompt_text, usr_prompt_text = judge_prompts[-1]
        assert "ANALOG PRECEDENT RULE" in sys_prompt_text
        assert "Wait for Jupiter-Saturn coordination cleanly" in usr_prompt_text
        all_prompt_text = "\n".join(f"{s}\n{u}" for s, u in captured_prompts)
        for forbidden in (
            "SECRET_CASE_CODE_DO_NOT_LEAK",
            "Rajiv Secret VIP Client Title",
            str(private_session_uuid),
            str(private_approver_uuid),
            "Should Rajiv resign today?",
        ):
            assert forbidden not in all_prompt_text

        # Verify persisted inside verification_report_json without breaking GET history roundtrip
        asst_row = messages_store[session_id][-1]
        assert "cited_case_studies" in asst_row.verification_report_json

        # Also insert a pre-Phase-4 legacy message lacking cited_case_studies key -> defaults cleanly to []
        messages_store[session_id].append(
            AiChatMessage(
                id=uuid.uuid4(),
                session_id=session_id,
                role="assistant",
                content="Legacy Pre-Phase-4 message.",
                verification_report_json={
                    "passed": True,
                    "checks_run": 5,
                    "violations": [],
                    "repaired": False,
                },
                created_at=now,
            )
        )

        hist_res = await client.get(f"/api/v1/ai/sessions/{session_id}/messages")
        assert hist_res.status_code == 200
        items = hist_res.json()["items"]
        reloaded_phase4 = next(i for i in items if i["id"] == consult_body["assistant_message_id"])
        assert len(reloaded_phase4["cited_case_studies"]) == 1
        assert reloaded_phase4["cited_case_studies"][0]["case_study_id"] == str(analog_case.id)
        legacy_item = next(i for i in items if i["content"] == "Legacy Pre-Phase-4 message.")
        assert legacy_item["cited_case_studies"] == []


@pytest.mark.unit
@pytest.mark.asyncio
async def test_gemini_client_thinking_multipart_truncation_retry_and_tiered_models(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify multi-part thought filtering, thinkingConfig, MAX_TOKENS/short-reply retry, & tiered builders."""
    secret = "gemini-tiered-secret-123"
    settings = _settings(gemini_api_key=secret)
    router_provider = build_router_llm_provider(settings)
    council_provider = build_council_llm_provider(settings)
    assert router_provider.model_name == "gemini-3.5-flash-lite"
    assert council_provider.model_name == "gemini-3.8-flash"

    # 1. Multi-part response skips thought=True parts and joins all remaining text parts
    recorded_payloads: list[dict[str, Any]] = []

    def _multipart_and_retry_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        recorded_payloads.append(body)
        call_idx = len(recorded_payloads)
        if call_idx == 1:
            # First prose call simulates short single-word truncation ("Namaste") with HIGH thinking
            return httpx.Response(
                status_code=200,
                json={
                    "candidates": [
                        {
                            "finishReason": "STOP",
                            "content": {
                                "parts": [
                                    {"text": "Internal deliberation...", "thought": True},
                                    {"text": "Namaste"},
                                ]
                            },
                        }
                    ],
                    "usageMetadata": {"thoughtsTokenCount": 420, "candidatesTokenCount": 3},
                },
            )
        if call_idx == 2:
            # Retry with thinkingLevel=LOW and maxOutputTokens=8192 returns multi-part consultation
            return httpx.Response(
                status_code=200,
                json={
                    "candidates": [
                        {
                            "finishReason": "STOP",
                            "content": {
                                "parts": [
                                    {"text": "Internal thought draft", "thought": True},
                                    {
                                        "text": (
                                            "### Direct Verdict\n"
                                            "Your career prospects across the next three months look strongly constructive."
                                        )
                                    },
                                    {
                                        "text": (
                                            "\n\n### Multi-System Proof\n"
                                            "Taurus Lagna 10th lord Saturn in Pisces aligns cleanly with active Vimshottari and KP sub-lords."
                                        )
                                    },
                                ]
                            },
                        }
                    ],
                    "usageMetadata": {"thoughtsTokenCount": 32, "candidatesTokenCount": 95},
                },
            )
        if call_idx == 3:
            # JSON call hits MAX_TOKENS on first try
            return httpx.Response(
                status_code=200,
                json={
                    "candidates": [
                        {
                            "finishReason": "MAX_TOKENS",
                            "content": {"parts": [{"text": '{"system": "parashari"'}]},
                        }
                    ],
                    "usageMetadata": {"thoughtsTokenCount": 512, "candidatesTokenCount": 8},
                },
            )
        # Call 4: MAX_TOKENS retry succeeds with clean full JSON
        return httpx.Response(
            status_code=200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {
                            "parts": [
                                {"text": "skip thought", "thought": True},
                                {"text": '{"system": "parashari", "stance": "favorable"}'},
                            ]
                        },
                    }
                ],
                "usageMetadata": {"thoughtsTokenCount": 18, "candidatesTokenCount": 14},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(_multipart_and_retry_handler)) as c:
        llm = GeminiLLMProvider(
            api_key=secret,
            model_name="gemini-3.8-flash",
            fallback_models=["gemini-3.5-flash-lite"],
            http_client=c,
        )
        with caplog.at_level(logging.INFO, logger="taravya.ai.gemini"):
            prose = await llm.generate_text(
                system_prompt="CONVERGENCE_JUDGE",
                user_prompt="Will I get a job offer?",
                max_output_tokens=8192,
                thinking_level="HIGH",
                min_output_chars=150,
            )
            parsed_json = await llm.generate_json(
                system_prompt="SPECIALIST_PARASHARI",
                user_prompt="Career analysis",
                max_output_tokens=4096,
                thinking_level="MEDIUM",
            )

    assert len(recorded_payloads) == 4
    first_cfg = recorded_payloads[0]["generationConfig"]
    assert first_cfg["maxOutputTokens"] == 8192
    assert first_cfg["thinkingConfig"] == {"thinkingLevel": "HIGH"}
    assert "thinkingBudget" not in first_cfg
    assert "frequencyPenalty" not in first_cfg
    assert "presencePenalty" not in first_cfg

    second_cfg = recorded_payloads[1]["generationConfig"]
    assert second_cfg["maxOutputTokens"] == 8192
    assert second_cfg["thinkingConfig"] == {"thinkingLevel": "LOW"}

    assert "Internal deliberation" not in prose
    assert "Internal thought draft" not in prose
    assert "### Direct Verdict" in prose
    assert "### Multi-System Proof" in prose
    assert len(prose) >= 150

    assert parsed_json == {"system": "parashari", "stance": "favorable"}
    third_cfg = recorded_payloads[2]["generationConfig"]
    fourth_cfg = recorded_payloads[3]["generationConfig"]
    assert third_cfg["thinkingConfig"] == {"thinkingLevel": "MEDIUM"}
    assert fourth_cfg["thinkingConfig"] == {"thinkingLevel": "LOW"}
    assert fourth_cfg["maxOutputTokens"] == 8192

    log_blob = "\n".join(r.getMessage() for r in caplog.records)
    assert "thoughts_tokens=" in log_blob
    assert "MAX_TOKENS" in log_blob
    assert secret not in log_blob

    # 2. HTTP 400 rejecting thinkingConfig on fallback/lite model degrades cleanly without thinkingConfig
    lite_payloads: list[dict[str, Any]] = []

    def _lite_no_thinking_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        lite_payloads.append(body)
        if "thinkingConfig" in body.get("generationConfig", {}):
            return httpx.Response(
                status_code=400,
                json={
                    "error": {
                        "code": 400,
                        "message": "Invalid JSON payload: Unknown name 'thinkingConfig'",
                        "status": "INVALID_ARGUMENT",
                    }
                },
            )
        return httpx.Response(
            status_code=200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {
                            "parts": [
                                {"text": '{"emotion_state":"calm_curious","domain":"career"}'}
                            ]
                        },
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(_lite_no_thinking_handler)) as c:
        lite_llm = GeminiLLMProvider(
            api_key=secret, model_name="gemini-3.5-flash-lite", http_client=c
        )
        routed = await lite_llm.generate_json(
            system_prompt="NODE0_ROUTER",
            user_prompt="How is my job outlook?",
            max_output_tokens=1024,
            thinking_level="LOW",
        )
    assert routed == {"emotion_state": "calm_curious", "domain": "career"}
    assert len(lite_payloads) == 2
    assert "thinkingConfig" in lite_payloads[0]["generationConfig"]
    assert "thinkingConfig" not in lite_payloads[1]["generationConfig"]
    assert lite_payloads[1]["generationConfig"]["maxOutputTokens"] == 1024


@pytest.mark.unit
@pytest.mark.asyncio
async def test_council_tiered_routing_rich_fact_pack_and_greeting_api_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Node 0 vs Council tiered invocation, rich rule condition_json, & is_greeting API persistence."""
    owner_id = uuid.UUID("88888888-8888-8888-8888-888888888888")
    user_a = User(id=owner_id, email="tiered@taravya.test", password_hash="x", is_active=True)
    owned_profile = BirthProfile(
        id=uuid.UUID("99999999-9999-9999-9999-999999999999"),
        user_id=owner_id,
        name="Kavya Native",
        birth_date=date(1998, 4, 21),
        birth_time=time(6, 15, 0),
        latitude=17.385,
        longitude=78.4867,
        iana_timezone="Asia/Kolkata",
        place_name="Hyderabad",
        dst_ambiguity_policy="raise",
    )

    sessions_store: dict[uuid.UUID, AiChatSession] = {}
    messages_store: dict[uuid.UUID, list[AiChatMessage]] = {}
    now = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)

    async def _get_profile(
        _self: Any, profile_id: uuid.UUID, *, owner_user_id: uuid.UUID | None = None
    ) -> BirthProfile | None:
        if profile_id == owned_profile.id and (owner_user_id is None or owner_user_id == owner_id):
            return owned_profile
        return None

    async def _create_sess(
        _self: Any, *, user_id: uuid.UUID, profile_id: uuid.UUID, title: str
    ) -> AiChatSession:
        s = AiChatSession(
            id=uuid.uuid4(),
            user_id=user_id,
            profile_id=profile_id,
            title=title,
            created_at=now,
            updated_at=now,
        )
        sessions_store[s.id] = s
        messages_store[s.id] = []
        return s

    async def _get_sess(
        _self: Any, session_id: uuid.UUID, *, owner_user_id: uuid.UUID | None = None
    ) -> AiChatSession | None:
        s = sessions_store.get(session_id)
        if s is None or (owner_user_id is not None and s.user_id != owner_user_id):
            return None
        return s

    async def _list_msgs(
        _self: Any, *, chat_session_id: uuid.UUID, limit: int = 120
    ) -> list[AiChatMessage]:
        return list(messages_store.get(chat_session_id, []))[:limit]

    async def _append_msg(_self: Any, **kwargs: Any) -> AiChatMessage:
        m = AiChatMessage(
            id=uuid.uuid4(),
            session_id=kwargs["chat_session_id"],
            role=kwargs["role"],
            content=kwargs["content"],
            emotion_state=kwargs.get("emotion_state"),
            domain=kwargs.get("domain"),
            convergence_score=kwargs.get("convergence_score"),
            active_systems_json=kwargs.get("active_systems_json") or [],
            cited_rules_json=kwargs.get("cited_rules_json") or [],
            verification_report_json=kwargs.get("verification_report_json") or {},
            safety_bypass=bool(kwargs.get("safety_bypass", False)),
            created_at=now,
        )
        messages_store.setdefault(kwargs["chat_session_id"], []).append(m)
        return m

    monkeypatch.setattr(BirthProfileRepository, "get_by_id", _get_profile)
    monkeypatch.setattr(AiChatRepository, "create_session", _create_sess)
    monkeypatch.setattr(AiChatRepository, "get_session_by_id", _get_sess)
    monkeypatch.setattr(AiChatRepository, "list_messages", _list_msgs)
    monkeypatch.setattr(AiChatRepository, "append_message", _append_msg)

    long_effect = "Dasha-lord of the 10th house gives career breakthrough. " + ("X" * 580)
    rule_id = uuid.uuid4()
    test_rule = AstrologicalRule(
        id=rule_id,
        rule_code="parashari_10th_career_test",
        system="vedic",
        domain="career",
        title="10th Lord Dasha Career Elevation",
        condition_json={"house": 10, "trigger": "dasha_lord"},
        effect_text=long_effect,
        source_book="BPHS",
        source_reference="Ch. 24",
        confidence=0.92,
        status="approved",
        created_at=now,
    )

    async def _dense_rules(_self: Any, **_kwargs: Any) -> list[DenseRuleCandidate]:
        return [DenseRuleCandidate(rule_id=rule_id, cosine_distance=0.12, cosine_similarity=0.88)]

    async def _sparse_rules(_self: Any, **_kwargs: Any) -> list[SparseRuleCandidate]:
        return []

    async def _many_rules(_self: Any, ids: list[uuid.UUID]) -> dict[uuid.UUID, AstrologicalRule]:
        return {rule_id: test_rule} if rule_id in ids else {}

    async def _empty_case_search(_self: Any, **_kwargs: Any) -> list[SimilarCaseStudyCandidate]:
        return []

    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_dense_candidates", _dense_rules)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_sparse_candidates", _sparse_rules)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_many_by_ids", _many_rules)
    monkeypatch.setattr(CaseStudyRepository, "search_similar_approved", _empty_case_search)

    router_calls: list[dict[str, Any]] = []
    council_calls: list[dict[str, Any]] = []

    class _SpyRouterStub(DeterministicStubLLMProvider):
        def __init__(self) -> None:
            super().__init__(model_name="router-stub-lite")

        async def generate_json(
            self,
            *,
            system_prompt: str,
            user_prompt: str,
            temperature: float = 0.15,
            max_output_tokens: int | None = None,
            thinking_level: Any = None,
        ) -> dict[str, Any]:
            router_calls.append(
                {
                    "system": system_prompt,
                    "max_output_tokens": max_output_tokens,
                    "thinking_level": thinking_level,
                }
            )
            return await super().generate_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                thinking_level=thinking_level,
            )

    class _SpyCouncilStub(DeterministicStubLLMProvider):
        def __init__(self) -> None:
            super().__init__(model_name="council-stub-flash")

        async def generate_json(
            self,
            *,
            system_prompt: str,
            user_prompt: str,
            temperature: float = 0.15,
            max_output_tokens: int | None = None,
            thinking_level: Any = None,
        ) -> dict[str, Any]:
            council_calls.append(
                {
                    "kind": "json",
                    "system": system_prompt,
                    "user": user_prompt,
                    "max_output_tokens": max_output_tokens,
                    "thinking_level": thinking_level,
                }
            )
            return await super().generate_json(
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
            thinking_level: Any = None,
            min_output_chars: int | None = None,
        ) -> str:
            council_calls.append(
                {
                    "kind": "text",
                    "system": system_prompt,
                    "user": user_prompt,
                    "max_output_tokens": max_output_tokens,
                    "thinking_level": thinking_level,
                    "min_output_chars": min_output_chars,
                }
            )
            return await super().generate_text(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                thinking_level=thinking_level,
                min_output_chars=min_output_chars,
            )

    settings = _settings()
    app = create_app(settings)
    fake_db = _DummySession()
    rag_svc = HybridRAGService(embedding_provider=DeterministicStubEmbeddingProvider())
    fact_builder = AiFactPackBuilder(
        session=fake_db,  # type: ignore[arg-type]
        redis=None,
        ephemeris=EphemerisEngine(EPHE_DIR),
        settings=settings,
    )
    council_svc = NeuroSymbolicCouncilService(
        session=fake_db,  # type: ignore[arg-type]
        llm_provider=_SpyCouncilStub(),
        router_llm_provider=_SpyRouterStub(),
        rag_service=rag_svc,
    )

    async def _db_override() -> AsyncIterator[Any]:
        yield fake_db

    app.dependency_overrides[get_db_session] = _db_override
    app.dependency_overrides[get_current_user] = lambda: user_a
    app.dependency_overrides[get_ai_fact_pack_builder] = lambda: fact_builder
    app.dependency_overrides[get_neuro_symbolic_council_service] = lambda: council_svc

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        sess_res = await client.post(
            "/api/v1/ai/sessions", json={"profile_id": str(owned_profile.id)}
        )
        assert sess_res.status_code == 201
        sess_id = sess_res.json()["id"]

        # 1. Pure greeting returns verification_report.is_greeting == True and bypasses specialists
        greet_res = await client.post(
            f"/api/v1/ai/sessions/{sess_id}/consult", json={"message": "how are you"}
        )
        assert greet_res.status_code == 200
        greet_body = greet_res.json()
        assert greet_body["verification_report"]["is_greeting"] is True
        assert greet_body["specialist_summaries"] == []
        assert greet_body["cited_rules"] == []

        # 2. Broad career question preserves specialist coverage while using a balanced judge budget.
        job_res = await client.post(
            f"/api/v1/ai/sessions/{sess_id}/consult",
            json={
                "message": "Will I get a job offer in campus placements in the upcoming 3 months?"
            },
        )
        assert job_res.status_code == 200
        job_body = job_res.json()
        assert job_body["verification_report"]["is_greeting"] is False
        assert len(job_body["specialist_summaries"]) >= 3

        assert len(router_calls) == 1
        assert router_calls[0]["thinking_level"] == "LOW"
        assert router_calls[0]["max_output_tokens"] == 1024

        spec_calls = [c for c in council_calls if c["kind"] == "json"]
        judge_calls = [c for c in council_calls if c["kind"] == "text"]
        assert len(spec_calls) >= 3
        assert all(
            c["thinking_level"] == "MEDIUM" and c["max_output_tokens"] == 4096 for c in spec_calls
        )
        assert len(judge_calls) == 1
        assert judge_calls[0]["thinking_level"] == "HIGH"
        assert judge_calls[0]["max_output_tokens"] == 4096
        assert judge_calls[0]["min_output_chars"] == 120
        assert "Never use a fixed consultation template" in judge_calls[0]["system"]
        assert "RESPONSE_PROFILE: depth=balanced" in judge_calls[0]["system"]

        # Verify untruncated rule effect_text, condition_json, Parashari houses, and KP A-D tiers reached prompts
        assert long_effect in judge_calls[0]["user"]
        assert '"trigger": "dasha_lord"' in judge_calls[0]["user"]
        assert '"house_significator_tiers"' in judge_calls[0]["user"]
        assert '"houses"' in judge_calls[0]["user"]

        # 3. Reloading message transcript preserves is_greeting boolean cleanly
        hist_res = await client.get(f"/api/v1/ai/sessions/{sess_id}/messages")
        assert hist_res.status_code == 200
        asst_items = [m for m in hist_res.json()["items"] if m["role"] == "assistant"]
        assert asst_items[0]["verification_report"]["is_greeting"] is True
        assert asst_items[1]["verification_report"]["is_greeting"] is False

        # 4. A pure chart-fact question is verified without invoking any LLM.
        fact_res = await client.post(
            f"/api/v1/ai/sessions/{sess_id}/consult",
            json={"message": "What is my Moon sign?"},
        )
        assert fact_res.status_code == 200
        assert fact_res.json()["verification_report"]["is_direct_fact"] is True
        assert fact_res.json()["specialist_summaries"] == []
        assert len(router_calls) == 1  # Career turn alone used the LLM router.
        fact_judge_calls = [c for c in council_calls if c["kind"] == "text"]
        assert len(fact_judge_calls) == 1  # Career turn alone used the judge.


@pytest.mark.unit
def test_openai_compat_strip_reasoning_and_extract_json_helpers() -> None:
    assert strip_reasoning_tags("<think>step 1\nstep 2</think>  Final prose  ") == "Final prose"
    assert strip_reasoning_tags("partial reasoning</think> Clean answer") == "Clean answer"
    assert strip_reasoning_tags("<think>cut off before closing") == ""

    assert extract_json_object('<think>reasoning</think>\n```json\n{"route": "vedic"}\n```') == {
        "route": "vedic"
    }
    assert extract_json_object('Preface text {"ok": true, "nested": {"k": 1}} trailing') == {
        "ok": True,
        "nested": {"k": 1},
    }


@pytest.mark.unit
@pytest.mark.asyncio
async def test_openai_compat_provider_response_format_retry_failover_and_redaction(
    caplog: pytest.LogCaptureFixture,
) -> None:
    api_secret = "nvapi-super-secret-token-value"
    sentinel_prompt = "PRIVATE_USER_ASTRO_QUESTION_DO_NOT_LOG"
    requests_seen: list[tuple[str, dict[str, object], str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        auth_header = request.headers.get("authorization", "")
        requests_seen.append((str(request.url), body, auth_header))
        model = str(body.get("model", ""))

        if model == "deepseek-ai/deepseek-v4.1-flash":
            if "response_format" in body:
                return httpx.Response(
                    400,
                    json={"error": {"message": "response_format json_object is unsupported"}},
                )
            if "RETURN_PROSE" in str(body["messages"][-1]["content"]):
                return httpx.Response(
                    200,
                    json={
                        "choices": [
                            {"message": {"content": "<think>trace</think>\nConcise synthesis."}}
                        ]
                    },
                )
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": '<think>check timing</think>\n```json\n{"intent": "career"}\n```'
                            }
                        }
                    ]
                },
            )

        if model == "z-ai/glm-5.3":
            return httpx.Response(
                503,
                text=f"Upstream overloaded Bearer {api_secret}",
            )

        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"recovered": true}'}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAICompatibleLLMProvider(
            base_url="https://integrate.api.nvidia.com/v1/",
            api_key=api_secret,
            models=[
                "deepseek-ai/deepseek-v4.1-flash",
                "z-ai/glm-5.3",
                "meta/llama-3.3-70b-instruct",
            ],
            timeout_seconds=12.0,
            http_client=client,
        )

        with caplog.at_level(logging.INFO):
            parsed = await provider.generate_json(
                system_prompt="SYSTEM_DO_NOT_LOG",
                user_prompt=sentinel_prompt,
            )
            prose = await provider.generate_text(
                system_prompt="SYSTEM_DO_NOT_LOG",
                user_prompt=f"{sentinel_prompt} RETURN_PROSE",
            )

    assert parsed == {"intent": "career"}
    assert prose == "Concise synthesis."
    assert provider.last_used_model == "deepseek-ai/deepseek-v4.1-flash"
    assert requests_seen[0][0] == "https://integrate.api.nvidia.com/v1/chat/completions"
    assert requests_seen[0][2] == f"Bearer {api_secret}"
    assert all(payload["stream"] is False for _, payload, _ in requests_seen)
    assert "response_format" in requests_seen[0][1]
    assert "response_format" not in requests_seen[1][1]

    # Verify model failover and API-key redaction when all models fail.
    def fail_all_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            503,
            text=f"Service down while using Bearer {api_secret} api_key={api_secret}",
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(fail_all_handler)) as fail_client:
        fail_provider = OpenAICompatibleLLMProvider(
            base_url="https://integrate.api.nvidia.com/v1",
            api_key=api_secret,
            models=["z-ai/glm-5.3", "meta/llama-3.3-70b-instruct"],
            http_client=fail_client,
        )
        with caplog.at_level(logging.INFO), pytest.raises(ExternalServiceError) as exc_info:
            await fail_provider.generate_text(
                system_prompt="SYSTEM_DO_NOT_LOG",
                user_prompt=sentinel_prompt,
            )

    assert api_secret not in exc_info.value.message
    assert "[REDACTED]" in exc_info.value.message
    assert api_secret not in caplog.text
    assert sentinel_prompt not in caplog.text
    assert "SYSTEM_DO_NOT_LOG" not in caplog.text


@pytest.mark.unit
def test_nvidia_default_order_prefers_reachable_lightning_model() -> None:
    settings = _settings()
    assert settings.fallback_llm_models == [
        "nvidia/nemotron-3.5-lightning-30b-a3b",
        "poolside/laguna-xs-2.1",
        "nvidia/nemotron-3.5-bolt-e4b",
    ]


@pytest.mark.unit
@pytest.mark.asyncio
async def test_nvidia_degraded_hosted_function_skips_to_next_model(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """NVIDIA's HTTP 400 DEGRADED function is an outage, not invalid user input."""
    called_models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        model = str(body["model"])
        called_models.append(model)
        if model == "nvidia/nemotron-3.5-bolt-e4b":
            return httpx.Response(
                400,
                json={
                    "status": 400,
                    "title": "Bad Request",
                    "detail": "Function id 'dummy': DEGRADED function cannot be invoked",
                },
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "READY"}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAICompatibleLLMProvider(
            base_url="https://integrate.api.nvidia.com/v1",
            api_key="nvapi-private-test-value",
            models=["nvidia/nemotron-3.5-bolt-e4b", "poolside/laguna-xs-2.1"],
            http_client=client,
        )
        with caplog.at_level(logging.WARNING):
            answer = await provider.generate_text(
                system_prompt="private-system", user_prompt="private-user"
            )

    assert answer == "READY"
    assert provider.last_used_model == "poolside/laguna-xs-2.1"
    assert called_models == ["nvidia/nemotron-3.5-bolt-e4b", "poolside/laguna-xs-2.1"]
    assert "FALLBACK_LLM_MODEL_DEGRADED" in caplog.text
    assert "nvapi-private-test-value" not in caplog.text
    assert "private-user" not in caplog.text


@pytest.mark.unit
@pytest.mark.asyncio
async def test_chained_llm_provider_immediate_gemini_failover_and_winning_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = _settings(
        gemini_api_key="gemini-live-key",
        gemini_fallback_models=["gemini-2.5-flash"],
        gemini_transient_retry_attempts=4,
        fallback_llm_base_url="https://integrate.api.nvidia.com/v1",
        fallback_llm_api_key=SecretStr("nvapi-live-key"),
        fallback_llm_models=["deepseek-ai/deepseek-v4.1-flash", "z-ai/glm-5.3"],
        llm_provider_order="gemini,fallback",
    )

    called_endpoints: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        called_endpoints.append(url)
        if "generativelanguage.googleapis.com" in url:
            if len(called_endpoints) == 1:
                return httpx.Response(503, json={"error": {"message": "UNAVAILABLE"}})
            return httpx.Response(429, json={"error": {"message": "RESOURCE_EXHAUSTED"}})
        if "integrate.api.nvidia.com/v1/chat/completions" in url:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"status": "nim_recovered"}'}}]},
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = build_council_llm_provider(settings, http_client=client)
        assert isinstance(provider, ChainedLLMProvider)
        labels = [name for name, _ in provider.providers]
        assert labels == ["gemini", "fallback", "gemini_rescue"]
        primary_gemini = provider.providers[0][1]
        assert isinstance(primary_gemini, GeminiLLMProvider)
        # Chained Gemini must try only 1 fast round (zero transient sleep retries).
        assert primary_gemini._max_transient_retries == 0

        with caplog.at_level(logging.INFO):
            result = await provider.generate_json(
                system_prompt="SYS_PROMPT_PRIVATE",
                user_prompt="USER_PROMPT_PRIVATE",
            )

    assert result == {"status": "nim_recovered"}
    # Gemini primary 503 must reach NVIDIA directly before trying Gemini rescue models.
    gemini_calls = [u for u in called_endpoints if "generativelanguage.googleapis.com" in u]
    nim_calls = [u for u in called_endpoints if "integrate.api.nvidia.com" in u]
    assert len(gemini_calls) == 1
    assert len(nim_calls) == 1
    assert "gemini-3.8-flash" in called_endpoints[0]
    assert "integrate.api.nvidia.com" in called_endpoints[1]

    success_records = [rec for rec in caplog.records if "llm_provider_selected" in rec.getMessage()]
    assert success_records
    msg = success_records[-1].getMessage()
    assert "provider=fallback" in msg
    assert "model=deepseek-ai/deepseek-v4.1-flash" in msg
    assert "fallback_used=True" in msg
    assert "gemini-live-key" not in caplog.text
    assert "nvapi-live-key" not in caplog.text
    assert "USER_PROMPT_PRIVATE" not in caplog.text


@pytest.mark.unit
@pytest.mark.asyncio
async def test_llm_fallback_on_gemini_quota_then_rescue_when_nvidia_unavailable(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Quota failure -> NVIDIA immediately -> alternate Gemini if NVIDIA also fails."""
    settings = _settings(
        gemini_api_key="gemini-test-secret",
        gemini_council_model="gemini-3.8-flash",
        gemini_fallback_models=["gemini-3.8-flash", "gemini-3.5-flash-lite"],
        fallback_llm_base_url="https://integrate.api.nvidia.com/v1",
        fallback_llm_api_key=SecretStr("nvidia-test-secret"),
        fallback_llm_models=["nvidia/nemotron-3.5-bolt-e4b"],
        llm_provider_order="gemini,fallback",
    )
    invoked_models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "gemini-3.8-flash" in url:
            invoked_models.append("gemini-primary")
            return httpx.Response(
                429,
                json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded"}},
            )
        if "integrate.api.nvidia.com" in url:
            invoked_models.append("nvidia")
            return httpx.Response(503, json={"error": {"message": "Temporarily unavailable"}})
        if "gemini-3.5-flash-lite" in url:
            invoked_models.append("gemini-rescue")
            return httpx.Response(
                200,
                json={
                    "candidates": [{"content": {"parts": [{"text": '{"status":"gemini_rescue"}'}]}}]
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = build_council_llm_provider(settings, http_client=client)
        assert isinstance(provider, ChainedLLMProvider)
        assert [name for name, _ in provider.providers] == [
            "gemini",
            "fallback",
            "gemini_rescue",
        ]
        with caplog.at_level(logging.INFO):
            result = await provider.generate_json(
                system_prompt="PRIVATE_SYSTEM", user_prompt="PRIVATE_USER"
            )

    assert result == {"status": "gemini_rescue"}
    assert invoked_models == ["gemini-primary", "nvidia", "gemini-rescue"]
    assert "provider=gemini_rescue" in caplog.text
    assert "gemini-test-secret" not in caplog.text
    assert "nvidia-test-secret" not in caplog.text
    assert "PRIVATE_USER" not in caplog.text


@pytest.mark.unit
@pytest.mark.asyncio
async def test_gemini_quota_and_degraded_nvidia_bolt_recover_using_lightning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Reproduce the actual two observed outages with a mocked healthy Lightning."""
    settings = _settings(
        gemini_api_key="gemini-secret-do-not-log",
        gemini_fallback_models=[],
        fallback_llm_base_url="https://integrate.api.nvidia.com/v1",
        fallback_llm_api_key=SecretStr("nvapi-secret-do-not-log"),
        fallback_llm_models=[
            "nvidia/nemotron-3.5-bolt-e4b",
            "nvidia/nemotron-3.5-lightning-30b-a3b",
        ],
        llm_provider_order="gemini,fallback",
    )
    model_requests: list[tuple[str, dict[str, Any]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "generativelanguage.googleapis.com":
            model_requests.append(("gemini", {}))
            return httpx.Response(429, json={"error": {"message": "RESOURCE_EXHAUSTED"}})
        payload = json.loads(request.content.decode("utf-8"))
        model = str(payload["model"])
        model_requests.append((model, payload))
        if model == "nvidia/nemotron-3.5-bolt-e4b":
            return httpx.Response(
                400,
                json={"detail": "Function id 'mock': DEGRADED function cannot be invoked"},
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"status":"ok"}'}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = build_council_llm_provider(settings, http_client=client)
        with caplog.at_level(logging.INFO):
            result_json = await provider.generate_json(
                system_prompt="PRIVATE_SYSTEM", user_prompt="PRIVATE_USER"
            )
            result_text = await provider.generate_text(
                system_prompt="PRIVATE_SYSTEM", user_prompt="PRIVATE_USER"
            )

    assert result_json == {"status": "ok"}
    assert result_text == '{"status":"ok"}'
    assert isinstance(provider, ChainedLLMProvider)
    assert provider.last_used_model == "nvidia/nemotron-3.5-lightning-30b-a3b"
    assert [model for model, _ in model_requests] == [
        "gemini",
        "nvidia/nemotron-3.5-bolt-e4b",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
        "gemini",
        "nvidia/nemotron-3.5-bolt-e4b",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
    ]
    lightning_payloads = [
        payload for model, payload in model_requests if model.endswith("lightning-30b-a3b")
    ]
    assert all(payload["stream"] is False for payload in lightning_payloads)
    assert "response_format" in lightning_payloads[0]
    assert "response_format" not in lightning_payloads[1]
    assert caplog.text.count("provider=fallback") >= 2
    assert "gemini-secret-do-not-log" not in caplog.text
    assert "nvapi-secret-do-not-log" not in caplog.text
    assert "PRIVATE_USER" not in caplog.text


@pytest.mark.unit
@pytest.mark.asyncio
async def test_router_and_council_time_budgets_handoff_before_outer_timeout() -> None:
    """A hanging primary must not consume the time reserved for NVIDIA."""
    settings = _settings(
        gemini_api_key="gemini-private",
        gemini_fallback_models=[],
        fallback_llm_base_url="https://integrate.api.nvidia.com/v1",
        fallback_llm_api_key=SecretStr("nvapi-private"),
        fallback_llm_models=["nvidia/nemotron-3.5-lightning-30b-a3b"],
        llm_provider_order="gemini,fallback",
        llm_router_primary_attempt_timeout_seconds=0.15,
        llm_router_chain_timeout_seconds=1.0,
        llm_council_primary_attempt_timeout_seconds=0.15,
        llm_council_chain_timeout_seconds=1.0,
    )
    visited: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "generativelanguage.googleapis.com":
            visited.append("gemini")
            await asyncio.sleep(0.5)
            return httpx.Response(200, json={"candidates": []})
        visited.append("lightning")
        return httpx.Response(200, json={"choices": [{"message": {"content": "READY"}}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        router = build_router_llm_provider(settings, http_client=client)
        council = build_council_llm_provider(settings, http_client=client)
        assert isinstance(router, ChainedLLMProvider)
        assert isinstance(council, ChainedLLMProvider)
        router_answer = await router.generate_text(
            system_prompt="PRIVATE_SYSTEM", user_prompt="PRIVATE_USER"
        )
        council_answer = await council.generate_text(
            system_prompt="PRIVATE_SYSTEM", user_prompt="PRIVATE_USER"
        )

    assert router_answer == "READY"
    assert council_answer == "READY"
    assert visited == ["gemini", "lightning", "gemini", "lightning"]


@pytest.mark.unit
@pytest.mark.asyncio
async def test_llm_chain_deadline_is_bounded_when_every_provider_hangs() -> None:
    """The total response budget applies across provider attempts, not per provider."""
    settings = _settings(
        gemini_api_key="gemini-private",
        gemini_fallback_models=[],
        fallback_llm_base_url="https://integrate.api.nvidia.com/v1",
        fallback_llm_api_key=SecretStr("nvapi-private"),
        fallback_llm_models=["nvidia/nemotron-3.5-lightning-30b-a3b"],
        llm_provider_order="gemini,fallback",
        llm_council_primary_attempt_timeout_seconds=0.15,
        llm_council_chain_timeout_seconds=0.2,
    )

    async def handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.5)
        return httpx.Response(503, json={"message": "UNAVAILABLE"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = build_council_llm_provider(settings, http_client=client)
        with pytest.raises(ExternalServiceError) as exc_info:
            await provider.generate_text(system_prompt="PRIVATE_SYSTEM", user_prompt="PRIVATE_USER")

    assert exc_info.value.code == "LLM_CHAIN_TIMEOUT"
    assert exc_info.value.status_code == 504
    assert "PRIVATE_USER" not in exc_info.value.message


@pytest.mark.unit
@pytest.mark.asyncio
async def test_llm_provider_order_fallback_first_and_di_wiring() -> None:
    from types import SimpleNamespace

    called_hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        called_hosts.append(request.url.host)
        if request.url.host == "integrate.api.nvidia.com":
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "<think>ok</think>NIM answered first"}}]},
            )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": "Gemini answered"}]}, "finishReason": "STOP"}
                ]
            },
        )

    settings = _settings(
        gemini_api_key="gemini-live-key",
        fallback_llm_base_url="https://integrate.api.nvidia.com/v1",
        fallback_llm_api_key=SecretStr("nvapi-live-key"),
        fallback_llm_models=["deepseek-ai/deepseek-v4.1-flash"],
        llm_provider_order="fallback,gemini",
    )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        dummy_app = SimpleNamespace(state=SimpleNamespace(gemini_http_client=client))
        request = Request({"type": "http", "app": dummy_app})

        router_provider = get_router_llm_provider(request, settings)
        council_provider = get_llm_provider(request, settings)

        assert isinstance(router_provider, ChainedLLMProvider)
        assert isinstance(council_provider, ChainedLLMProvider)
        assert [name for name, _ in router_provider.providers] == ["fallback", "gemini"]
        assert [name for name, _ in council_provider.providers] == ["fallback", "gemini"]

        answer = await router_provider.generate_text(
            system_prompt="sys",
            user_prompt="usr",
        )

    assert answer == "NIM answered first"
    assert called_hosts == ["integrate.api.nvidia.com"]

    # Embeddings and single-provider Gemini mode remain completely unchanged.
    gemini_only_settings = _settings(gemini_api_key="gemini-live-key")
    gemini_only_router = build_router_llm_provider(gemini_only_settings)
    assert isinstance(gemini_only_router, GeminiLLMProvider)
    assert gemini_only_router.model_name == gemini_only_settings.gemini_router_model

    emb = build_embedding_provider(gemini_only_settings)
    assert emb.model_name == "gemini-embedding-001"
