"""Unit tests for AI-5 Continuous Rule Feeding, Regression Gate, & PII-Free Error-Trace Loop."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

import pytest
from src.ai_council.golden_eval import validate_golden_fixture_integrity
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.core.config import Settings
from src.models.ai_chat import AiChatMessage, AiChatSession
from src.models.ai_knowledge import CaseStudy
from src.models.birth_profile import BirthProfile
from src.repositories.ai_chat_repo import AiChatRepository
from src.repositories.case_study_repo import CaseStudyRepository
from src.repositories.profile_repo import BirthProfileRepository
from src.services.ai_fact_pack import AiFactPackBuilder
from src.services.case_study_service import (
    CaseStudyService,
    compute_anonymized_fact_pack_digest,
)
from src.services.kb_feeding import (
    build_draft_rule_card_template,
    build_golden_case_template,
    merge_cards_into_pack_file,
    run_candidate_regression_gate,
    validate_candidate_batch,
)
from src.services.kb_rule_schema import RuleCard, load_kb_rule_cards

EPHE_DIR = Path(__file__).resolve().parents[2] / "ephe"
REPO_KB_DIR = Path(__file__).resolve().parents[2] / "data" / "kb"


def _sample_valid_candidate(rule_id: str = "vedic_ai5_sample_jupiter_transit") -> dict[str, Any]:
    return {
        "id": rule_id,
        "system": "vedic",
        "sub_system": "parashari",
        "domain": "career",
        "topic_tags": ["jupiter", "career", "dasha_timing", "dignity"],
        "title": "Dasha Lord Kendra-Trikona Placement Supporting Steady Vocation",
        "triggers": {
            "dasha_lord_house": [1, 4, 5, 7, 9, 10],
            "planet_role": "antardasha_lord",
            "benefic_connection": "kendra_trikona",
        },
        "classical_synthesis": (
            "When the active Mahadasha or Antardasha lord occupies a Kendra or Trikona "
            "house from Lagna without heavy affliction, vocational efforts consolidate cleanly."
        ),
        "cancellations": [
            "Combustion or 6/8/12 placement requires checking D-10 authority and Shadbala before timing peaks."
        ],
        "conflict_notes": "Cross-check with KP 10th cusp sub-lord before predicting immediate job jumps.",
        "remedy_or_guidance": {
            "tone": "non_alarmist",
            "guidance": "Encourage disciplined skill preparation alongside balanced mantra and charity.",
            "safe_practices": ["Weekly Guru mantra japa and mentoring juniors respectfully"],
            "gemstone_guardrail": "Do not prescribe Yellow Sapphire unless Jupiter is verified benefic for the Lagna.",
        },
        "provenance": {
            "status": "classical_principle",
            "tradition": "Parashari Jyotish",
            "source_book": "Brihat Parashara Hora Shastra",
            "source_reference": "Classical Dasha house-placement synthesis",
        },
        "confidence": 0.86,
    }


@pytest.mark.unit
def test_candidate_validation_blocks_fabricated_citations_alarmism_and_duplicates() -> None:
    """Schema & collision checks reject fabricated citations, alarmist Doshas, & exact/near duplicates."""
    bad_citation = _sample_valid_candidate("vedic_ai5_bad_citation")
    bad_citation["provenance"]["source_reference"] = "BPHS Ch. 42 Verse 8"

    bad_dosha = _sample_valid_candidate("dosha_ai5_alarmist")
    bad_dosha["domain"] = "dosha"
    bad_dosha["sub_system"] = "dosha"
    bad_dosha["cancellations"] = []
    bad_dosha["remedy_or_guidance"]["guidance"] = (
        "This doomed placement brings inevitable disaster."
    )

    res_bad = validate_candidate_batch([bad_citation, bad_dosha])
    assert res_bad["passed"] is False
    assert len(res_bad["schema_errors"]) == 2

    # Exact duplicate ID collision against existing 100-card corpus
    exact_dup = _sample_valid_candidate("vedic_gaja_kesari_yoga")
    res_dup = validate_candidate_batch(exact_dup)
    assert res_dup["passed"] is False
    assert len(res_dup["exact_collisions"]) == 1
    assert res_dup["exact_collisions"][0].kind == "exact_id"

    # Near-duplicate collision (Jaccard >= 0.72) against existing corpus card
    existing_first = load_kb_rule_cards()[0]
    near_dup = existing_first.model_dump(mode="json")
    near_dup["id"] = "vedic_ai5_near_duplicate_clone"
    res_near = validate_candidate_batch(near_dup)
    assert res_near["passed"] is False
    assert len(res_near["near_collisions"]) == 1
    assert res_near["near_collisions"][0].existing_id == existing_first.id

    # --allow-similar permits near-duplicate when ID is unique
    res_near_allowed = validate_candidate_batch(near_dup, allow_similar=True)
    assert res_near_allowed["passed"] is True


@pytest.mark.unit
@pytest.mark.asyncio
async def test_prewrite_in_memory_regression_gate_and_atomic_pack_merge(
    tmp_path: Path,
) -> None:
    """Candidate batch passes in-memory 42-query + 28-case gate and writes atomically to temp KB copy."""
    temp_kb = tmp_path / "kb"
    temp_kb.mkdir()
    for src in REPO_KB_DIR.glob("*.json"):
        (temp_kb / src.name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

    cand_payload = _sample_valid_candidate("vedic_ai5_dasha_kendra_vocation")
    val = validate_candidate_batch(cand_payload, kb_dir=temp_kb)
    assert val["passed"] is True
    assert val["existing_corpus_size"] == 100

    gate = await run_candidate_regression_gate(
        existing_cards=val["existing_cards"],
        candidates=val["cards"],
    )
    assert gate.passed is True
    assert gate.merged_corpus_size == 101
    assert gate.merged_recall_at_5_pct >= 92.86
    assert gate.merged_golden_pass_rate_pct == 100.0
    assert gate.merged_verifier_pass_pct == 100.0
    assert gate.merged_false_positive_pct == 0.0

    target_pack = temp_kb / "01_parashari_core_yogas.json"
    dry_res = merge_cards_into_pack_file(target_pack, val["cards"], dry_run=True)
    assert dry_res["dry_run"] is True
    assert len(load_kb_rule_cards(kb_dir=temp_kb)) == 100

    write_res = merge_cards_into_pack_file(target_pack, val["cards"], dry_run=False)
    assert write_res["dry_run"] is False
    assert write_res["added_count"] == 1
    updated_cards = load_kb_rule_cards(kb_dir=temp_kb)
    assert len(updated_cards) == 101
    assert any(c.id == "vedic_ai5_dasha_kendra_vocation" for c in updated_cards)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_error_trace_capture_pii_free_and_promotion_to_draft_golden_and_rule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Captured chat error traces scrub all PII and promote cleanly to GoldenCase & RuleCard drafts."""
    user_id = uuid.UUID("aaaaaaaa-1111-2222-3333-444444444444")
    profile_id = uuid.UUID("bbbbbbbb-1111-2222-3333-444444444444")
    sess_id = uuid.UUID("cccccccc-1111-2222-3333-444444444444")
    user_msg_id = uuid.UUID("dddddddd-1111-2222-3333-444444444444")
    asst_msg_id = uuid.UUID("eeeeeeee-1111-2222-3333-444444444444")

    profile = BirthProfile(
        id=profile_id,
        user_id=user_id,
        name="Rohan Deshmukh",
        birth_date=date(1992, 8, 17),
        birth_time=time(5, 45, 0),
        latitude=17.385,
        longitude=78.4867,
        iana_timezone="Asia/Kolkata",
        place_name="Hyderabad, Telangana",
        dst_ambiguity_policy="raise",
    )
    chat_sess = AiChatSession(
        id=sess_id,
        user_id=user_id,
        profile_id=profile_id,
        title="Manglik Question",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    messages = [
        AiChatMessage(
            id=user_msg_id,
            session_id=sess_id,
            role="user",
            content="I am Rohan Deshmukh born 1992-08-17 in Hyderabad. Is my career delayed?",
            created_at=datetime.now(UTC),
        ),
        AiChatMessage(
            id=asst_msg_id,
            session_id=sess_id,
            role="assistant",
            content="Rohan Deshmukh, your Cancer Lagna shows steady Saturn progress.",
            emotion_state="worried_anxious",
            domain="career",
            convergence_score=0.72,
            active_systems_json=[
                {"system": "parashari", "stance": "mixed"},
                {"system": "kp", "stance": "favorable"},
            ],
            cited_rules_json=[
                {"rule_code": "vedic_d10_dasamsa_career_authority"},
                {"rule_code": "kp_10th_sublord_vocation"},
            ],
            verification_report_json={
                "passed": True,
                "violations": ["CONVERGENCE_TONE_REVIEW"],
                "repaired": True,
                "retry_count": 1,
                "model_used": "nvidia/nemotron-3.5-bolt-e4b",
                "fact_pack_digest": "0123456789abcdef",
            },
            created_at=datetime.now(UTC),
        ),
    ]
    captured_store: dict[uuid.UUID, CaseStudy] = {}

    async def _get_sess(
        _self: Any, sid: uuid.UUID, *, owner_user_id: uuid.UUID
    ) -> AiChatSession | None:
        return chat_sess if sid == sess_id and owner_user_id == user_id else None

    async def _list_msgs(
        _self: Any, *, chat_session_id: uuid.UUID, limit: int = 100
    ) -> list[AiChatMessage]:
        _ = (chat_session_id, limit)
        return messages

    async def _get_prof(
        _self: Any, pid: uuid.UUID, *, owner_user_id: uuid.UUID | None = None
    ) -> BirthProfile | None:
        _ = owner_user_id
        return profile if pid == profile_id else None

    async def _get_by_msg(_self: Any, _mid: uuid.UUID) -> CaseStudy | None:
        return None

    async def _create_case(_self: Any, **kwargs: Any) -> CaseStudy:
        row = CaseStudy(
            id=uuid.uuid4(), **kwargs, created_at=datetime.now(UTC), updated_at=datetime.now(UTC)
        )
        captured_store[row.id] = row
        return row

    monkeypatch.setattr(AiChatRepository, "get_session_by_id", _get_sess)
    monkeypatch.setattr(AiChatRepository, "list_messages", _list_msgs)
    monkeypatch.setattr(BirthProfileRepository, "get_by_id", _get_prof)
    monkeypatch.setattr(CaseStudyRepository, "get_by_source_message_id", _get_by_msg)
    monkeypatch.setattr(CaseStudyRepository, "create", _create_case)

    settings = Settings(
        _env_file=None,
        env="test",
        database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/taravya_test",
        redis_url="redis://127.0.0.1:6379/1",
        jwt_secret_key="test-jwt-secret-key-for-ai5-regression-suite-32chars",
        rate_limit_enabled=False,
    )

    class _NoOpDb:
        async def flush(self) -> None:
            return None

        async def commit(self) -> None:
            return None

    fact_builder = AiFactPackBuilder(
        session=_NoOpDb(),  # type: ignore[arg-type]
        redis=None,
        ephemeris=EphemerisEngine(EPHE_DIR),
        settings=settings,
    )
    from src.integrations.gemini_client import DeterministicStubEmbeddingProvider

    svc = CaseStudyService(
        embedding_provider=DeterministicStubEmbeddingProvider(),
        fact_pack_builder=fact_builder,
    )
    row, created = await svc.capture_from_chat_message(
        _NoOpDb(),  # type: ignore[arg-type]
        chat_session_id=sess_id,
        assistant_message_id=asst_msg_id,
        developer_user_id=user_id,
        developer_email="rohan@private.example",
    )
    assert created is True
    trace = row.signatures_json["error_trace"]
    assert trace["model_used"] == "nvidia/nemotron-3.5-bolt-e4b"
    assert trace["fact_pack_digest"] == "0123456789abcdef"
    assert trace["repaired"] is True
    assert trace["retry_count"] == 1
    assert trace["retrieved_rule_codes"] == [
        "vedic_d10_dasamsa_career_authority",
        "kp_10th_sublord_vocation",
    ]
    assert trace["specialist_stances"] == {"parashari": "mixed", "kp": "favorable"}
    captured_dumped = json.dumps(
        {
            "question_text": row.question_text,
            "ai_draft_text": row.ai_draft_text,
            "chart_summary_text": row.chart_summary_text,
            "signatures_json": row.signatures_json,
        }
    )
    for pii in ("Rohan", "Deshmukh", "Hyderabad", "1992-08-17", "05:45", "17.385"):
        assert pii not in captured_dumped

    # Digest is deterministic on anonymized pack & contains zero PII strings.
    raw_pack = await fact_builder.build(profile_id=profile_id, owner_user_id=user_id)
    assert len(compute_anonymized_fact_pack_digest(raw_pack)) == 16

    trace_payload = {
        "case_code": row.case_code,
        "title": row.title,
        "system": row.system,
        "domain": row.domain,
        "chart_summary_text": row.chart_summary_text,
        "question_text": row.question_text,
        "expert_correction_text": (
            "Cite BPHS Ch. 10 Verse 2 aside, Saturn in Aquarius supports gradual career authority "
            "after D-10 Dasamsa verification (contact rohan@private.example, date 1992-08-17)."
        ),
        "signatures_json": row.signatures_json,
    }
    golden_draft = build_golden_case_template(trace_payload)
    rule_draft = build_draft_rule_card_template(trace_payload)

    golden_dumped = json.dumps(golden_draft)
    rule_dumped = json.dumps(rule_draft)
    for pii in ("rohan@private.example", "Hyderabad", "1992-08-17", "05:45"):
        assert pii not in golden_dumped
        assert pii not in rule_dumped
    assert golden_draft["chart_spec"]["birth_date"] == "1990-01-01"
    assert golden_draft["_promotion_metadata"]["placeholder_chart_spec"] is True
    assert (
        validate_golden_fixture_integrity(
            {
                "reference_target_utc": "2026-12-10T12:00:00+00:00",
                "cases": [{**golden_draft, "expected_chart_facts": {}}],
            }
        )["verified"]
        is True
    )

    # Draft RuleCard validates strictly against RuleCard schema with honest provenance & stripped Ch./Verse.
    validated_card = RuleCard.model_validate(rule_draft)
    assert validated_card.provenance.status == "classical_principle"
    assert "Ch." not in validated_card.classical_synthesis
