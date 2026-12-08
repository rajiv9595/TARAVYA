"""Unit tests for LangGraph Multi-Agent Council, Distress Safety Rail & /api/v1/ai/* API."""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

import httpx
import pytest
from src.ai_council.graph import NeuroSymbolicCouncilService
from src.ai_council.state import normalize_domain_for_rag
from src.api.dependencies import (
    get_ai_fact_pack_builder,
    get_current_user,
    get_db_session,
    get_neuro_symbolic_council_service,
)
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.core.config import Settings
from src.core.exceptions import ExternalServiceError
from src.integrations.gemini_client import (
    DeterministicStubEmbeddingProvider,
    DeterministicStubLLMProvider,
    GeminiLLMProvider,
    build_llm_provider,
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
        "engine_version": "1.4.0",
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
    assert rethink_res.verification_report["passed"] is True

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
        ) -> dict[str, Any]:
            llm_calls.append(system_prompt.split(":", 1)[0])
            return await super().generate_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
            )

        async def generate_text(
            self,
            *,
            system_prompt: str,
            user_prompt: str,
            temperature: float = 0.25,
        ) -> str:
            llm_calls.append("CONVERGENCE_JUDGE")
            return await super().generate_text(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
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
