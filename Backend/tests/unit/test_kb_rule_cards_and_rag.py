"""Unit tests for Milestone AI-2 Structured Rule Cards, Provenance Guards & FactPack RAG."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from pydantic import ValidationError
from scripts.seed_astro_rules import KB_RULE_CARDS, STARTER_ASTRO_RULES, validate_kb_corpus
from src.ai_council.nodes import make_council_nodes
from src.integrations.gemini_client import (
    DeterministicRuleExtractor,
    DeterministicStubEmbeddingProvider,
    DeterministicStubLLMProvider,
    GeminiRuleExtractor,
)
from src.models.ai_knowledge import AstrologicalRule
from src.repositories.case_study_repo import CaseStudyRepository, SimilarCaseStudyCandidate
from src.repositories.rag_repo import (
    AstrologicalRuleRepository,
    DenseRuleCandidate,
    SparseRuleCandidate,
)
from src.services.kb_rule_schema import (
    LEGACY_STARTER_RULE_CODES,
    RuleCard,
    build_fact_pack_rag_query,
    compute_rule_metadata_boost,
    extract_structured_rule_metadata,
    has_unverified_citation_marker,
    load_kb_rule_cards,
    rule_card_to_condition_json,
)
from src.services.rag_service import HybridRAGService, format_rule_for_embedding


class _DummySession:
    async def flush(self) -> None:
        return None


@pytest.mark.unit
def test_kb_corpus_size_completeness_and_zero_unverified_citations() -> None:
    """All JSON Rule Cards validate strictly, preserve legacy IDs, and avoid unverified chapters."""
    cards = load_kb_rule_cards()
    assert 90 <= len(cards) <= 110
    assert len(cards) == len(KB_RULE_CARDS) == len(STARTER_ASTRO_RULES)
    assert validate_kb_corpus() == len(cards)

    ids = {card.id for card in cards}
    assert len(ids) == len(cards)
    for legacy_code in LEGACY_STARTER_RULE_CODES:
        assert legacy_code in ids

    sub_systems = {card.sub_system for card in cards}
    assert {"parashari", "jaimini", "gochar", "varshaphal", "kp", "muhurta", "dosha"}.issubset(
        sub_systems
    )

    # Coverage checks across previously thin domains
    assert sum(1 for c in cards if c.sub_system == "jaimini") >= 8
    assert sum(1 for c in cards if c.sub_system == "muhurta") >= 10
    assert sum(1 for c in cards if "education" in c.topic_tags) >= 3
    assert sum(1 for c in cards if "d9_navamsha" in c.topic_tags) >= 3
    assert sum(1 for c in cards if "d10_dasamsa" in c.topic_tags) >= 4
    assert sum(1 for c in cards if "manglik" in c.topic_tags) >= 2

    for card in cards:
        if card.provenance.status != "verified_text":
            assert not has_unverified_citation_marker(card.provenance.source_reference), (
                f"Unverified chapter/verse marker found on {card.id}: {card.provenance.source_reference}"
            )
        if card.domain == "dosha" or card.sub_system == "dosha" or card.id.startswith("dosha_"):
            assert len(card.cancellations) >= 1
            assert card.remedy_or_guidance.tone == "non_alarmist"
            assert len(card.remedy_or_guidance.safe_practices) >= 1


@pytest.mark.unit
def test_rule_card_schema_rejects_unverified_chapters_and_unsafe_dosha_cards() -> None:
    """Schema validators reject fabricated Ch./Verse refs and dosha cards lacking cancellations."""
    base_payload: dict[str, Any] = {
        "id": "test_valid_rule",
        "system": "vedic",
        "sub_system": "parashari",
        "domain": "career",
        "topic_tags": ["career"],
        "title": "Valid Test Classical Rule",
        "triggers": {"house": 10},
        "classical_synthesis": "Strong 10th house and lord in Kendra build steady career growth.",
        "cancellations": ["Combustion weakens rapid early execution."],
        "conflict_notes": "Verify D-10 Dasamsa alongside D-1.",
        "remedy_or_guidance": {
            "tone": "non_alarmist",
            "guidance": "Cultivate steady competence and ethical mentorship.",
            "safe_practices": ["Consistent work discipline"],
            "gemstone_guardrail": "Follow D-1 Lagna safety rules.",
        },
        "provenance": {
            "status": "classical_principle",
            "tradition": "Parashari Jyotisha",
            "source_book": "Classical Parashari Tradition",
            "source_reference": "10th Bhava Strength Principle",
        },
        "confidence": 0.9,
    }
    assert RuleCard.model_validate(base_payload).id == "test_valid_rule"

    bad_citation = json.loads(json.dumps(base_payload))
    bad_citation["provenance"]["source_reference"] = "BPHS Ch. 42 Verse 8"
    with pytest.raises(ValidationError):
        RuleCard.model_validate(bad_citation)

    verified_citation = json.loads(json.dumps(bad_citation))
    verified_citation["provenance"]["status"] = "verified_text"
    assert RuleCard.model_validate(verified_citation).provenance.status == "verified_text"

    bad_dosha = json.loads(json.dumps(base_payload))
    bad_dosha["domain"] = "dosha"
    bad_dosha["sub_system"] = "dosha"
    bad_dosha["cancellations"] = []
    with pytest.raises(ValidationError):
        RuleCard.model_validate(bad_dosha)


@pytest.mark.unit
def test_embedding_formatter_and_bounded_metadata_boost() -> None:
    """Embedding text serializes cancellations/tags/guidance and boost stays bounded."""
    card = next(c for c in load_kb_rule_cards() if c.id == "dosha_manglik_bhanga_cancellations")
    cond_json = rule_card_to_condition_json(card)
    embedded_text = format_rule_for_embedding(
        system=card.system,
        domain=card.domain,
        title=card.title,
        condition_json=cond_json,
        effect_text=card.classical_synthesis,
        source_book=card.provenance.source_book,
        source_reference=card.provenance.source_reference,
    )
    assert "dosha" in embedded_text
    assert "manglik_bhanga" in embedded_text
    assert "Cancellations:" in embedded_text
    assert "Guidance:" in embedded_text

    boost = compute_rule_metadata_boost(
        condition_json=cond_json,
        system=card.system,
        domain=card.domain,
        signal_tokens=["manglik", "cancellation", "bhanga", "jupiter", "marriage"],
    )
    assert 0.0 < boost <= 0.0012


@pytest.mark.unit
def test_build_fact_pack_rag_query_extracts_ai1_signals_within_budget() -> None:
    """FactPack RAG query enriches prompt with AI-1 signals while staying <= 800 chars."""
    fact_pack: dict[str, Any] = {
        "parashari": {
            "lagna_rashi": "Taurus",
            "moon_rashi": "Sagittarius",
            "d9_lagna_rashi": "Pisces",
            "d10_lagna_rashi": "Capricorn",
            "active_dasha": {
                "mahadasha": "Venus",
                "antardasha": "Jupiter",
                "pratyantardasha": "Mercury",
                "next_antardasha": {"lord": "Saturn"},
            },
            "key_yogas": [{"code": "gaja_kesari", "name": "Gaja Kesari Yoga"}],
            "planets": {
                "jupiter": {
                    "dignity": "debilitated",
                    "neecha_bhanga": {"is_cancelled": True, "reasons": ["Kendra dispositor"]},
                    "shadbala": {"total_rupas": 420.5, "is_strong": True},
                    "is_vargottama": False,
                },
                "venus": {
                    "dignity": "moolatrikona",
                    "is_vargottama": True,
                    "neecha_bhanga": {"is_cancelled": False, "reasons": []},
                },
            },
            "aspects": {"jupiter": {"houses": [1, 5, 9], "planets": []}},
        },
        "kp": {
            "cusp_sub_lords": {
                "10": {"sub_lord": "Mercury"},
                "7": {"sub_lord": "Moon"},
            }
        },
        "jaimini": {
            "atmakaraka": "Jupiter",
            "amatyakaraka": "Saturn",
            "darakaraka": "Venus",
            "upapada_lagna_rashi": "Aries",
            "rashi_aspects": {"Capricorn": ["Taurus", "Leo"]},
        },
        "gochar": {
            "sade_sati": {"is_active": True},
            "transiting_planets": {
                "jupiter": {"is_vedha_obstructed": True},
                "saturn": {"is_vedha_obstructed": False},
            },
        },
        "doshas_and_remedies": {
            "doshas": [
                {
                    "code": "manglik",
                    "name": "Manglik Dosha",
                    "is_present": True,
                    "is_effective": False,
                }
            ]
        },
    }

    q_career, toks_career = build_fact_pack_rag_query(
        user_message="When will my career promotion happen?",
        domain="career",
        fact_pack=fact_pack,
        max_chars=800,
    )
    assert len(q_career) <= 800
    assert "d10" in q_career.lower()
    assert "neecha bhanga" in q_career.lower()
    assert "manglik cancellation bhanga" in q_career.lower()
    assert "amatyakaraka" in q_career.lower()
    assert "sade sati" in q_career.lower()
    assert "double transit" in q_career.lower()
    assert "mercury" in toks_career

    q_muhurta, toks_muhurta = build_fact_pack_rag_query(
        user_message="Why is this date Uttama in Sumuhurtam?",
        domain="timing",
        fact_pack=fact_pack,
        max_chars=800,
    )
    assert len(q_muhurta) <= 800
    assert "muhurta" in toks_muhurta
    assert "panchaka" in toks_muhurta


@pytest.mark.unit
@pytest.mark.asyncio
async def test_node_hybrid_rag_passes_fact_pack_signals_and_structured_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """node_hybrid_rag forwards AI-1 signal tokens and hydrates cancellations & provenance cleanly."""
    card = next(c for c in load_kb_rule_cards() if c.id == "dosha_manglik_bhanga_cancellations")
    rule_id = uuid.UUID("00000000-0000-0000-0000-000000000777")
    now = datetime.now(UTC)
    db_rule = AstrologicalRule(
        id=rule_id,
        rule_code=card.id,
        system=card.system,
        domain=card.domain,
        title=card.title,
        condition_json=rule_card_to_condition_json(card),
        effect_text=card.classical_synthesis,
        source_book=card.provenance.source_book,
        source_reference=card.provenance.source_reference,
        confidence=card.confidence,
        status="approved",
        created_at=now,
        updated_at=now,
    )

    seen_queries: list[str] = []
    seen_signals: list[list[str]] = []

    async def _fake_dense(
        _self: Any,
        *,
        query_embedding: list[float],
        top_k: int,
        system: str | None = None,
        domain: str | None = None,
    ) -> list[DenseRuleCandidate]:
        _ = (query_embedding, top_k, system, domain)
        return [DenseRuleCandidate(rule_id=rule_id, cosine_distance=0.12, cosine_similarity=0.88)]

    async def _fake_sparse(
        _self: Any,
        *,
        query_text: str,
        top_k: int,
        system: str | None = None,
        domain: str | None = None,
    ) -> list[SparseRuleCandidate]:
        _ = (top_k, system, domain)
        seen_queries.append(query_text)
        return [SparseRuleCandidate(rule_id=rule_id, bm25_score=0.75)]

    async def _fake_many(_self: Any, _ids: list[uuid.UUID]) -> dict[uuid.UUID, AstrologicalRule]:
        return {rule_id: db_rule}

    async def _fake_analog(_self: Any, **_kwargs: Any) -> list[SimilarCaseStudyCandidate]:
        return []

    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_dense_candidates", _fake_dense)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_sparse_candidates", _fake_sparse)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_many_by_ids", _fake_many)
    monkeypatch.setattr(CaseStudyRepository, "search_similar_approved", _fake_analog)

    rag_svc = HybridRAGService(embedding_provider=DeterministicStubEmbeddingProvider())
    orig_search = rag_svc.search_rules

    async def _wrapped_search(*args: Any, **kwargs: Any) -> Any:
        if kwargs.get("signal_tokens"):
            seen_signals.append(list(kwargs["signal_tokens"]))
        return await orig_search(*args, **kwargs)

    monkeypatch.setattr(rag_svc, "search_rules", _wrapped_search)

    nodes = make_council_nodes(
        session=_DummySession(),  # type: ignore[arg-type]
        llm_provider=DeterministicStubLLMProvider(),
        rag_service=rag_svc,
    )
    res = await nodes["node_hybrid_rag"](
        {
            "user_message": "Is Manglik affecting my marriage?",
            "domain": "marriage",
            "rag_domain": "relationships",
            "active_systems": ["parashari"],
            "fact_pack": {
                "parashari": {
                    "lagna_rashi": "Taurus",
                    "moon_rashi": "Sagittarius",
                    "d9_lagna_rashi": "Pisces",
                    "active_dasha": {"mahadasha": "Venus", "antardasha": "Jupiter"},
                },
                "doshas_and_remedies": {
                    "doshas": [
                        {
                            "code": "manglik",
                            "name": "Manglik Dosha",
                            "is_present": True,
                            "is_effective": False,
                        }
                    ]
                },
            },
        }
    )

    assert len(seen_queries) >= 1
    assert "manglik cancellation bhanga" in seen_queries[0].lower()
    assert len(seen_signals) >= 1
    assert len(res["cited_rules"]) == 1
    rule_out = res["cited_rules"][0]
    assert rule_out["sub_system"] == "dosha"
    assert len(rule_out["cancellations"]) >= 1
    assert "conflict_notes" in rule_out
    assert "remedy_or_guidance" in rule_out
    assert rule_out["provenance"]["status"] == "classical_principle"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_rule_extractors_enforce_honest_provenance_and_cancellations() -> None:
    """Both Deterministic and Gemini extractors populate structured metadata & sanitize chapters."""
    det = DeterministicRuleExtractor()
    det_rules = await det.extract_rules(
        text=(
            "Manglik Yoga: Mars in 7th creates intensity, yet cancels cleanly when Jupiter "
            "aspects Mars or the 7th house."
        ),
        system="vedic",
        default_domain="relationships",
        source_book="Classical Vivaha",
        source_title="Kuja Bhanga",
    )
    assert len(det_rules) == 1
    det_meta = extract_structured_rule_metadata(det_rules[0].condition_json)
    assert len(det_meta["cancellations"]) >= 1
    assert det_meta["provenance"]["status"] == "classical_principle"
    assert not has_unverified_citation_marker(det_rules[0].source_reference)

    def _handler(_request: httpx.Request) -> httpx.Response:
        payload = json.dumps(
            [
                {
                    "title": "Neecha Bhanga Cancellation",
                    "system": "vedic",
                    "sub_system": "parashari",
                    "domain": "career",
                    "topic_tags": ["neecha_bhanga"],
                    "condition_json": {"debilitation": True},
                    "effect_text": "Dispositor in Kendra cancels debilitation into late strength.",
                    "cancellations": ["Dispositor in Kendra from Lagna or Moon"],
                    "conflict_notes": "Explain both initial struggle and uplift.",
                    "remedy_or_guidance": {
                        "tone": "non_alarmist",
                        "guidance": "Practice patience and skill mastery.",
                        "safe_practices": ["Consistent discipline"],
                        "gemstone_guardrail": "Prefer Mantra and Daan.",
                    },
                    "provenance": {"status": "classical_principle", "tradition": "Parashari"},
                    "source_reference": "Fake Ch. 99 Verse 12",
                    "confidence": 0.92,
                }
            ]
        )
        return httpx.Response(
            status_code=200,
            json={"candidates": [{"content": {"parts": [{"text": payload}]}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as client:
        gem = GeminiRuleExtractor(api_key="test-key", http_client=client)
        out = await gem.extract_rules(
            text="Sample excerpt",
            system="vedic",
            default_domain="career",
            source_book="Classical Text",
            source_title="Neecha Bhanga Synthesis",
        )
        assert len(out) == 1
        assert not has_unverified_citation_marker(out[0].source_reference)
        gem_meta = extract_structured_rule_metadata(out[0].condition_json)
        assert gem_meta["cancellations"] == ["Dispositor in Kendra from Lagna or Moon"]
        assert gem_meta["remedy_or_guidance"]["tone"] == "non_alarmist"
