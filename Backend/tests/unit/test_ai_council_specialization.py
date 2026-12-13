"""Unit tests for Milestone AI-3 Council Specialization, Conflict Synthesis & NIM Parity."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

import httpx
import pytest
from src.ai_council.graph import NeuroSymbolicCouncilService
from src.ai_council.nodes import (
    _build_conflict_synthesis_brief,
    _coerce_str_list,
    _detect_greeting_kind,
    _filter_rules_for_specialist,
)
from src.ai_council.verifier import verify_and_repair_response
from src.api.schemas.ai_astrologer import ConsultRequest, SpecialistSummarySchema
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.core.config import Settings
from src.integrations.gemini_client import (
    DeterministicStubEmbeddingProvider,
    DeterministicStubLLMProvider,
)
from src.integrations.openai_compat_client import OpenAICompatibleLLMProvider
from src.models.ai_knowledge import AstrologicalRule
from src.models.birth_profile import BirthProfile
from src.repositories.case_study_repo import CaseStudyRepository, SimilarCaseStudyCandidate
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


class _DummySession:
    async def flush(self) -> None:
        return None


def _sample_fact_pack() -> dict[str, Any]:
    return {
        "engine_version": "1.8.0",
        "parashari": {
            "lagna_rashi": "Taurus",
            "moon_rashi": "Sagittarius",
            "d9_lagna_rashi": "Pisces",
            "d10_lagna_rashi": "Capricorn",
            "houses": {
                "1": {"sign": "Taurus", "lord": "Venus", "occupants": []},
                "7": {"sign": "Scorpio", "lord": "Mars", "occupants": ["Saturn"]},
                "10": {"sign": "Aquarius", "lord": "Saturn", "occupants": []},
            },
            "planets": {
                "jupiter": {
                    "sign": "Capricorn",
                    "whole_sign_house": 9,
                    "d9_sign": "Cancer",
                    "d10_sign": "Sagittarius",
                    "dignity": "debilitated",
                    "is_vargottama": False,
                    "neecha_bhanga": {
                        "is_cancelled": True,
                        "reasons": ["Dispositor Saturn occupies Kendra from Lagna"],
                    },
                },
                "venus": {
                    "sign": "Libra",
                    "whole_sign_house": 6,
                    "d9_sign": "Libra",
                    "d10_sign": "Taurus",
                    "dignity": "moolatrikona",
                    "is_vargottama": True,
                    "neecha_bhanga": {"is_cancelled": False, "reasons": []},
                },
            },
            "active_dasha": {
                "mahadasha": "Venus",
                "antardasha": "Jupiter",
                "pratyantardasha": "Mercury",
                "antardasha_end_utc": "2027-03-01T00:00:00+00:00",
                "next_antardasha": {"lord": "Saturn", "start_utc": "2027-03-01T00:00:00+00:00"},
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
            "house_significator_tiers": {
                "10": {"level_a": ["Mercury"], "level_b": [], "level_c": ["Saturn"], "level_d": []}
            },
        },
        "jaimini": {
            "atmakaraka": "Jupiter",
            "amatyakaraka": "Saturn",
            "darakaraka": "Venus",
            "karakamsha_rashi": "Cancer",
            "arudha_lagna_rashi": "Capricorn",
            "upapada_lagna_rashi": "Capricorn",
            "rashi_aspects": {"Capricorn": ["Taurus", "Leo"]},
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
            "doshas": [
                {
                    "code": "manglik",
                    "name": "Manglik Dosha",
                    "is_present": True,
                    "is_effective": False,
                    "severity": "partial",
                    "triggers": ["Mars in H8 from Moon"],
                    "cancellation_reasons": ["Benefic Jupiter aspects Mars"],
                }
            ],
            "remedies": {"trikona_gemstones": [], "planet_remedies": {}},
        },
    }


@pytest.mark.unit
def test_system_scoped_rule_filtering_never_pads_non_empty_buckets() -> None:
    """KP/Jaimini specialists receive strictly scoped rules without cross-system padding."""
    mixed_rules = [
        {"rule_code": "p1", "system": "vedic", "sub_system": "parashari", "title": "Parashari 1"},
        {"rule_code": "d1", "system": "vedic", "sub_system": "dosha", "title": "Dosha 1"},
        {"rule_code": "k1", "system": "kp", "sub_system": "kp", "title": "KP Career"},
        {"rule_code": "j1", "system": "vedic", "sub_system": "jaimini", "title": "Jaimini AK"},
        {"rule_code": "g1", "system": "vedic", "sub_system": "gochar", "title": "Double Transit"},
        {"rule_code": "m1", "system": "general", "sub_system": "muhurta", "title": "Uttama Seal"},
    ]

    kp_scoped = _filter_rules_for_specialist("kp", mixed_rules, max_rules=4)
    assert [r["rule_code"] for r in kp_scoped] == ["k1"]

    jaimini_scoped = _filter_rules_for_specialist("jaimini", mixed_rules, max_rules=4)
    assert [r["rule_code"] for r in jaimini_scoped] == ["j1"]

    parashari_scoped = _filter_rules_for_specialist("parashari", mixed_rules, max_rules=4)
    assert [r["rule_code"] for r in parashari_scoped] == ["p1", "d1"]

    gochar_scoped = _filter_rules_for_specialist("gochar_varshaphal", mixed_rules, max_rules=4)
    assert [r["rule_code"] for r in gochar_scoped] == ["g1", "m1"]

    # Empty scoped bucket falls back cleanly without crashing
    no_jaimini_rules = [r for r in mixed_rules if r["sub_system"] != "jaimini"]
    fallback_jaimini = _filter_rules_for_specialist("jaimini", no_jaimini_rules, max_rules=4)
    assert len(fallback_jaimini) >= 1 and len(fallback_jaimini) <= 2


@pytest.mark.unit
def test_coerce_str_list_and_backward_compatible_schema() -> None:
    """String-or-list normalization supports NIM formatting quirks and keeps schemas additive."""
    assert _coerce_str_list("- First cancellation\n• Second Bhanga; Third cushion") == [
        "First cancellation",
        "Second Bhanga",
        "Third cushion",
    ]
    legacy = SpecialistSummarySchema(
        system="parashari",
        stance="favorable",
        key_findings="Strong 10th house.",
        timing_window="Venus-Jupiter",
        cited_facts=["Lagna: Taurus"],
        cited_rule_ids=["vedic_dharma_karmadhipati"],
        confidence=0.88,
    )
    assert legacy.cancellations_applied == []
    assert legacy.tensions_and_caveats == []


@pytest.mark.unit
def test_conflict_synthesis_brief_surfaces_divergence_bhanga_and_rule_notes() -> None:
    """Conflict synthesis captures opposing stances, Bhangas, and rule guidance cleanly."""
    fact_pack = _sample_fact_pack()
    opinions = [
        {"system": "parashari", "stance": "favorable"},
        {"system": "kp", "stance": "challenging"},
        {"system": "jaimini", "stance": "mixed"},
    ]
    cited_rules = [
        {
            "rule_code": "vedic_neecha_bhanga_raja_yoga",
            "cancellations": ["Dispositor Saturn in Kendra"],
            "conflict_notes": "Explain initial challenge before uplift.",
            "remedy_or_guidance": {
                "guidance": "Practice patience and skill-building.",
                "gemstone_guardrail": "Prefer Mantra over stones for debilitated planets.",
            },
            "provenance": {"status": "classical_principle"},
        }
    ]
    brief = _build_conflict_synthesis_brief(
        opinions=opinions, fact_pack=fact_pack, cited_rules=cited_rules
    )
    assert brief["has_divergence"] is True
    assert brief["has_conflict_synthesis"] is True
    assert brief["stance_spread"] == {
        "parashari": "favorable",
        "kp": "challenging",
        "jaimini": "mixed",
    }
    contrasts_text = " ".join(brief["fact_pack_contrasts"])
    assert "Neecha Bhanga" in contrasts_text
    assert "Vargottama" in contrasts_text
    assert "Manglik Dosha is cancelled" in contrasts_text
    assert "Saturn" in contrasts_text
    assert len(brief["rule_guidance_highlights"]) == 1
    assert brief["rule_guidance_highlights"][0]["provenance_status"] == "classical_principle"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_council_specialization_rubrics_and_zero_extra_calls_on_standard_turns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Specialists get system-specific rubrics + scoped rules; Judge gets conflict_synthesis."""
    now = datetime.now(UTC)
    rule_specs = [
        ("00000000-0000-0000-0000-000000000011", "parashari_career", "vedic", "parashari"),
        ("00000000-0000-0000-0000-000000000012", "kp_career", "kp", "kp"),
        ("00000000-0000-0000-0000-000000000013", "jaimini_amk", "vedic", "jaimini"),
        ("00000000-0000-0000-0000-000000000014", "gochar_dt", "vedic", "gochar"),
    ]
    rules_map: dict[uuid.UUID, AstrologicalRule] = {}
    for uid_str, code, sys_name, sub_sys in rule_specs:
        uid = uuid.UUID(uid_str)
        rules_map[uid] = AstrologicalRule(
            id=uid,
            rule_code=code,
            system=sys_name,
            domain="career",
            title=f"Rule {code}",
            condition_json={
                "sub_system": sub_sys,
                "triggers": {"sub_system": sub_sys},
                "cancellations": [f"{sub_sys} mitigation"],
                "conflict_notes": f"{sub_sys} reconciliation note",
                "remedy_or_guidance": {"tone": "non_alarmist", "guidance": "Steady effort."},
                "provenance": {"status": "classical_principle", "tradition": "Classical"},
            },
            effect_text=f"Classical effect for {code}.",
            source_book="Classical Compendium",
            source_reference="Classical Principle",
            confidence=0.9,
            status="approved",
            created_at=now,
            updated_at=now,
        )

    async def _fake_dense(_self: Any, **_kwargs: Any) -> list[DenseRuleCandidate]:
        return [
            DenseRuleCandidate(rule_id=uid, cosine_distance=0.1 + i * 0.02, cosine_similarity=0.9)
            for i, uid in enumerate(rules_map)
        ]

    async def _fake_sparse(_self: Any, **_kwargs: Any) -> list[SparseRuleCandidate]:
        return [SparseRuleCandidate(rule_id=uid, bm25_score=0.8) for uid in rules_map]

    async def _fake_many(_self: Any, ids: list[uuid.UUID]) -> dict[uuid.UUID, AstrologicalRule]:
        return {rid: rules_map[rid] for rid in ids if rid in rules_map}

    async def _fake_analog(_self: Any, **_kwargs: Any) -> list[SimilarCaseStudyCandidate]:
        return []

    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_dense_candidates", _fake_dense)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_sparse_candidates", _fake_sparse)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_many_by_ids", _fake_many)
    monkeypatch.setattr(CaseStudyRepository, "search_similar_approved", _fake_analog)

    spy_calls: list[dict[str, Any]] = []
    base_stub = DeterministicStubLLMProvider()

    class _SpyProvider:
        model_name = base_stub.model_name

        async def generate_json(self, **kwargs: Any) -> dict[str, Any]:
            spy_calls.append({"op": "json", **kwargs})
            return await base_stub.generate_json(**kwargs)

        async def generate_text(self, **kwargs: Any) -> str:
            spy_calls.append({"op": "text", **kwargs})
            return await base_stub.generate_text(**kwargs)

    council = NeuroSymbolicCouncilService(
        session=_DummySession(),  # type: ignore[arg-type]
        llm_provider=_SpyProvider(),
        rag_service=HybridRAGService(embedding_provider=DeterministicStubEmbeddingProvider()),
    )
    res = await council.consult(
        profile_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_message="How is my career growth and promotion outlook this year?",
        fact_pack=_sample_fact_pack(),
    )

    assert res.verification_report["passed"] is True
    assert len(res.specialist_summaries) == 4
    for op in res.specialist_summaries:
        assert isinstance(op["cancellations_applied"], list) and op["cancellations_applied"]
        assert isinstance(op["tensions_and_caveats"], list) and op["tensions_and_caveats"]

    # Standard turn calls: 1 router + 4 specialists + 1 judge = 6 calls (zero extra LLM call)
    assert len(spy_calls) == 6

    judge_calls = [c for c in spy_calls if c["op"] == "text"]
    assert len(judge_calls) == 1
    judge_prompt = judge_calls[0]["system_prompt"]
    assert "Executive Consultation Format" not in judge_prompt
    assert "Never use a fixed consultation template" in judge_prompt
    assert "RESPONSE_PROFILE: depth=balanced, style=conversational." in judge_prompt
    assert "Do not introduce gemstones, Mantra, Daan" in judge_prompt

    spec_calls = [c for c in spy_calls if c["op"] == "json" and "SPECIALIST_" in c["system_prompt"]]
    assert len(spec_calls) == 4
    for call in spec_calls:
        sp = call["system_prompt"]
        payload = json.loads(
            call["user_prompt"].replace("<COUNCIL_INPUT>", "").replace("</COUNCIL_INPUT>", "")
        )
        codes = [r["rule_code"] for r in payload["cited_rules"]]
        if "SPECIALIST_KP" in sp:
            assert "KP STELLAR RUBRIC" in sp
            assert codes == ["kp_career"]
        elif "SPECIALIST_JAIMINI" in sp:
            assert "JAIMINI SUTRAS RUBRIC" in sp
            assert codes == ["jaimini_amk"]
        elif "SPECIALIST_PARASHARI" in sp:
            assert "PARASHARI RUBRIC" in sp
            assert codes == ["parashari_career"]
        elif "SPECIALIST_GOCHAR_VARSHAPHAL" in sp:
            assert "GOCHAR, VARSHAPHAL & MUHURTA RUBRIC" in sp
            assert codes == ["gochar_dt"]

    judge_call = next(c for c in spy_calls if c["op"] == "text")
    judge_input = json.loads(
        judge_call["user_prompt"].replace("<COUNCIL_INPUT>", "").replace("</COUNCIL_INPUT>", "")
    )
    assert "conflict_synthesis" in judge_input
    assert judge_input["conflict_synthesis"]["has_conflict_synthesis"] is True


@pytest.mark.unit
@pytest.mark.asyncio
async def test_post_cache_muhurta_context_and_verifier_zero_false_positives(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Post-cache Sumuhurtam context leaves natal cache clean & Muhurta Lagna triggers 0 false positives."""
    # 1. Greeting check treats Muhurta phrases as substantive, not conversational filler
    assert _detect_greeting_kind("Explain Sumuhurtam", None) is None
    assert _detect_greeting_kind("What is Panchaka Rahita?", None) is None

    # 2. Request schema validates bounded MuhurtaContextSchema cleanly
    req = ConsultRequest(
        message="Why is this window Uttama for my housewarming?",
        muhurta_context={
            "event_type": "griha_pravesh",
            "window_start_local": "2026-05-04 07:15",
            "window_end_local": "2026-05-04 08:45",
            "priest_tier": "uttama",
            "muhurta_lagna": "Vrishabha",
            "auspicious_highlights": ["Rohini Nakshatra", "Empty 8th House (Ashtama Shuddhi)"],
            "methodology_stamp": "Telugu Amanta Purohita v1",
        },
    )
    assert req.muhurta_context is not None and req.muhurta_context.priest_tier == "uttama"

    # 3. AiFactPackBuilder attaches muhurta AFTER Redis write/read so natal cache stays pure
    profile_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    fake_profile = BirthProfile(
        id=profile_id,
        user_id=owner_id,
        name="Test Native",
        birth_date=date(1995, 4, 12),
        birth_time=time(10, 30, 0),
        latitude=16.5062,
        longitude=80.6480,
        iana_timezone="Asia/Kolkata",
        dst_ambiguity_policy="raise",
    )

    async def _fake_get_by_id(
        _self: Any, _pid: uuid.UUID, owner_user_id: uuid.UUID
    ) -> BirthProfile | None:
        return fake_profile if owner_user_id == owner_id else None

    monkeypatch.setattr(BirthProfileRepository, "get_by_id", _fake_get_by_id)

    class _FakeRedis:
        def __init__(self) -> None:
            self.store: dict[str, str] = {}

        async def get(self, key: str) -> str | None:
            return self.store.get(key)

        async def set(self, key: str, val: str, ex: int | None = None) -> None:
            _ = ex
            self.store[key] = val

    fake_redis = _FakeRedis()
    builder = AiFactPackBuilder(
        session=_DummySession(),  # type: ignore[arg-type]
        redis=fake_redis,  # type: ignore[arg-type]
        ephemeris=EphemerisEngine(EPHE_DIR),
        settings=Settings(
            _env_file=None,
            env="test",
            database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/taravya_test",
            redis_url="redis://127.0.0.1:6379/1",
            jwt_secret_key=TEST_JWT_SECRET,
        ),
    )
    pack_with_muhurta = await builder.build(
        profile_id=profile_id,
        owner_user_id=owner_id,
        muhurta_context=req.muhurta_context.model_dump(exclude_none=True),
    )
    assert "muhurta" in pack_with_muhurta
    assert pack_with_muhurta["muhurta"]["priest_tier"] == "uttama"
    # Stored Redis JSON must NEVER contain transient muhurta payload
    assert len(fake_redis.store) == 1
    cached_json = json.loads(next(iter(fake_redis.store.values())))
    assert "muhurta" not in cached_json

    # 4. Critical Verifier Guard: Electional Muhurta Lagna differing from Natal Lagna causes 0 false positives
    natal_pack = _sample_fact_pack()  # Natal Lagna = Taurus
    natal_pack["muhurta"] = req.muhurta_context.model_dump(exclude_none=True)

    muhurta_explanation = (
        "Your natal Lagna is Taurus, and for this Sumuhurtam window, Sagittarius Muhurta Lagna rises "
        "cleanly with Ashtama Shuddhi. In this Sumuhurtam chart, Mars occupies the 10th house while "
        "Muhurta Lagna is Aries on the backup slot—both earn calm Uttama approval under Telugu Amanta."
    )
    clean_audit = verify_and_repair_response(muhurta_explanation, natal_pack, apply_repair=False)
    assert clean_audit.passed is True
    assert clean_audit.violations == []

    # True natal Lagna fabrication must still be caught!
    bad_audit = verify_and_repair_response(
        "Your natal Lagna is Sagittarius for this Sumuhurtam.", natal_pack, apply_repair=False
    )
    assert bad_audit.passed is False
    assert any("LAGNA_SIGN_MISMATCH" in v for v in bad_audit.violations)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_openai_compat_short_prose_retry_and_null_content_failover() -> None:
    """OpenAICompatibleLLMProvider honors min_output_chars with 1 retry and handles null content."""
    calls: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        calls.append(body)
        model = body["model"]

        if model == "nvidia/nemotron-short-then-full":
            if len(calls) == 1:
                return httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": "Too short."}}]},
                )
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    "Your Taurus Lagna chart shows active Venus-Jupiter momentum with strong "
                                    "D-9 and D-10 reinforcement, balancing current operational pacing cleanly."
                                )
                            }
                        }
                    ]
                },
            )

        if model == "nvidia/null-reasoning-only":
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": None,
                                "reasoning_content": "Internal trace cut off before output",
                            }
                        }
                    ]
                },
            )

        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": "Recovered from second fallback model cleanly."}}
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        # 1) Short output triggers exactly 1 bounded retry with >= 8192 max_tokens
        provider_retry = OpenAICompatibleLLMProvider(
            base_url="https://integrate.api.nvidia.com/v1",
            api_key="nvapi-test",
            models=["nvidia/nemotron-short-then-full"],
            http_client=client,
        )
        out = await provider_retry.generate_text(
            system_prompt="JUDGE",
            user_prompt="Analyze career",
            max_output_tokens=2048,
            min_output_chars=120,
        )
        assert len(calls) == 2
        assert calls[1]["max_tokens"] == 8192
        assert len(out) >= 120

        # 2) Null content with reasoning_content triggers clean model failover
        calls.clear()
        provider_failover = OpenAICompatibleLLMProvider(
            base_url="https://integrate.api.nvidia.com/v1",
            api_key="nvapi-test",
            models=["nvidia/null-reasoning-only", "meta/llama-3.3-70b-instruct"],
            http_client=client,
        )
        recovered = await provider_failover.generate_text(
            system_prompt="JUDGE",
            user_prompt="Analyze marriage",
        )
        assert recovered == "Recovered from second fallback model cleanly."
        assert provider_failover.last_used_model == "meta/llama-3.3-70b-instruct"
