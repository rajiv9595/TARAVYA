"""Container-only staging gate: actual PostgreSQL pgvector RAG + actual chart engine.

Uses CI's disposable local PostgreSQL (never Supabase), synthetic approved QA
rules inserted and ROLLED BACK, deterministic model/embedding stubs, and real
LangGraph Council. No model key, web request, personal user record or real
scholarly source is accessed. This is an integration gate, NOT production QA.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import make_url
from src.ai_council.graph import NeuroSymbolicCouncilService
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.core.config import Settings
from src.core.database import create_async_db_engine, create_session_factory
from src.integrations.gemini_client import (
    DeterministicStubEmbeddingProvider,
    DeterministicStubLLMProvider,
)
from src.models.ai_knowledge import AstrologicalRule
from src.models.birth_profile import BirthProfile
from src.repositories.case_study_repo import CaseStudyRepository
from src.repositories.profile_repo import BirthProfileRepository
from src.services.ai_fact_pack import AiFactPackBuilder
from src.services.rag_service import HybridRAGService, format_rule_for_embedding


@pytest.mark.integration
@pytest.mark.asyncio
async def test_real_database_approved_rule_fusion_reaches_computed_council(
    integration_settings: Settings,
    ephemeris_engine: EphemerisEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run chart -> real pgvector/TSVECTOR/approved-filter RAG -> Council -> verifier."""
    # Explicitly prohibit production, remote and hosted databases.
    url = make_url(integration_settings.database_url)
    assert integration_settings.env == "test"
    assert url.host in {"localhost", "127.0.0.1"}
    assert url.drivername == "postgresql+asyncpg"

    owner_id = uuid.UUID("40404040-4040-4040-4040-404040404040")
    profile = BirthProfile(
        id=uuid.uuid4(),
        user_id=owner_id,
        name="Fictional Staging Profile",
        birth_date=date(2001, 4, 21),
        birth_time=time(10, 30),
        latitude=18.5204,
        longitude=73.8567,
        iana_timezone="Asia/Kolkata",
        place_name="Pune fixture",
        dst_ambiguity_policy="raise",
    )

    async def owned_profile(
        _self: Any,
        profile_id: uuid.UUID,
        *,
        owner_user_id: uuid.UUID | None = None,
    ) -> BirthProfile | None:
        return profile if profile_id == profile.id and owner_user_id == owner_id else None

    async def no_analog_cases(_self: Any, **_kwargs: Any) -> list[Any]:
        return []

    monkeypatch.setattr(BirthProfileRepository, "get_by_id", owned_profile)
    # Don't read any local user case-study records during this test.
    monkeypatch.setattr(CaseStudyRepository, "search_similar_approved", no_analog_cases)

    embedding = DeterministicStubEmbeddingProvider()
    engine = create_async_db_engine(integration_settings)
    factory = create_session_factory(engine)
    try:
        async with factory() as db:
            batch_id = uuid.uuid4().hex[:12]
            fixture_codes: set[str] = set()
            now = datetime(2026, 12, 13, tzinfo=UTC)
            for index, status in enumerate(("approved", "approved", "pending_review"), start=1):
                code = f"QA_RAG_STAGING_{batch_id}_{index}"
                if status == "approved":
                    fixture_codes.add(code)
                title = f"Synthetic career source gate #{index}"
                effect = "Career and tenth house are keywords for retrieval test data."
                condition = {"house": 10, "qa_only": True}
                emb_text = format_rule_for_embedding(
                    system="vedic",
                    domain="career",
                    title=title,
                    condition_json=condition,
                    effect_text=effect,
                    source_book="SYNTHETIC QA - NOT A CLASSICAL TEXT",
                    source_reference=f"QA-{index}",
                )
                vector = await embedding.embed_text(emb_text)
                db.add(
                    AstrologicalRule(
                        id=uuid.uuid4(),
                        rule_code=code,
                        system="vedic",
                        domain="career",
                        title=title,
                        condition_json=condition,
                        effect_text=effect,
                        source_book="SYNTHETIC QA - NOT A CLASSICAL TEXT",
                        source_reference=f"QA-{index}",
                        confidence=0.7,
                        status=status,
                        embedding=vector,
                        embedding_model=embedding.model_name,
                        approved_at=now if status == "approved" else None,
                        created_at=now,
                        updated_at=now,
                    )
                )
            await db.flush()  # Still uncommitted and guaranteed rollback.

            fact_builder = AiFactPackBuilder(
                session=db,
                redis=None,
                ephemeris=ephemeris_engine,
                settings=integration_settings,
            )
            pack = await fact_builder.build(
                profile_id=profile.id,
                owner_user_id=owner_id,
                target_utc=datetime(2026, 12, 13, 0, 0, tzinfo=UTC),
            )
            assert pack["parashari"]["moon_rashi"]
            assert pack["parashari"]["d10_lagna_rashi"]
            assert pack["kp"]["cusp_sub_lords"]["10"]

            rag = HybridRAGService(embedding_provider=embedding)
            output = await rag.search_rules(
                db,
                query="career tenth house work profession",
                system="vedic",
                domain="career",
                limit=10,
            )
            codes = {hit.rule.rule_code for hit in output.hits}
            assert fixture_codes <= codes
            assert all(hit.rule.status == "approved" for hit in output.hits)
            assert not any("pending_review" == hit.rule.status for hit in output.hits)
            assert output.dense_candidate_count >= 2
            assert output.sparse_candidate_count >= 1

            council = NeuroSymbolicCouncilService(
                session=db,
                llm_provider=DeterministicStubLLMProvider(),
                rag_service=rag,
            )
            direct = await council.consult(
                profile_id=profile.id,
                session_id=uuid.uuid4(),
                user_message="What is my Moon sign?",
                fact_pack=pack,
            )
            assert pack["parashari"]["moon_rashi"] in direct.response_text
            assert direct.verification_report["is_direct_fact"] is True

            career = await council.consult(
                profile_id=profile.id,
                session_id=uuid.uuid4(),
                user_message="Explain the career indications of my tenth house.",
                fact_pack=pack,
            )
            assert career.domain == "career"
            assert career.verification_report["passed"] is True
            assert career.specialist_summaries
            assert career.response_text
            cited = {item["rule_code"] for item in career.cited_rules}
            assert fixture_codes <= cited
            assert all(item["source_book"].startswith("SYNTHETIC QA") for item in career.cited_rules)
            assert "QA_RAG_STAGING_" in " ".join(cited)

            # No commit: both approved and pending QA rules are deleted on rollback.
            await db.rollback()
    finally:
        await engine.dispose()
