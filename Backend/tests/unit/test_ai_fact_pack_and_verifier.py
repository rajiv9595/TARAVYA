"""Unit tests for Verified Chart Fact-Pack Builder, Convergence math & Symbolic Verifier."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

import pytest
from redis.exceptions import RedisError
from src.ai_council.verifier import compute_convergence_score, verify_and_repair_response
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.core.config import Settings
from src.core.exceptions import NotFoundError
from src.models.birth_profile import BirthProfile
from src.repositories.profile_repo import BirthProfileRepository
from src.services.ai_fact_pack import AiFactPackBuilder

from tests.conftest import TEST_JWT_SECRET

EPHE_DIR = Path(__file__).resolve().parents[2] / "ephe"


class _FakeSession:
    pass


class _FakeRedis:
    def __init__(self, *, fail: bool = False) -> None:
        self.store: dict[str, str] = {}
        self.fail = fail

    async def get(self, key: str) -> str | None:
        if self.fail:
            raise RedisError("redis get unavailable")
        return self.store.get(key)

    async def set(self, key: str, value: str, *, ex: int | None = None) -> bool:
        _ = ex
        if self.fail:
            raise RedisError("redis set unavailable")
        self.store[key] = value
        return True


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        env="test",
        database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/taravya_test",
        redis_url="redis://127.0.0.1:6379/1",
        jwt_secret_key=TEST_JWT_SECRET,
        rate_limit_enabled=False,
    )


def _sample_profile(owner_id: uuid.UUID) -> BirthProfile:
    return BirthProfile(
        id=uuid.UUID("55555555-5555-5555-5555-555555555555"),
        user_id=owner_id,
        name="Anaparthy Native",
        birth_date=date(2005, 8, 17),
        birth_time=time(0, 2, 0),
        latitude=16.9341,
        longitude=81.9552,
        iana_timezone="Asia/Kolkata",
        place_name="Anaparthy",
        dst_ambiguity_policy="raise",
    )


@pytest.mark.unit
@pytest.mark.asyncio
async def test_fact_pack_builder_enforces_idor_and_builds_all_sections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AiFactPackBuilder enforces owner 404 IDOR check, uses Redis L1, and builds 5+ systems."""
    owner_id = uuid.UUID("11111111-1111-1111-1111-111111111111")
    foreign_id = uuid.UUID("99999999-9999-9999-9999-999999999999")
    profile = _sample_profile(owner_id)

    async def _get_by_id(
        _self: Any,
        profile_id: uuid.UUID,
        *,
        owner_user_id: uuid.UUID | None = None,
    ) -> BirthProfile | None:
        if profile_id == profile.id and (owner_user_id is None or owner_user_id == owner_id):
            return profile
        return None

    monkeypatch.setattr(BirthProfileRepository, "get_by_id", _get_by_id)

    ephemeris = EphemerisEngine(EPHE_DIR)
    fake_redis = _FakeRedis()
    builder = AiFactPackBuilder(
        session=_FakeSession(),  # type: ignore[arg-type]
        redis=fake_redis,  # type: ignore[arg-type]
        ephemeris=ephemeris,
        settings=_settings(),
        compute_semaphore=asyncio.Semaphore(4),
    )

    with pytest.raises(NotFoundError) as exc_info:
        await builder.build(profile_id=profile.id, owner_user_id=foreign_id)
    assert exc_info.value.code == "PROFILE_NOT_FOUND"

    target_dt = datetime(2026, 6, 15, 10, 30, 0, tzinfo=UTC)
    pack = await builder.build(
        profile_id=profile.id,
        owner_user_id=owner_id,
        target_utc=target_dt,
        kp_horary_number=108,
    )

    assert pack["engine_version"] == "1.8.1"
    assert pack["parashari"]["lagna_rashi"] == "Taurus"
    assert pack["parashari"]["moon_rashi"] == "Sagittarius"
    assert pack["parashari"]["d10_lagna_rashi"] is not None
    assert {"vara", "tithi", "nakshatra", "yoga"}.issubset(
        pack["parashari"]["birth_panchang"].keys()
    )
    assert len(pack["parashari"]["houses"]) == 12
    assert pack["parashari"]["houses"]["1"]["sign"] == "Taurus"
    assert pack["parashari"]["houses"]["1"]["lord"] == "Venus"
    assert pack["parashari"]["houses"]["10"]["sign"] == "Aquarius"
    assert pack["parashari"]["houses"]["10"]["lord"] == "Saturn"
    sun_pack = pack["parashari"]["planets"]["sun"]
    assert sun_pack["d9_house"] is not None
    assert sun_pack["d10_sign"] is not None
    assert sun_pack["d10_house"] is not None
    assert "neecha_bhanga" in sun_pack
    assert sun_pack["shadbala"]["total_rupas"] > 0
    assert "houses" in pack["parashari"]["aspects"]["jupiter"]
    assert "mahadasha_start_utc" in pack["parashari"]["active_dasha"]
    assert pack["parashari"]["active_dasha"]["next_antardasha"] is not None
    assert "10" in pack["kp"]["cusp_sub_lords"]
    assert "10" in pack["kp"]["house_significator_tiers"]
    tiers_10 = pack["kp"]["house_significator_tiers"]["10"]
    assert {"cusp_lord", "occupants", "level_a", "level_b", "level_c", "level_d"}.issubset(
        tiers_10.keys()
    )
    assert pack["prashna"]["kp_horary_number"] == 108
    assert pack["jaimini"]["atmakaraka"] is not None
    assert len(pack["jaimini"]["rashi_aspects"]) >= 1
    assert "sade_sati" in pack["gochar"]
    assert "varsheshwar" in pack["varshaphal"]
    assert len(pack["doshas_and_remedies"]["remedies"]["trikona_gemstones"]) == 3
    dosha_codes = {d["code"] for d in pack["doshas_and_remedies"]["doshas"]}
    assert "manglik" in dosha_codes

    # Safeguard #1: Redis L1 v2 key bump and <= 24_576 byte compact FactPack budget
    serialized_bytes = len(json.dumps(pack, separators=(",", ":")).encode("utf-8"))
    assert serialized_bytes <= 24_576
    assert len(fake_redis.store) == 1
    assert next(iter(fake_redis.store)).startswith("taravya:ai:factpack:v2:")

    # Second call within same minute hits Redis cleanly; Redis failure still fails open.
    cached_pack = await builder.build(
        profile_id=profile.id,
        owner_user_id=owner_id,
        target_utc=target_dt,
        kp_horary_number=108,
    )
    assert cached_pack == pack

    fail_open_builder = AiFactPackBuilder(
        session=_FakeSession(),  # type: ignore[arg-type]
        redis=_FakeRedis(fail=True),  # type: ignore[arg-type]
        ephemeris=ephemeris,
        settings=_settings(),
    )
    resilient_pack = await fail_open_builder.build(
        profile_id=profile.id,
        owner_user_id=owner_id,
        target_utc=target_dt,
    )
    assert resilient_pack["parashari"]["lagna_rashi"] == "Taurus"


@pytest.mark.unit
def test_convergence_score_math_across_agreement_tiers() -> None:
    """Convergence score distinguishes high consensus, mixed signals, and opposing stances."""
    high_score, high_label = compute_convergence_score(
        [
            {"system": "parashari", "stance": "favorable", "confidence": 0.9},
            {"system": "kp", "stance": "favorable", "confidence": 0.88},
            {"system": "jaimini", "stance": "favorable", "confidence": 0.82},
        ]
    )
    assert high_score >= 0.75
    assert high_label == "high_convergence"

    mod_score, mod_label = compute_convergence_score(
        [
            {"system": "parashari", "stance": "favorable", "confidence": 0.85},
            {"system": "kp", "stance": "mixed", "confidence": 0.80},
            {"system": "gochar_varshaphal", "stance": "mixed", "confidence": 0.80},
        ]
    )
    assert 0.45 <= mod_score < 0.75
    assert mod_label == "moderate_convergence"

    div_score, div_label = compute_convergence_score(
        [
            {"system": "parashari", "stance": "favorable", "confidence": 0.9},
            {"system": "kp", "stance": "challenging", "confidence": 0.9},
        ]
    )
    assert div_score < 0.45
    assert div_label == "divergent"


@pytest.mark.unit
def test_symbolic_verifier_blocks_unsafe_gemstones_and_allows_explicit_warnings() -> None:
    """Symbolic verifier catches affirmative unsafe stones, allows warnings, & catches chart errors."""
    fact_pack: dict[str, Any] = {
        "engine_version": "1.8.0",
        "parashari": {
            "lagna_rashi": "Taurus",
            "moon_rashi": "Sagittarius",
            "active_dasha": {"mahadasha": "Venus", "antardasha": "Jupiter"},
        },
        "gochar": {
            "sade_sati": {"is_active": False, "phase": "none"},
        },
        "doshas_and_remedies": {
            "remedies": {
                "trikona_gemstones": [
                    {
                        "slot": "bhagya_stone",
                        "planet": "Saturn",
                        "gemstone_name": "Blue Sapphire (Neelam)",
                        "is_safe_to_recommend": False,
                    }
                ],
                "planet_remedies": {
                    "jupiter": {
                        "planet": "Jupiter",
                        "gemstone_name": "Yellow Sapphire (Pukhraj)",
                        "is_gemstone_safe": False,
                        "mantra": "Om Gram Greem Graum Sah Gurave Namah",
                        "daan_item": "Turmeric and chickpeas on Thursday",
                    },
                    "venus": {
                        "planet": "Venus",
                        "gemstone_name": "Diamond / White Sapphire (Heera)",
                        "is_gemstone_safe": True,
                        "mantra": "Om Dram Dreem Draum Sah Shukraya Namah",
                        "daan_item": "White garments on Friday",
                    },
                },
            }
        },
    }

    # 1. Explicit affirmative unsafe Yellow Sapphire & Blue Sapphire -> MUST flag violations
    unsafe_draft = (
        "Your natal Lagna is Taurus and Moon is in Sagittarius. Currently running Venus Mahadasha. "
        "I recommend you wear a Yellow Sapphire (Pukhraj) stone ring and Blue Sapphire (Neelam) for prosperity."
    )
    flagged = verify_and_repair_response(unsafe_draft, fact_pack, apply_repair=False)
    assert not flagged.passed
    assert any("UNSAFE_GEMSTONE_RECOMMENDATION:jupiter" in v for v in flagged.violations)
    assert any("UNSAFE_GEMSTONE_RECOMMENDATION:saturn" in v for v in flagged.violations)

    # 2. Repair replaces unsafe sentence deterministically with safe Mantra & Daan
    repaired = verify_and_repair_response(unsafe_draft, fact_pack, apply_repair=True)
    assert repaired.passed is True
    assert repaired.repaired is True
    assert "Safety Audit Note" in repaired.verified_text
    assert "Om Gram Greem Graum Sah Gurave Namah" in repaired.verified_text

    # 3. Warning/exclusion sentence MUST NOT trigger false-positive violation (including natural scholar phrasing)
    safe_caution_draft = (
        "Natal Lagna is Taurus and Janma Rashi is Sagittarius. You are currently running Venus Mahadasha. "
        "Sade Sati is not active. Avoid wearing Yellow Sapphire (Pukhraj), and Blue Sapphire (Neelam) "
        "is not advisable here because Saturn's dual lordship brings strain; practice Mantra instead."
    )
    clean_res = verify_and_repair_response(safe_caution_draft, fact_pack, apply_repair=False)
    assert clean_res.passed is True
    assert clean_res.violations == []
    assert clean_res.repaired is False

    # 4. Catch Lagna, Moon, Mahadasha & Sade Sati state hallucinations
    hallucinated_draft = (
        "Natal Lagna is Aries and Janma Rashi is Leo. "
        "You are currently in Saturn Mahadasha, and Sade Sati is currently active."
    )
    fact_audit = verify_and_repair_response(hallucinated_draft, fact_pack, apply_repair=False)
    assert not fact_audit.passed
    assert any("LAGNA_SIGN_MISMATCH" in v for v in fact_audit.violations)
    assert any("MOON_SIGN_MISMATCH" in v for v in fact_audit.violations)
    assert any("ACTIVE_MAHADASHA_MISMATCH" in v for v in fact_audit.violations)
    assert any("SADE_SATI_STATE_MISMATCH" in v for v in fact_audit.violations)


@pytest.mark.unit
def test_symbolic_verifier_check_6_active_antardasha_and_repair() -> None:
    """Verifier Check #6 deterministically catches wrong Antardasha claims & repairs cleanly."""
    fact_pack: dict[str, Any] = {
        "engine_version": "1.8.0",
        "parashari": {
            "lagna_rashi": "Taurus",
            "moon_rashi": "Sagittarius",
            "active_dasha": {"mahadasha": "Venus", "antardasha": "Jupiter"},
        },
        "gochar": {"sade_sati": {"is_active": False, "phase": "none"}},
        "doshas_and_remedies": {"remedies": {"planet_remedies": {}, "trikona_gemstones": []}},
    }

    bad_ad_pair = verify_and_repair_response(
        "Your natal Lagna is Taurus and you are currently running Venus Mahadasha and Saturn Antardasha.",
        fact_pack,
        apply_repair=False,
    )
    assert bad_ad_pair.checks_run == 12
    assert bad_ad_pair.passed is False
    assert "ACTIVE_ANTARDASHA_MISMATCH:claimed=Saturn:expected=Jupiter" in bad_ad_pair.violations

    bad_hyphen = verify_and_repair_response(
        "You are currently in Venus-Rahu Dasha period right now.",
        fact_pack,
        apply_repair=False,
    )
    assert "ACTIVE_ANTARDASHA_MISMATCH:claimed=Rahu:expected=Jupiter" in bad_hyphen.violations

    bad_md_lord_phrase = verify_and_repair_response(
        "Your active Vimshottari Mahadasha lord is Rahu.",
        fact_pack,
        apply_repair=False,
    )
    assert "ACTIVE_MAHADASHA_MISMATCH:claimed=Rahu:expected=Venus" in bad_md_lord_phrase.violations

    repaired = verify_and_repair_response(
        "For career decisions, your current Antardasha lord is Mars.",
        fact_pack,
        apply_repair=True,
    )
    assert repaired.passed is False
    assert repaired.repaired is False
    assert "Antardasha lord is Mars" not in repaired.verified_text

    clean = verify_and_repair_response(
        "Your Ascendant is Taurus and you are currently in Venus-Jupiter Dasha period.",
        fact_pack,
        apply_repair=False,
    )
    assert clean.checks_run == 12
    assert clean.passed is True
    assert clean.violations == []


@pytest.mark.unit
def test_ai1_verifier_hardening_context_scoping_transliterations_and_repair_hints() -> None:
    """AI-1 verifier checks catch D1/D9/D10/lordship/cancellations/shlokas with 0% false positives."""
    fact_pack: dict[str, Any] = {
        "engine_version": "1.8.1",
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
                "venus": {
                    "sign": "Libra",
                    "whole_sign_house": 6,
                    "bhava_chalit_house": 6,
                    "d9_sign": "Pisces",
                    "d10_sign": "Taurus",
                    "dignity": "moolatrikona",
                    "neecha_bhanga": {"is_cancelled": False, "reasons": []},
                },
                "jupiter": {
                    "sign": "Capricorn",
                    "whole_sign_house": 9,
                    "bhava_chalit_house": 9,
                    "d9_sign": "Cancer",
                    "d10_sign": "Sagittarius",
                    "dignity": "debilitated",
                    "neecha_bhanga": {
                        "is_cancelled": True,
                        "reasons": [
                            "Debilitation sign lord Saturn occupies a Kendra from Lagna/Moon"
                        ],
                    },
                },
                "saturn": {
                    "sign": "Scorpio",
                    "whole_sign_house": 7,
                    "bhava_chalit_house": 7,
                    "d9_sign": "Aquarius",
                    "d10_sign": "Capricorn",
                    "dignity": "enemy",
                    "neecha_bhanga": {"is_cancelled": False, "reasons": []},
                },
            },
            "active_dasha": {
                "mahadasha": "Venus",
                "antardasha": "Jupiter",
                "pratyantardasha": "Mercury",
            },
        },
        "gochar": {"sade_sati": {"is_active": False, "phase": "none"}},
        "doshas_and_remedies": {
            "doshas": [
                {
                    "code": "manglik",
                    "name": "Manglik Dosha",
                    "is_present": True,
                    "is_effective": False,
                    "severity": "partial",
                    "cancellation_reasons": ["Benefic Jupiter aspects Mars"],
                }
            ],
            "remedies": {"planet_remedies": {}, "trikona_gemstones": []},
        },
    }

    # 1. Adversarial checks + structured repair_hints
    bad_lord = verify_and_repair_response(
        "Saturn rules the 7th house and Jupiter sits in Aries in the 12th house.",
        fact_pack,
    )
    assert any("HOUSE_LORDSHIP_MISMATCH:H7" in v for v in bad_lord.violations)
    assert any("D1_PLANET_SIGN_MISMATCH:jupiter" in v for v in bad_lord.violations)
    assert any("D1_PLANET_HOUSE_MISMATCH:jupiter" in v for v in bad_lord.violations)
    assert len(bad_lord.repair_hints) == len(bad_lord.violations)

    bad_translit = verify_and_repair_response(
        "Under Mesha Lagna, Shani sits in Mesha and active Mahadasha lord is Guru while "
        "current Pratyantardasha lord is Shani.",
        fact_pack,
    )
    assert any("LAGNA_SIGN_MISMATCH" in v for v in bad_translit.violations)
    assert any("D1_PLANET_SIGN_MISMATCH:saturn" in v for v in bad_translit.violations)
    assert any("ACTIVE_MAHADASHA_MISMATCH" in v for v in bad_translit.violations)
    assert any("ACTIVE_PRATYANTARDASHA_MISMATCH" in v for v in bad_translit.violations)

    bad_varga = verify_and_repair_response(
        "In Navamsa (D-9), Venus is in Aries and Navamsa Lagna is Leo. "
        "In Dasamsa (D-10), Saturn sits in Leo.",
        fact_pack,
    )
    assert any("D9_PLANET_SIGN_MISMATCH:venus" in v for v in bad_varga.violations)
    assert any("D9_LAGNA_SIGN_MISMATCH" in v for v in bad_varga.violations)
    assert any("D10_PLANET_SIGN_MISMATCH:saturn" in v for v in bad_varga.violations)

    bad_cancel = verify_and_repair_response(
        "Jupiter is purely debilitated without any cancellation and Manglik Dosha remains fully effective.",
        fact_pack,
    )
    assert "NEECHA_BHANGA_IGNORED:jupiter" in bad_cancel.violations
    assert "DOSHA_CANCELLATION_IGNORED:manglik" in bad_cancel.violations

    bad_cite = verify_and_repair_response(
        "According to BPHS Ch. 42 Verse 8 and Phaladeepika 12.4, career rises sharply.",
        fact_pack,
        allowed_citations={"Saravali Ch. 10"},
    )
    assert sum("UNVERIFIED_CLASSICAL_CITATION" in v for v in bad_cite.violations) == 2

    grounded_cite = verify_and_repair_response(
        "According to BPHS Ch. 42 Verse 8, career steadies.",
        fact_pack,
        allowed_citations={"Brihat Parashara Hora Shastra Ch. 42 Verse 8"},
    )
    assert grounded_cite.passed is True

    # 2. Realistic multi-system clean control: Gochar, D-9, D-10, KP, Sanskrit, cancellations -> 0% FP
    clean_multi = verify_and_repair_response(
        "Your Vrishabha Lagna chart places Shukra in Tula (6th house) in D-1, moving to Meena in Navamsa (D-9) "
        "and Taurus in Dasamsa (D-10). The D-10 career lagna is Capricorn. "
        "Saturn occupies the 7th house and rules the 10th house, while Mars "
        "rules the 7th house and aspects the 10th house. Mercury signifies the 7th house in KP. "
        "Meanwhile, Gochar Jupiter transits Gemini from Moon and transit Saturn moves through Pisces from Moon. "
        "Although Jupiter is debilitated in Capricorn, active Neecha Bhanga cancels the weakness, "
        "and Manglik Dosha is cancelled by Jupiter's aspect per classical Parashari principles.",
        fact_pack,
    )
    assert clean_multi.passed is True
    assert clean_multi.violations == []
