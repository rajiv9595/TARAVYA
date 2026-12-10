"""Unit tests for AI Phase 3 Practice Vault, PII scrubber, DPO JSONL export, & Benchmarks."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

import httpx
import pytest
from scripts.benchmark_ai_council import run_full_benchmark
from src.api.dependencies import (
    get_ai_fact_pack_builder,
    get_app_settings,
    get_current_user,
    get_db_session,
)
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.core.config import Settings
from src.main import create_app
from src.models.ai_chat import AiChatMessage, AiChatSession
from src.models.ai_knowledge import CaseStudy
from src.models.birth_profile import BirthProfile
from src.models.user import User
from src.repositories.ai_chat_repo import AiChatRepository
from src.repositories.case_study_repo import CaseStudyRepository
from src.repositories.profile_repo import BirthProfileRepository
from src.services.ai_fact_pack import AiFactPackBuilder
from src.services.case_study_service import (
    anonymize_fact_pack_for_case_study,
    scrub_pii_from_text,
)

from tests.conftest import TEST_JWT_SECRET

EPHE_DIR = Path(__file__).resolve().parents[2] / "ephe"


def _dev_settings(*, dev_emails: list[str] | None = None) -> Settings:
    return Settings(
        _env_file=None,
        env="test",
        database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/taravya_test",
        redis_url="redis://127.0.0.1:6379/1",
        jwt_secret_key=TEST_JWT_SECRET,
        rate_limit_enabled=False,
        dev_emails=dev_emails or [],
    )


class _FakeDbSession:
    def __init__(self) -> None:
        self.commits = 0

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        self.commits += 1


@pytest.mark.unit
def test_pii_stripping_and_fact_pack_anonymizer_completeness() -> None:
    """Allowlist anonymizer and free-text scrubber remove all PII while keeping Jyotish math."""
    raw_pack: dict[str, Any] = {
        "engine_version": "1.8.0",
        "profile_id": "11111111-2222-3333-4444-555555555555",
        "profile_name": "Rajiv Medapati",
        "user_id": "99999999-8888-7777-6666-555555555555",
        "email": "rajiv@example.com",
        "birth_date": "1992-08-17",
        "birth_time": "05:45:00",
        "latitude": 16.9341,
        "longitude": 81.9552,
        "place_name": "Anaparthy, Andhra Pradesh",
        "iana_timezone": "Asia/Kolkata",
        "generated_utc": "2026-12-08T00:00:00+00:00",
        "ayanamsa": "lahiri",
        "parashari": {
            "lagna_rashi": "Taurus",
            "moon_rashi": "Sagittarius",
            "d9_lagna_rashi": "Pisces",
            "planets": {
                "venus": {
                    "sign": "Libra",
                    "whole_sign_house": 6,
                    "bhava_chalit_house": 6,
                    "degree_in_sign": 14.22,
                    "nakshatra": "Swati",
                    "pada": 3,
                    "is_retrograde": False,
                    "is_combust": False,
                    "dignity": "own_sign",
                    "d9_sign": "Aquarius",
                    "is_vargottama": False,
                }
            },
            "active_dasha": {
                "mahadasha": "Venus",
                "mahadasha_end_utc": "2035-08-17T00:00:00+00:00",
                "antardasha": "Jupiter",
                "pratyantardasha": "Mercury",
            },
            "key_yogas": [{"code": "gaja_kesari", "name": "Gaja Kesari Yoga", "strength": 0.9}],
            "ashtakavarga": {"sav_total": 337},
        },
        "kp": {
            "cusp_sub_lords": {"10": {"sign_lord": "Saturn", "sub_lord": "Mercury"}},
            "house_significators": {"10": ["Mercury"]},
        },
        "jaimini": {
            "atmakaraka": "Jupiter",
            "karakamsha_rashi": "Cancer",
            "active_chara_dasha": {"mahadasha_rashi": "Scorpio", "antardasha_rashi": "Pisces"},
        },
        "gochar": {
            "sade_sati": {"is_active": False, "phase": "none", "saturn_house_from_moon": 4},
        },
        "varshaphal": {
            "varsha_lagna_rashi": "Gemini",
            "muntha_house": 10,
            "varsheshwar": "Venus",
            "active_mudda_dasha": {"lord": "Jupiter"},
        },
        "doshas_and_remedies": {
            "doshas": [],
            "remedies": {"badhaka_house": 9, "badhaka_lord": "Saturn", "trikona_gemstones": []},
        },
    }

    anon = anonymize_fact_pack_for_case_study(raw_pack)
    dumped = json.dumps(anon)
    for forbidden in (
        "Rajiv",
        "Medapati",
        "rajiv@example.com",
        "1992-08-17",
        "05:45",
        "16.9341",
        "81.9552",
        "Anaparthy",
        "Asia/Kolkata",
        "11111111-2222-3333-4444-555555555555",
        "mahadasha_end_utc",
        "generated_utc",
    ):
        assert forbidden not in dumped
    assert anon["parashari"]["lagna_rashi"] == "Taurus"
    assert anon["parashari"]["active_dasha"]["mahadasha"] == "Venus"
    assert anon["varshaphal"]["varsheshwar"] == "Venus"

    dirty_text = (
        "Hi, I am Rajiv Medapati born on 1992-08-17 at 05:45 AM in Anaparthy, Andhra Pradesh "
        "(16.9341, 81.9552). Email me at rajiv@example.com or call +91-9876543210. "
        "My profile 11111111-2222-3333-4444-555555555555 has Taurus Lagna and Venus Mahadasha 2026-2027."
    )
    cleaned = scrub_pii_from_text(
        dirty_text,
        profile_name="Rajiv Medapati",
        location_name="Anaparthy, Andhra Pradesh",
        email="rajiv@example.com",
    )
    assert "Rajiv" not in cleaned
    assert "Medapati" not in cleaned
    assert "1992-08-17" not in cleaned
    assert "05:45" not in cleaned
    assert "Anaparthy" not in cleaned
    assert "16.9341" not in cleaned
    assert "rajiv@example.com" not in cleaned
    assert "9876543210" not in cleaned
    assert "11111111-2222-3333-4444-555555555555" not in cleaned
    # Preserves chart math & Dasha year spans intact
    assert "Taurus Lagna" in cleaned
    assert "Venus Mahadasha" in cleaned
    assert "2026-2027" in cleaned


@pytest.mark.unit
@pytest.mark.asyncio
async def test_dev_practice_vault_rbac_capture_curation_and_dpo_export(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise 403 RBAC, PII-stripped capture, idempotency, vector approval, and DPO JSONL."""
    dev_user = User(
        id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        email="dev@taravya.local",
        role="developer",
        is_active=True,
    )
    regular_user = User(
        id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        email="user@taravya.local",
        role="user",
        is_active=True,
    )
    dev_profile = BirthProfile(
        id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
        user_id=dev_user.id,
        name="Aarav Sharma",
        birth_date=date(1995, 5, 10),
        birth_time=time(8, 15, 0),
        latitude=17.3850,
        longitude=78.4867,
        iana_timezone="Asia/Kolkata",
        place_name="Hyderabad, Telangana",
        dst_ambiguity_policy="raise",
    )
    dev_session_id = uuid.UUID("44444444-4444-4444-4444-444444444444")
    foreign_session_id = uuid.UUID("55555555-5555-5555-5555-555555555555")
    user_msg_id = uuid.UUID("66666666-6666-6666-6666-666666666666")
    asst_msg_id = uuid.UUID("77777777-7777-7777-7777-777777777777")

    chat_sessions: dict[uuid.UUID, AiChatSession] = {
        dev_session_id: AiChatSession(
            id=dev_session_id,
            user_id=dev_user.id,
            profile_id=dev_profile.id,
            title="Career Check",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        ),
        foreign_session_id: AiChatSession(
            id=foreign_session_id,
            user_id=regular_user.id,
            profile_id=dev_profile.id,
            title="Private User Session",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        ),
    }
    chat_messages: list[AiChatMessage] = [
        AiChatMessage(
            id=user_msg_id,
            session_id=dev_session_id,
            role="user",
            content="I am Aarav Sharma from Hyderabad, born 1995-05-10 at 08:15 AM. How is my career?",
            created_at=datetime.now(UTC),
        ),
        AiChatMessage(
            id=asst_msg_id,
            session_id=dev_session_id,
            role="assistant",
            content="Aarav Sharma, your Taurus Lagna shows steady 10th house career rise.",
            emotion_state="calm_curious",
            domain="career",
            active_systems_json=[{"system": "parashari"}],
            cited_rules_json=[],
            verification_report_json={"passed": True},
            created_at=datetime.now(UTC),
        ),
    ]
    cases_store: dict[uuid.UUID, CaseStudy] = {}

    async def _get_sess(
        _self: Any, session_id: uuid.UUID, *, owner_user_id: uuid.UUID
    ) -> AiChatSession | None:
        s = chat_sessions.get(session_id)
        if s is not None and s.user_id == owner_user_id:
            return s
        return None

    async def _list_msgs(
        _self: Any, *, chat_session_id: uuid.UUID, limit: int = 100
    ) -> list[AiChatMessage]:
        _ = limit
        return [m for m in chat_messages if m.session_id == chat_session_id]

    async def _get_profile(
        _self: Any, profile_id: uuid.UUID, *, owner_user_id: uuid.UUID | None = None
    ) -> BirthProfile | None:
        if profile_id == dev_profile.id and (
            owner_user_id is None or owner_user_id == dev_profile.user_id
        ):
            return dev_profile
        return None

    async def _get_case(_self: Any, case_id: uuid.UUID) -> CaseStudy | None:
        return cases_store.get(case_id)

    async def _get_case_by_code(_self: Any, code: str) -> CaseStudy | None:
        return next((c for c in cases_store.values() if c.case_code == code), None)

    async def _get_case_by_msg(_self: Any, msg_id: uuid.UUID) -> CaseStudy | None:
        return next((c for c in cases_store.values() if c.source_message_id == msg_id), None)

    async def _create_case(_self: Any, **kwargs: Any) -> CaseStudy:
        row = CaseStudy(
            id=uuid.uuid4(),
            case_code=kwargs["case_code"],
            title=kwargs["title"],
            system=kwargs["system"],
            domain=kwargs["domain"],
            chart_summary_text=kwargs["chart_summary_text"],
            question_text=kwargs["question_text"],
            ai_draft_text=kwargs["ai_draft_text"],
            expert_correction_text=kwargs["expert_correction_text"],
            outcome_notes=kwargs["outcome_notes"],
            rating=kwargs.get("rating"),
            signatures_json=kwargs.get("signatures_json") or {},
            source_reference=kwargs.get("source_reference", ""),
            status=kwargs["status"],
            embedding=kwargs.get("embedding"),
            embedding_model=kwargs.get("embedding_model"),
            source_session_id=kwargs.get("source_session_id"),
            source_message_id=kwargs.get("source_message_id"),
            approved_by_user_id=kwargs.get("approved_by_user_id"),
            approved_at=kwargs.get("approved_at"),
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        cases_store[row.id] = row
        return row

    async def _save_case(_self: Any, row: CaseStudy) -> CaseStudy:
        row.updated_at = datetime.now(UTC)
        cases_store[row.id] = row
        return row

    async def _list_cases(_self: Any, **kwargs: Any) -> tuple[list[CaseStudy], int]:
        items = list(cases_store.values())
        if kwargs.get("status"):
            items = [c for c in items if c.status == kwargs["status"]]
        if kwargs.get("domain"):
            items = [c for c in items if c.domain == kwargs["domain"]]
        return items, len(items)

    async def _list_dpo(
        _self: Any, *, status: str = "approved", domain: str | None = None
    ) -> list[CaseStudy]:
        return [
            c
            for c in cases_store.values()
            if c.status == status
            and (domain is None or c.domain == domain)
            and bool(c.expert_correction_text.strip())
        ]

    async def _count_cases(_self: Any) -> dict[str, int]:
        rows = list(cases_store.values())
        return {
            "total": len(rows),
            "draft": sum(1 for r in rows if r.status == "draft"),
            "approved": sum(1 for r in rows if r.status == "approved"),
            "archived": sum(1 for r in rows if r.status == "archived"),
            "indexed_approved": sum(
                1 for r in rows if r.status == "approved" and r.embedding is not None
            ),
            "dpo_ready": sum(
                1 for r in rows if r.status == "approved" and bool(r.expert_correction_text.strip())
            ),
        }

    monkeypatch.setattr(AiChatRepository, "get_session_by_id", _get_sess)
    monkeypatch.setattr(AiChatRepository, "list_messages", _list_msgs)
    monkeypatch.setattr(BirthProfileRepository, "get_by_id", _get_profile)
    monkeypatch.setattr(CaseStudyRepository, "get_by_id", _get_case)
    monkeypatch.setattr(CaseStudyRepository, "get_by_case_code", _get_case_by_code)
    monkeypatch.setattr(CaseStudyRepository, "get_by_source_message_id", _get_case_by_msg)
    monkeypatch.setattr(CaseStudyRepository, "create", _create_case)
    monkeypatch.setattr(CaseStudyRepository, "save", _save_case)
    monkeypatch.setattr(CaseStudyRepository, "list_case_studies", _list_cases)
    monkeypatch.setattr(CaseStudyRepository, "list_for_dpo_export", _list_dpo)
    monkeypatch.setattr(CaseStudyRepository, "count_status_breakdown", _count_cases)

    settings = _dev_settings(dev_emails=["dev@taravya.local"])
    app = create_app(settings)
    fake_db = _FakeDbSession()
    ephemeris = EphemerisEngine(EPHE_DIR)
    fact_builder = AiFactPackBuilder(
        session=fake_db,  # type: ignore[arg-type]
        redis=None,
        ephemeris=ephemeris,
        settings=settings,
    )

    async def _db_override() -> AsyncIterator[Any]:
        yield fake_db

    app.dependency_overrides[get_app_settings] = lambda: settings
    app.dependency_overrides[get_db_session] = _db_override
    app.dependency_overrides[get_ai_fact_pack_builder] = lambda: fact_builder

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Non-developer rejected with 403 FORBIDDEN across all /dev/case-studies* routes
        app.dependency_overrides[get_current_user] = lambda: regular_user
        for method, path, body in (
            ("GET", "/api/v1/dev/case-studies", None),
            (
                "POST",
                "/api/v1/dev/case-studies/capture",
                {"session_id": str(dev_session_id), "message_id": str(asst_msg_id)},
            ),
            (
                "POST",
                "/api/v1/dev/case-studies",
                {
                    "case_code": "c1",
                    "title": "Test Case",
                    "chart_summary_text": "Lagna Taurus",
                    "question_text": "Career?",
                },
            ),
            ("PATCH", f"/api/v1/dev/case-studies/{uuid.uuid4()}", {"status": "approved"}),
            ("GET", "/api/v1/dev/case-studies/export/dpo", None),
        ):
            res = await client.request(method, path, json=body)
            assert res.status_code == 403
            assert res.json()["error"]["code"] == "FORBIDDEN"

        # 2. Switch to authorized developer
        app.dependency_overrides[get_current_user] = lambda: dev_user

        # Cannot capture another user's private session -> 404
        foreign_cap = await client.post(
            "/api/v1/dev/case-studies/capture",
            json={"session_id": str(foreign_session_id), "message_id": str(asst_msg_id)},
        )
        assert foreign_cap.status_code == 404

        # Capture owned consultation turn -> 201 + PII completely stripped
        cap1 = await client.post(
            "/api/v1/dev/case-studies/capture",
            json={"session_id": str(dev_session_id), "message_id": str(asst_msg_id)},
        )
        assert cap1.status_code == 201
        captured = cap1.json()
        assert captured["status"] == "draft"
        assert captured["has_embedding"] is False
        serialized_all = json.dumps(captured)
        for pii_tok in ("Aarav", "Sharma", "Hyderabad", "1995-05-10", "08:15", "17.385"):
            assert pii_tok not in serialized_all
        assert "10th" in captured["ai_draft_text"] or "career" in captured["question_text"].lower()

        # Re-capturing identical source_message_id -> 200 idempotent return
        cap2 = await client.post(
            "/api/v1/dev/case-studies/capture",
            json={"session_id": str(dev_session_id), "message_id": str(asst_msg_id)},
        )
        assert cap2.status_code == 200
        assert cap2.json()["id"] == captured["id"]

        # Empty approved export when no approved record has expert_correction_text
        empty_dpo = await client.get("/api/v1/dev/case-studies/export/dpo")
        assert empty_dpo.status_code == 200
        assert empty_dpo.text.strip() == ""
        assert empty_dpo.headers.get("X-DPO-Record-Count") == "0"

        # Create manual case study with empty expert_correction_text (must be skipped by DPO export)
        no_corr = await client.post(
            "/api/v1/dev/case-studies",
            json={
                "case_code": "manual_no_correction",
                "title": "Approved Without Correction",
                "system": "vedic",
                "domain": "career",
                "chart_summary_text": "Lagna: Aries | Moon: Leo",
                "question_text": "Job change?",
                "ai_draft_text": "Draft text.",
                "expert_correction_text": "   ",
                "status": "approved",
            },
        )
        assert no_corr.status_code == 201
        assert no_corr.json()["has_embedding"] is True

        # Expert grades & approves captured case with correction -> vector indexed + DPO exportable
        case_id = captured["id"]
        patch_res = await client.patch(
            f"/api/v1/dev/case-studies/{case_id}",
            json={
                "expert_correction_text": (
                    "For Taurus Lagna, Venus in Libra activates strong 6th house service excellence."
                ),
                "outcome_notes": "Confirmed promotion within 4 months.",
                "rating": 5,
                "status": "approved",
            },
        )
        assert patch_res.status_code == 200
        patched = patch_res.json()
        assert patched["status"] == "approved"
        assert patched["has_embedding"] is True
        assert patched["rating"] == 5

        # Export DPO JSONL -> strictly includes the approved case with non-empty chosen correction
        dpo_res = await client.get("/api/v1/dev/case-studies/export/dpo")
        assert dpo_res.status_code == 200
        assert dpo_res.headers.get("X-DPO-Record-Count") == "1"
        lines = [line for line in dpo_res.text.strip().splitlines() if line.strip()]
        assert len(lines) == 1
        dpo_row = json.loads(lines[0])
        assert set(dpo_row.keys()) >= {"id", "domain", "prompt", "chosen", "rejected", "metadata"}
        assert dpo_row["id"] == case_id
        assert "Aarav" not in json.dumps(dpo_row)
        assert "Venus in Libra" in dpo_row["chosen"]
        assert dpo_row["metadata"]["rating"] == 5

        # Demoting back to archived clears embedding cleanly
        arch_res = await client.patch(
            f"/api/v1/dev/case-studies/{case_id}",
            json={"status": "archived"},
        )
        assert arch_res.status_code == 200
        assert arch_res.json()["has_embedding"] is False


@pytest.mark.unit
@pytest.mark.asyncio
async def test_offline_journal_benchmark_harness_targets() -> None:
    """Journal benchmark harness achieves Phase 4 verifier, ablation & convergence targets."""
    report = await run_full_benchmark()
    verifier = report["symbolic_verifier"]
    retrieval = report["retrieval_comparison"]
    node0 = report["node0_routing_and_safety"]
    convergence = report["convergence_testbed"]

    assert verifier["checks_per_audit"] == 12
    assert verifier["adversarial_total"] >= 25
    assert verifier["antardasha_adversarial_total"] >= 3
    assert verifier["antardasha_detected_count"] == verifier["antardasha_adversarial_total"]
    assert verifier["detection_rate_pct"] == 100.0
    assert verifier["auto_repair_rate_pct"] == 100.0
    assert verifier["false_positive_rate_pct"] == 0.0

    assert retrieval["corpus_size"] >= 38
    assert retrieval["query_count"] >= 24
    assert set(retrieval["by_bucket"].keys()) >= {
        "A_lexical_jargon",
        "B_colloquial_semantic",
        "C_hybrid_multiconstraint",
    }
    modes = retrieval["modes"]
    assert modes["hybrid_rrf"]["recall_at_5_pct"] >= modes["dense_only"]["recall_at_5_pct"]
    assert modes["hybrid_rrf"]["recall_at_5_pct"] > modes["lexical_only"]["recall_at_5_pct"]
    assert modes["hybrid_rrf"]["mrr_at_5"] >= modes["dense_only"]["mrr_at_5"]
    assert modes["hybrid_rrf"]["ndcg_at_5"] >= modes["dense_only"]["ndcg_at_5"]
    assert node0["accuracy_pct"] == 100.0
    assert convergence["total_charts"] == 4
    assert convergence["verified_count"] == 4
    assert convergence["pass_rate_pct"] == 100.0
