"""Offline end-to-end staging gate with REAL Swiss-Ephemeris chart computation.

Exercise AiFactPackBuilder -> actual HybridRAGService fusion -> LangGraph Council
-> symbolic verifier with fictional test-profile data and three explicitly
approved SYNTHETIC QA rules. Repository I/O and model calls are mocked. This
does NOT claim to exercise a real PostgreSQL instance, real scholarly source,
production knowledge vault, or live model reasoning.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

import pytest
from src.ai_council.graph import NeuroSymbolicCouncilService
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.core.config import Settings
from src.integrations.gemini_client import (
    DeterministicStubEmbeddingProvider,
    DeterministicStubLLMProvider,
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

from tests.conftest import TEST_JWT_SECRET

EPHE_DIR = Path(__file__).resolve().parents[2] / "ephe"


class _OfflineSession:
    """No PostgreSQL connection is created by this staging test."""


class _ObservedStubLLM(DeterministicStubLLMProvider):
    def __init__(self) -> None:
        super().__init__()
        self.json_calls: list[tuple[str, str]] = []
        self.text_calls: list[str] = []

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.15,
        max_output_tokens: int | None = None,
        thinking_level: Any = None,
    ) -> dict[str, Any]:
        self.json_calls.append((system_prompt, user_prompt))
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
        self.text_calls.append(user_prompt)
        return await super().generate_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            thinking_level=thinking_level,
            min_output_chars=min_output_chars,
        )


@pytest.mark.unit
@pytest.mark.asyncio
async def test_computed_engine_to_approved_rag_to_full_council(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify data boundaries across real computation, retrieval and judgment."""
    owner = uuid.UUID("10101010-1010-1010-1010-101010101010")
    profile = BirthProfile(
        id=uuid.UUID("20202020-2020-2020-2020-202020202020"),
        user_id=owner,
        name="Fictional QA Chart",
        birth_date=date(2001, 4, 21),
        birth_time=time(10, 30, 0),
        latitude=18.5204,
        longitude=73.8567,
        iana_timezone="Asia/Kolkata",
        place_name="Pune test coordinates",
        dst_ambiguity_policy="raise",
    )

    async def get_owned_profile(
        _self: Any,
        profile_id: uuid.UUID,
        *,
        owner_user_id: uuid.UUID | None = None,
    ) -> BirthProfile | None:
        if profile_id == profile.id and owner_user_id == owner:
            return profile
        return None

    monkeypatch.setattr(BirthProfileRepository, "get_by_id", get_owned_profile)
    settings = Settings(
        _env_file=None,
        env="test",
        database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/taravya_test",
        redis_url="redis://127.0.0.1:6379/1",
        jwt_secret_key=TEST_JWT_SECRET,
        rate_limit_enabled=False,
    )
    offline_session = _OfflineSession()
    pack_builder = AiFactPackBuilder(
        session=offline_session,  # type: ignore[arg-type]
        redis=None,
        ephemeris=EphemerisEngine(EPHE_DIR),
        settings=settings,
        compute_semaphore=asyncio.Semaphore(1),
    )
    pack = await pack_builder.build(
        profile_id=profile.id,
        owner_user_id=owner,
        target_utc=datetime(2026, 12, 13, 0, 0, tzinfo=UTC),
    )
    assert pack["parashari"]["lagna_rashi"]
    moon = pack["parashari"]["moon_rashi"]
    assert moon and moon != "Unknown"
    assert pack["parashari"]["d10_lagna_rashi"]
    assert len(pack["parashari"]["houses"]) == 12
    assert pack["kp"]["cusp_sub_lords"]["10"]
    assert pack["jaimini"]["atmakaraka"]
    assert pack["parashari"]["active_dasha"]["mahadasha"]

    # Only synthetic, explicitly approved QA references participate in retrieval.
    now = datetime(2026, 12, 13, tzinfo=UTC)
    sample_rules: list[AstrologicalRule] = []
    for ix, (system, title) in enumerate(
        (
            ("vedic", "Career testing via tenth house"),
            ("kp", "Career testing via KP tenth cusp"),
            ("general", "Career testing via dasha corroboration"),
        ),
        start=1,
    ):
        sample_rules.append(
            AstrologicalRule(
                id=uuid.UUID(f"30303030-3030-3030-3030-{ix:012d}"),
                rule_code=f"SYNTHETIC_QA_CAREER_{ix:03d}",
                system=system,
                domain="career",
                title=title,
                condition_json={"house": 10, "qa_only": True},
                effect_text="Synthetic fixture for checking source passage wiring only.",
                source_book="SYNTHETIC QA SOURCE - NOT A CLASSICAL CITATION",
                source_reference=f"QA-{ix}",
                confidence=0.7,
                status="approved",
                created_at=now,
                updated_at=now,
            )
        )
    by_id = {rule.id: rule for rule in sample_rules}
    traced_filters: list[tuple[str | None, str | None]] = []

    async def dense(
        _self: Any,
        *,
        query_embedding: list[float],
        top_k: int,
        system: str | None = None,
        domain: str | None = None,
    ) -> list[DenseRuleCandidate]:
        assert len(query_embedding) == 768
        assert top_k > 0
        traced_filters.append((system, domain))
        selected = [
            rule
            for rule in sample_rules
            if (system is None or rule.system == system)
            and (domain is None or rule.domain == domain)
        ]
        return [
            DenseRuleCandidate(
                rule_id=rule.id, cosine_distance=0.1, cosine_similarity=0.9
            )
            for rule in selected
        ]

    async def sparse(
        _self: Any,
        *,
        query_text: str,
        top_k: int,
        system: str | None = None,
        domain: str | None = None,
    ) -> list[SparseRuleCandidate]:
        assert "career" in query_text.lower()
        assert top_k > 0
        selected = [
            rule
            for rule in sample_rules
            if (system is None or rule.system == system)
            and (domain is None or rule.domain == domain)
        ]
        return [SparseRuleCandidate(rule_id=rule.id, bm25_score=2.0) for rule in selected]

    async def hydrate(
        _self: Any, rule_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, AstrologicalRule]:
        return {rule_id: by_id[rule_id] for rule_id in rule_ids if rule_id in by_id}

    async def no_case_studies(_self: Any, **_kwargs: Any) -> list[Any]:
        # Explicitly no user-provided case studies/PII are used.
        return []

    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_dense_candidates", dense)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_sparse_candidates", sparse)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_many_by_ids", hydrate)
    monkeypatch.setattr(CaseStudyRepository, "search_similar_approved", no_case_studies)

    llm = _ObservedStubLLM()
    rag = HybridRAGService(embedding_provider=DeterministicStubEmbeddingProvider())
    council = NeuroSymbolicCouncilService(
        session=offline_session,  # type: ignore[arg-type]
        llm_provider=llm,
        router_llm_provider=llm,
        rag_service=rag,
    )

    # Direct factual question: no model or RAG request, using computed Moon.
    direct = await council.consult(
        profile_id=profile.id,
        session_id=uuid.uuid4(),
        user_message="What is my Moon sign?",
        fact_pack=pack,
    )
    assert moon in direct.response_text
    assert direct.verification_report["is_direct_fact"] is True
    assert llm.json_calls == []
    assert llm.text_calls == []
    assert traced_filters == []

    # Full Council: real computed facts + real RRF enrichment + synthetic
    # approved citations + real LangGraph and verifier, but no model network.
    complex_result = await council.consult(
        profile_id=profile.id,
        session_id=uuid.uuid4(),
        user_message="What does my career chart show about career prospects?",
        fact_pack=pack,
    )
    assert complex_result.domain == "career"
    assert complex_result.verification_report["passed"] is True
    assert complex_result.response_text.strip()
    assert complex_result.specialist_summaries
    assert traced_filters
    returned = {r["rule_code"] for r in complex_result.cited_rules}
    assert returned == {r.rule_code for r in sample_rules}
    assert all(r["source_book"].startswith("SYNTHETIC QA SOURCE") for r in complex_result.cited_rules)
    assert all(r["source_reference"].startswith("QA-") for r in complex_result.cited_rules)
    assert len(llm.json_calls) >= 2
    specialist_prompts = [
        prompt for system, prompt in llm.json_calls if "SPECIALIST_" in system
    ]
    assert specialist_prompts
    assert any(moon in prompt for prompt in specialist_prompts)
    assert any("SYNTHETIC_QA_CAREER_" in prompt for prompt in specialist_prompts)
    assert llm.text_calls
