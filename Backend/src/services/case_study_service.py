"""AI Phase 3 Practice Vault service: strict PII scrubbing, curation indexing & DPO export."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Final
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from src.ai_council.state import VALID_ASTRO_DOMAINS, normalize_domain_for_rag
from src.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from src.integrations.gemini_client import EmbeddingProvider
from src.models.ai_knowledge import (
    ASTRO_DOMAINS,
    ASTRO_SYSTEMS,
    CASE_STUDY_STATUSES,
    CaseStudy,
)
from src.repositories.ai_chat_repo import AiChatRepository
from src.repositories.case_study_repo import CaseStudyRepository
from src.repositories.profile_repo import BirthProfileRepository
from src.services.ai_fact_pack import AiFactPackBuilder

_EMAIL_RE: Final[re.Pattern[str]] = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)
_UUID_RE: Final[re.Pattern[str]] = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
    re.IGNORECASE,
)
_ISO_OR_SLASH_DATE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b"
)
_MONTH_DATE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:\d{1,2}(?:st|nd|rd|th)?\s+)?(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|"
    r"apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|"
    r"nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s*\d{2,4})?\b",
    re.IGNORECASE,
)
_TIME_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?(?:\s*(?:a\.?m\.?|p\.?m\.?|hrs|ist|utc|gmt))?\b",
    re.IGNORECASE,
)
_COORDS_RE: Final[re.Pattern[str]] = re.compile(r"-?\d{1,3}\.\d{3,}\s*,\s*-?\d{1,3}\.\d{3,}")
_PHONE_RE: Final[re.Pattern[str]] = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s.-]?\d{6,12}|(?:\(\d{2,4}\)[\s.-]?|\d{3,5}[\s.-])\d{3,5}[\s.-]?\d{3,5}|\d{10,13})(?!\d)"
)

# Prevent accidental scrubbing of astrological vocabulary if someone's name overlaps a common term.
_ASTRO_VOCAB_PROTECTED: Final[frozenset[str]] = frozenset(
    {
        "sun",
        "moon",
        "mars",
        "mercury",
        "jupiter",
        "venus",
        "saturn",
        "rahu",
        "ketu",
        "lagna",
        "ascendant",
        "rashi",
        "aries",
        "taurus",
        "gemini",
        "cancer",
        "leo",
        "virgo",
        "libra",
        "scorpio",
        "sagittarius",
        "capricorn",
        "aquarius",
        "pisces",
        "vedic",
        "jaimini",
        "parashari",
        "gochar",
        "dasha",
        "yoga",
        "dosha",
        "native",
        "chart",
        "career",
        "health",
        "marriage",
        "wealth",
        "remedy",
        "mantra",
        "daan",
        "sade",
        "sati",
        "muntha",
        "varsha",
    }
)


def scrub_pii_from_text(
    text: str,
    *,
    profile_name: str | None = None,
    location_name: str | None = None,
    email: str | None = None,
    extra_tokens: Sequence[str] = (),
) -> str:
    """Deterministically strip personal names, locations, emails, dates, times, & coordinates."""
    cleaned = text.replace("\x00", "").strip()
    if not cleaned:
        return ""

    # 1. Exact personal/location tokens first before generic pattern scrubbing.
    if email and email.strip():
        cleaned = re.sub(re.escape(email.strip()), "[EMAIL]", cleaned, flags=re.IGNORECASE)

    if location_name and location_name.strip():
        loc_candidates = [location_name.strip(), *[p.strip() for p in location_name.split(",")]]
        for loc in sorted({c for c in loc_candidates if len(c) >= 3}, key=len, reverse=True):
            if loc.lower() in _ASTRO_VOCAB_PROTECTED:
                continue
            cleaned = re.sub(rf"\b{re.escape(loc)}\b", "[LOCATION]", cleaned, flags=re.IGNORECASE)

    name_tokens: list[str] = []
    if profile_name and profile_name.strip():
        full_name = profile_name.strip()
        name_tokens.append(full_name)
        for part in re.split(r"[\s,._-]+", full_name):
            part_clean = part.strip()
            if len(part_clean) >= 3 and part_clean.lower() not in _ASTRO_VOCAB_PROTECTED:
                name_tokens.append(part_clean)
    for tok in extra_tokens:
        tok_clean = tok.strip()
        if len(tok_clean) >= 3 and tok_clean.lower() not in _ASTRO_VOCAB_PROTECTED:
            name_tokens.append(tok_clean)

    for token in sorted(set(name_tokens), key=len, reverse=True):
        cleaned = re.sub(rf"\b{re.escape(token)}\b", "[NATIVE]", cleaned, flags=re.IGNORECASE)

    # 2. Structured PII patterns
    cleaned = _EMAIL_RE.sub("[EMAIL]", cleaned)
    cleaned = _UUID_RE.sub("[ID]", cleaned)
    cleaned = _COORDS_RE.sub("[COORDS]", cleaned)
    cleaned = _ISO_OR_SLASH_DATE_RE.sub("[DATE]", cleaned)
    cleaned = _MONTH_DATE_RE.sub("[DATE]", cleaned)
    cleaned = _TIME_RE.sub("[TIME]", cleaned)
    cleaned = _PHONE_RE.sub("[PHONE]", cleaned)

    return cleaned


def _copy_parashari_allowlist(parashari: Any) -> dict[str, Any]:
    if not isinstance(parashari, dict):
        return {}
    planets_in = parashari.get("planets")
    planets_out: dict[str, Any] = {}
    if isinstance(planets_in, dict):
        for body_key, pdata in planets_in.items():
            if not isinstance(pdata, dict):
                continue
            planets_out[str(body_key)] = {
                "sign": pdata.get("sign"),
                "whole_sign_house": pdata.get("whole_sign_house"),
                "bhava_chalit_house": pdata.get("bhava_chalit_house"),
                "degree_in_sign": pdata.get("degree_in_sign"),
                "nakshatra": pdata.get("nakshatra"),
                "pada": pdata.get("pada"),
                "is_retrograde": bool(pdata.get("is_retrograde", False)),
                "is_combust": bool(pdata.get("is_combust", False)),
                "dignity": pdata.get("dignity"),
                "d9_sign": pdata.get("d9_sign"),
                "d9_house": pdata.get("d9_house"),
                "d10_sign": pdata.get("d10_sign"),
                "d10_house": pdata.get("d10_house"),
                "is_vargottama": bool(pdata.get("is_vargottama", False)),
                "neecha_bhanga": (
                    dict(pdata["neecha_bhanga"])
                    if isinstance(pdata.get("neecha_bhanga"), dict)
                    else {"is_cancelled": False, "reasons": []}
                ),
                **(
                    {"shadbala": dict(pdata["shadbala"])}
                    if isinstance(pdata.get("shadbala"), dict)
                    else {}
                ),
            }

    dasha_in = parashari.get("active_dasha")
    dasha_out: dict[str, Any] = {}
    if isinstance(dasha_in, dict):
        next_ad_in = dasha_in.get("next_antardasha")
        dasha_out = {
            "mahadasha": dasha_in.get("mahadasha"),
            "antardasha": dasha_in.get("antardasha"),
            "pratyantardasha": dasha_in.get("pratyantardasha"),
            "next_antardasha_lord": (
                next_ad_in.get("lord") if isinstance(next_ad_in, dict) else None
            ),
        }

    yogas_in = parashari.get("key_yogas")
    yogas_out: list[dict[str, Any]] = []
    if isinstance(yogas_in, list):
        for item in yogas_in[:12]:
            if isinstance(item, dict):
                yogas_out.append(
                    {
                        "code": item.get("code"),
                        "name": item.get("name"),
                        "strength": item.get("strength"),
                    }
                )

    av_in = parashari.get("ashtakavarga")
    av_out: dict[str, Any] = {}
    if isinstance(av_in, dict):
        if "sav_total" in av_in:
            av_out["sav_total"] = av_in["sav_total"]
        if isinstance(av_in.get("house_bindus"), dict):
            av_out["house_bindus"] = dict(av_in["house_bindus"])

    return {
        "lagna_rashi": parashari.get("lagna_rashi"),
        "moon_rashi": parashari.get("moon_rashi"),
        "d9_lagna_rashi": parashari.get("d9_lagna_rashi"),
        "d10_lagna_rashi": parashari.get("d10_lagna_rashi"),
        "birth_panchang": (
            dict(parashari["birth_panchang"])
            if isinstance(parashari.get("birth_panchang"), dict)
            else {}
        ),
        "planets": planets_out,
        "aspects": (
            dict(parashari["aspects"]) if isinstance(parashari.get("aspects"), dict) else {}
        ),
        "active_dasha": dasha_out,
        "key_yogas": yogas_out,
        "ashtakavarga": av_out,
    }


def _copy_kp_allowlist(kp: Any) -> dict[str, Any]:
    if not isinstance(kp, dict):
        return {}
    out: dict[str, Any] = {}
    for key in ("ruling_planets", "cusp_sub_lords", "house_significators"):
        if key in kp:
            out[key] = kp[key]
    return out


def _copy_jaimini_allowlist(jaimini: Any) -> dict[str, Any]:
    if not isinstance(jaimini, dict):
        return {}
    chara_in = jaimini.get("active_chara_dasha")
    chara_out: dict[str, Any] = {}
    if isinstance(chara_in, dict):
        chara_out = {
            "mahadasha_rashi": chara_in.get("mahadasha_rashi"),
            "antardasha_rashi": chara_in.get("antardasha_rashi"),
        }
    return {
        "atmakaraka": jaimini.get("atmakaraka"),
        "amatyakaraka": jaimini.get("amatyakaraka"),
        "darakaraka": jaimini.get("darakaraka"),
        "karakamsha_rashi": jaimini.get("karakamsha_rashi"),
        "arudha_lagna_rashi": jaimini.get("arudha_lagna_rashi"),
        "upapada_lagna_rashi": jaimini.get("upapada_lagna_rashi"),
        "rashi_aspects": (
            dict(jaimini["rashi_aspects"]) if isinstance(jaimini.get("rashi_aspects"), dict) else {}
        ),
        "active_chara_dasha": chara_out,
    }


def _copy_gochar_allowlist(gochar: Any) -> dict[str, Any]:
    if not isinstance(gochar, dict):
        return {}
    ss_in = gochar.get("sade_sati")
    ss_out: dict[str, Any] = {}
    if isinstance(ss_in, dict):
        ss_out = {
            "is_active": bool(ss_in.get("is_active", False)),
            "phase": ss_in.get("phase"),
            "saturn_house_from_moon": ss_in.get("saturn_house_from_moon"),
        }
    planets_in = gochar.get("planets")
    planets_out: dict[str, Any] = {}
    if isinstance(planets_in, dict):
        for body_key, pdata in planets_in.items():
            if isinstance(pdata, dict):
                planets_out[str(body_key)] = {
                    "sign": pdata.get("sign"),
                    "house_from_moon": pdata.get("house_from_moon"),
                    "is_retrograde": bool(pdata.get("is_retrograde", False)),
                }
    return {"sade_sati": ss_out, "planets": planets_out}


def _copy_varshaphal_allowlist(varshaphal: Any) -> dict[str, Any]:
    if not isinstance(varshaphal, dict):
        return {}
    mudda_in = varshaphal.get("active_mudda_dasha")
    mudda_out: dict[str, Any] = {}
    if isinstance(mudda_in, dict):
        mudda_out = {"lord": mudda_in.get("lord")}
    return {
        "varsha_lagna_rashi": varshaphal.get("varsha_lagna_rashi"),
        "muntha_rashi": varshaphal.get("muntha_rashi"),
        "muntha_house": varshaphal.get("muntha_house"),
        "varsheshwar": varshaphal.get("varsheshwar"),
        "varsheshwar_biswas": varshaphal.get("varsheshwar_biswas"),
        "active_mudda_dasha": mudda_out,
    }


def _copy_doshas_remedies_allowlist(dr: Any) -> dict[str, Any]:
    if not isinstance(dr, dict):
        return {}
    out: dict[str, Any] = {}
    if isinstance(dr.get("doshas"), list):
        out["doshas"] = [
            {
                "code": d.get("code"),
                "name": d.get("name"),
                "is_present": bool(d.get("is_present", False)),
                "is_effective": bool(d.get("is_effective", False)),
                "severity": d.get("severity"),
                "cancellation_reasons": list(d.get("cancellation_reasons") or []),
            }
            for d in dr["doshas"]
            if isinstance(d, dict)
        ]
    rem_in = dr.get("remedies")
    if isinstance(rem_in, dict):
        out["remedies"] = {
            "badhaka_house": rem_in.get("badhaka_house"),
            "badhaka_lord": rem_in.get("badhaka_lord"),
            "trikona_gemstones": list(rem_in.get("trikona_gemstones") or []),
            "planet_remedies": dict(rem_in.get("planet_remedies") or {}),
        }
    return out


def anonymize_fact_pack_for_case_study(fact_pack: dict[str, Any]) -> dict[str, Any]:
    """Build strictly PII-free astrological signature JSON using an explicit allowlist."""
    anonymized: dict[str, Any] = {
        "engine_version": fact_pack.get("engine_version", "1.8.0"),
        "ayanamsa": fact_pack.get("ayanamsa", "lahiri"),
    }
    if "parashari" in fact_pack:
        anonymized["parashari"] = _copy_parashari_allowlist(fact_pack.get("parashari"))
    if "kp" in fact_pack:
        anonymized["kp"] = _copy_kp_allowlist(fact_pack.get("kp"))
    if "jaimini" in fact_pack:
        anonymized["jaimini"] = _copy_jaimini_allowlist(fact_pack.get("jaimini"))
    if "gochar" in fact_pack:
        anonymized["gochar"] = _copy_gochar_allowlist(fact_pack.get("gochar"))
    if "varshaphal" in fact_pack:
        anonymized["varshaphal"] = _copy_varshaphal_allowlist(fact_pack.get("varshaphal"))
    if "doshas_and_remedies" in fact_pack:
        anonymized["doshas_and_remedies"] = _copy_doshas_remedies_allowlist(
            fact_pack.get("doshas_and_remedies")
        )
    prashna_in = fact_pack.get("prashna")
    if isinstance(prashna_in, dict) and "kp_horary_number" in prashna_in:
        anonymized["prashna"] = {"kp_horary_number": prashna_in["kp_horary_number"]}

    return anonymized


def compute_anonymized_fact_pack_digest(fact_pack: dict[str, Any]) -> str:
    """Compute a deterministic 16-hex digest strictly from the PII-free anonymized FactPack."""
    anon = anonymize_fact_pack_for_case_study(fact_pack)
    serialized = json.dumps(anon, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:16]


def format_anonymized_chart_summary(signatures: dict[str, Any]) -> str:
    """Format compact, PII-free archival baseline summary from anonymized signatures."""
    parashari = signatures.get("parashari", {})
    kp = signatures.get("kp", {})
    gochar = signatures.get("gochar", {})
    varsha = signatures.get("varshaphal", {})
    dr = signatures.get("doshas_and_remedies", {})

    lagna = parashari.get("lagna_rashi") or "Unknown"
    moon = parashari.get("moon_rashi") or "Unknown"
    d9_lagna = parashari.get("d9_lagna_rashi") or "Unknown"
    dasha = parashari.get("active_dasha", {})
    md = dasha.get("mahadasha") or "Unknown"
    ad = dasha.get("antardasha") or "Unknown"
    pd = dasha.get("pratyantardasha") or "Unknown"

    yogas = [
        str(y.get("name"))
        for y in (parashari.get("key_yogas") or [])
        if isinstance(y, dict) and y.get("name")
    ][:4]
    cusps = kp.get("cusp_sub_lords", {})
    c10_sub = (cusps.get("10") or {}).get("sub_lord", "n/a") if isinstance(cusps, dict) else "n/a"
    c7_sub = (cusps.get("7") or {}).get("sub_lord", "n/a") if isinstance(cusps, dict) else "n/a"

    ss = gochar.get("sade_sati", {})
    ss_label = f"Active ({ss.get('phase')})" if ss.get("is_active") else "Inactive"
    active_doshas = [
        str(d.get("name"))
        for d in (dr.get("doshas") or [])
        if isinstance(d, dict) and d.get("is_present") and d.get("is_effective")
    ]
    safe_gems = [
        f"{g.get('gemstone_name')} ({g.get('planet')})"
        for g in (dr.get("remedies", {}).get("trikona_gemstones") or [])
        if isinstance(g, dict) and g.get("is_safe_to_recommend")
    ]

    parts = [
        f"Lagna: {lagna} (D9: {d9_lagna}) | Moon: {moon}",
        f"Vimshottari Dasha: {md}-{ad}-{pd}",
        f"KP Sub-Lords: 10th={c10_sub}, 7th={c7_sub}",
        f"Gochar Sade Sati: {ss_label} | Varsheshwar: {varsha.get('varsheshwar', 'n/a')}",
        f"Key Yogas: {', '.join(yogas) if yogas else 'None highlighted'}",
        f"Active Doshas: {', '.join(active_doshas) if active_doshas else 'None effective'}",
        f"Safe Gemstones: {', '.join(safe_gems) if safe_gems else 'None (Mantra & Daan only)'}",
    ]
    return " | ".join(parts)


def format_case_study_for_embedding(case_study: CaseStudy) -> str:
    """Build canonical text representation used to index an approved CaseStudy vector."""
    correction = case_study.expert_correction_text.strip() or case_study.ai_draft_text.strip()
    return (
        f"[{case_study.system} | {case_study.domain}] {case_study.title}. "
        f"Chart: {case_study.chart_summary_text}. "
        f"Question: {case_study.question_text[:600]}. "
        f"Guidance: {correction[:1200]}. "
        f"Outcome: {case_study.outcome_notes[:500]}."
    )


def format_dpo_record(case_study: CaseStudy) -> dict[str, Any]:
    """Serialize one curated CaseStudy into a DPO preference training record."""
    prompt_text = (
        f"Chart Signature:\n{case_study.chart_summary_text}\n\n"
        f"Consultation Question:\n{case_study.question_text}"
    ).strip()
    return {
        "id": str(case_study.id),
        "case_code": case_study.case_code,
        "system": case_study.system,
        "domain": case_study.domain,
        "prompt": prompt_text,
        "chosen": case_study.expert_correction_text.strip(),
        "rejected": case_study.ai_draft_text.strip(),
        "metadata": {
            "rating": case_study.rating,
            "outcome_notes": case_study.outcome_notes,
            "source_reference": case_study.source_reference,
            "engine_version": str(
                (case_study.signatures_json or {}).get("engine_version", "1.8.0")
            ),
        },
    }


def _validate_system(system: str) -> str:
    norm = system.strip().lower()
    if norm not in ASTRO_SYSTEMS:
        raise ValidationDomainError(
            f"Unsupported astrological system: {system!r}.",
            code="INVALID_ASTRO_SYSTEM",
        )
    return norm


def _validate_domain(domain: str) -> str:
    norm = domain.strip().lower()
    if norm in VALID_ASTRO_DOMAINS:
        norm = normalize_domain_for_rag(norm)
    if norm not in ASTRO_DOMAINS:
        raise ValidationDomainError(
            f"Unsupported astrological domain: {domain!r}.",
            code="INVALID_ASTRO_DOMAIN",
        )
    return norm


def _validate_case_status(status: str) -> str:
    norm = status.strip().lower()
    if norm not in CASE_STUDY_STATUSES:
        raise ValidationDomainError(
            f"Unsupported Practice Vault status: {status!r}.",
            code="INVALID_CASE_STATUS",
        )
    return norm


class CaseStudyService:
    """Orchestrates PII-stripped Practice Vault capture, expert grading, vector indexing, & DPO export."""

    def __init__(
        self,
        *,
        embedding_provider: EmbeddingProvider,
        fact_pack_builder: AiFactPackBuilder | None = None,
    ) -> None:
        self._embedding_provider = embedding_provider
        self._fact_pack_builder = fact_pack_builder

    async def capture_from_chat_message(
        self,
        session: AsyncSession,
        *,
        chat_session_id: UUID,
        assistant_message_id: UUID,
        developer_user_id: UUID,
        developer_email: str | None = None,
        fact_pack_builder: AiFactPackBuilder | None = None,
    ) -> tuple[CaseStudy, bool]:
        """Capture & anonymize an owned AI chat turn into a Practice Vault ``draft``.

        Returns ``(case_study, created_newly)`` so duplicate captures are cleanly idempotent.
        """
        case_repo = CaseStudyRepository(session)
        existing = await case_repo.get_by_source_message_id(assistant_message_id)
        if existing is not None:
            return existing, False

        chat_repo = AiChatRepository(session)
        chat_sess = await chat_repo.get_session_by_id(
            chat_session_id,
            owner_user_id=developer_user_id,
        )
        if chat_sess is None:
            raise NotFoundError(
                f"Consultation session {chat_session_id} was not found.",
                code="AI_SESSION_NOT_FOUND",
                details={"session_id": str(chat_session_id)},
            )

        messages = await chat_repo.list_messages(chat_session_id=chat_session_id, limit=200)
        target_idx = next(
            (idx for idx, m in enumerate(messages) if m.id == assistant_message_id),
            None,
        )
        if target_idx is None or messages[target_idx].role != "assistant":
            raise NotFoundError(
                f"Assistant message {assistant_message_id} was not found in this session.",
                code="AI_MESSAGE_NOT_FOUND",
                details={"message_id": str(assistant_message_id)},
            )
        assistant_msg = messages[target_idx]

        # Locate immediately preceding user prompt cleanly.
        question_raw = ""
        for prev_idx in range(target_idx - 1, -1, -1):
            if messages[prev_idx].role == "user":
                question_raw = messages[prev_idx].content
                break

        profile = await BirthProfileRepository(session).get_by_id(
            chat_sess.profile_id,
            owner_user_id=developer_user_id,
        )
        if profile is None:
            raise NotFoundError(
                f"Birth profile {chat_sess.profile_id} was not found.",
                code="PROFILE_NOT_FOUND",
                details={"profile_id": str(chat_sess.profile_id)},
            )

        builder = fact_pack_builder or self._fact_pack_builder
        if builder is None:
            raise RuntimeError("AiFactPackBuilder is required for capturing live chat turns.")

        raw_fact_pack = await builder.build(
            profile_id=profile.id,
            owner_user_id=developer_user_id,
        )
        signatures = anonymize_fact_pack_for_case_study(raw_fact_pack)
        chart_summary = format_anonymized_chart_summary(signatures)
        fact_pack_digest = compute_anonymized_fact_pack_digest(raw_fact_pack)

        def _scrub(val: Any, *, max_len: int = 240) -> str:
            return scrub_pii_from_text(
                str(val or ""),
                profile_name=profile.name,
                location_name=profile.place_name,
                email=developer_email,
            )[:max_len]

        clean_question = scrub_pii_from_text(
            question_raw,
            profile_name=profile.name,
            location_name=profile.place_name,
            email=developer_email,
        )
        clean_draft = scrub_pii_from_text(
            assistant_msg.content,
            profile_name=profile.name,
            location_name=profile.place_name,
            email=developer_email,
        )

        raw_domain = (assistant_msg.domain or "general").strip().lower()
        norm_domain = _validate_domain(raw_domain)

        # Infer primary system label cleanly from specialist summaries if available.
        norm_system = "vedic"
        specs = assistant_msg.active_systems_json or []
        if isinstance(specs, list) and specs and isinstance(specs[0], dict):
            first_sys = str(specs[0].get("system", "")).lower()
            if first_sys == "kp":
                norm_system = "kp"
            elif first_sys == "gochar_varshaphal":
                norm_system = "varshaphal"

        verif_meta = (
            dict(assistant_msg.verification_report_json)
            if isinstance(assistant_msg.verification_report_json, dict)
            else {}
        )
        raw_cited = assistant_msg.cited_rules_json or []
        retrieved_rule_codes = [
            _scrub(item.get("rule_code"), max_len=96)
            for item in raw_cited
            if isinstance(item, dict) and str(item.get("rule_code") or "").strip()
        ][:12]
        specialist_stances = {
            _scrub(op.get("system"), max_len=48): _scrub(op.get("stance") or "neutral", max_len=32)
            for op in specs
            if isinstance(op, dict) and str(op.get("system") or "").strip()
        }
        raw_digest = str(verif_meta.get("fact_pack_digest") or "").strip().lower()
        safe_digest = (
            raw_digest if re.fullmatch(r"[0-9a-f]{8,32}", raw_digest) else fact_pack_digest
        )
        signatures["error_trace"] = {
            "trace_version": "1.0",
            "fact_pack_digest": safe_digest,
            "model_used": _scrub(verif_meta.get("model_used") or "unknown", max_len=96),
            "domain": norm_domain,
            "emotion_state": _scrub(assistant_msg.emotion_state or "calm_curious", max_len=48),
            "convergence_score": (
                round(float(assistant_msg.convergence_score), 4)
                if assistant_msg.convergence_score is not None
                else None
            ),
            "retrieved_rule_codes": retrieved_rule_codes,
            "specialist_stances": specialist_stances,
            "verifier_passed": bool(verif_meta.get("passed", True)),
            "verifier_violations": [
                _scrub(v, max_len=160)
                for v in (verif_meta.get("violations") or [])[:12]
                if str(v).strip()
            ],
            "repaired": bool(verif_meta.get("repaired", False)),
            "retry_count": int(verif_meta.get("retry_count") or 0),
        }

        lagna = signatures.get("parashari", {}).get("lagna_rashi") or "Chart"
        short_hash = hashlib.sha1(
            str(assistant_message_id).encode(), usedforsecurity=False
        ).hexdigest()[:8]
        case_code = f"cap_{short_hash}_{uuid4().hex[:6]}"
        clean_title = scrub_pii_from_text(
            f"{lagna} Lagna · {norm_domain.title()} Consultation",
            profile_name=profile.name,
            location_name=profile.place_name,
            email=developer_email,
        )[:240]

        created = await case_repo.create(
            case_code=case_code,
            title=clean_title,
            system=norm_system,
            domain=norm_domain,
            chart_summary_text=chart_summary,
            question_text=clean_question,
            ai_draft_text=clean_draft,
            expert_correction_text="",
            outcome_notes="",
            rating=None,
            signatures_json=signatures,
            source_reference=f"anonymized_turn:{short_hash}",
            status="draft",
            embedding=None,
            embedding_model=None,
            source_session_id=chat_sess.id,
            source_message_id=assistant_msg.id,
        )
        return created, True

    async def create_manual_case_study(
        self,
        session: AsyncSession,
        *,
        actor_user_id: UUID,
        case_code: str,
        title: str,
        system: str,
        domain: str,
        chart_summary_text: str,
        question_text: str,
        ai_draft_text: str,
        expert_correction_text: str = "",
        outcome_notes: str = "",
        rating: int | None = None,
        signatures_json: dict[str, Any] | None = None,
        source_reference: str = "",
        status: str = "draft",
    ) -> CaseStudy:
        """Manually create a PII-scrubbed Practice Vault case study."""
        repo = CaseStudyRepository(session)
        clean_code = case_code.strip()
        if await repo.get_by_case_code(clean_code) is not None:
            raise ConflictError(
                f"Case study code '{clean_code}' already exists.",
                code="DUPLICATE_CASE_CODE",
                details={"case_code": clean_code},
            )

        norm_system = _validate_system(system)
        norm_domain = _validate_domain(domain)
        norm_status = _validate_case_status(status)
        if rating is not None and not (1 <= rating <= 5):
            raise ValidationDomainError(
                "Rating must be between 1 and 5.",
                code="INVALID_CASE_RATING",
            )

        clean_sigs = (
            anonymize_fact_pack_for_case_study(signatures_json)
            if isinstance(signatures_json, dict) and signatures_json
            else {"engine_version": "1.8.0"}
        )

        # Build temporary entity for canonical embedding generation when pre-approved.
        now = datetime.now(UTC)
        clean_summary = scrub_pii_from_text(chart_summary_text)
        clean_question = scrub_pii_from_text(question_text)
        clean_draft = scrub_pii_from_text(ai_draft_text)
        clean_correction = scrub_pii_from_text(expert_correction_text)
        clean_outcomes = scrub_pii_from_text(outcome_notes)
        clean_title = scrub_pii_from_text(title) or "Anonymized Case Study"

        vector: list[float] | None = None
        emb_model: str | None = None
        approved_by: UUID | None = None
        approved_at: datetime | None = None
        if norm_status == "approved":
            temp_row = CaseStudy(
                id=uuid4(),
                case_code=clean_code,
                title=clean_title,
                system=norm_system,
                domain=norm_domain,
                chart_summary_text=clean_summary,
                question_text=clean_question,
                ai_draft_text=clean_draft,
                expert_correction_text=clean_correction,
                outcome_notes=clean_outcomes,
                signatures_json=clean_sigs,
                status=norm_status,
            )
            vector = await self._embedding_provider.embed_text(
                format_case_study_for_embedding(temp_row),
                task_type="RETRIEVAL_DOCUMENT",
            )
            emb_model = self._embedding_provider.model_name
            approved_by = actor_user_id
            approved_at = now

        return await repo.create(
            case_code=clean_code,
            title=clean_title,
            system=norm_system,
            domain=norm_domain,
            chart_summary_text=clean_summary,
            question_text=clean_question,
            ai_draft_text=clean_draft,
            expert_correction_text=clean_correction,
            outcome_notes=clean_outcomes,
            rating=rating,
            signatures_json=clean_sigs,
            source_reference=scrub_pii_from_text(source_reference),
            status=norm_status,
            embedding=vector,
            embedding_model=emb_model,
            approved_by_user_id=approved_by,
            approved_at=approved_at,
        )

    async def list_case_studies(
        self,
        session: AsyncSession,
        *,
        status: str | None = None,
        system: str | None = None,
        domain: str | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> tuple[list[CaseStudy], int, dict[str, int]]:
        """List Practice Vault case studies alongside aggregate workflow counters."""
        repo = CaseStudyRepository(session)
        norm_status = _validate_case_status(status) if status else None
        norm_system = _validate_system(system) if system else None
        norm_domain = _validate_domain(domain) if domain else None
        rows, total = await repo.list_case_studies(
            status=norm_status,
            system=norm_system,
            domain=norm_domain,
            limit=limit,
            offset=offset,
        )
        counts = await repo.count_status_breakdown()
        return rows, total, counts

    async def update_case_study(
        self,
        session: AsyncSession,
        *,
        case_study_id: UUID,
        actor_user_id: UUID,
        status: str | None = None,
        system: str | None = None,
        domain: str | None = None,
        title: str | None = None,
        chart_summary_text: str | None = None,
        question_text: str | None = None,
        ai_draft_text: str | None = None,
        expert_correction_text: str | None = None,
        outcome_notes: str | None = None,
        rating: int | None = None,
        source_reference: str | None = None,
    ) -> CaseStudy:
        """Edit expert corrections/grading & atomically re-index or clear embedding vector."""
        repo = CaseStudyRepository(session)
        row = await repo.get_by_id(case_study_id)
        if row is None:
            raise NotFoundError(
                f"Case study {case_study_id} was not found.",
                code="CASE_STUDY_NOT_FOUND",
                details={"case_study_id": str(case_study_id)},
            )

        previous_status = row.status
        content_changed = False

        if system is not None:
            row.system = _validate_system(system)
            content_changed = True
        if domain is not None:
            row.domain = _validate_domain(domain)
            content_changed = True
        if title is not None:
            cleaned = scrub_pii_from_text(title)
            if len(cleaned) < 2:
                raise ValidationDomainError("Title is too short.", code="INVALID_CASE_TITLE")
            row.title = cleaned[:240]
            content_changed = True
        if chart_summary_text is not None:
            row.chart_summary_text = scrub_pii_from_text(chart_summary_text)
            content_changed = True
        if question_text is not None:
            row.question_text = scrub_pii_from_text(question_text)
            content_changed = True
        if ai_draft_text is not None:
            row.ai_draft_text = scrub_pii_from_text(ai_draft_text)
            content_changed = True
        if expert_correction_text is not None:
            row.expert_correction_text = scrub_pii_from_text(expert_correction_text)
            content_changed = True
        if outcome_notes is not None:
            row.outcome_notes = scrub_pii_from_text(outcome_notes)
            content_changed = True
        if rating is not None:
            if not (1 <= rating <= 5):
                raise ValidationDomainError(
                    "Rating must be between 1 and 5.",
                    code="INVALID_CASE_RATING",
                )
            row.rating = rating
        if source_reference is not None:
            row.source_reference = scrub_pii_from_text(source_reference)[:180]
        if status is not None:
            row.status = _validate_case_status(status)

        if row.status == "approved" and (
            previous_status != "approved" or content_changed or row.embedding is None
        ):
            row.embedding = await self._embedding_provider.embed_text(
                format_case_study_for_embedding(row),
                task_type="RETRIEVAL_DOCUMENT",
            )
            row.embedding_model = self._embedding_provider.model_name
            if previous_status != "approved":
                row.approved_by_user_id = actor_user_id
                row.approved_at = datetime.now(UTC)
        elif row.status in ("draft", "archived"):
            row.embedding = None
            row.embedding_model = None

        return await repo.save(row)

    async def export_dpo_jsonl(
        self,
        session: AsyncSession,
        *,
        status: str = "approved",
        domain: str | None = None,
    ) -> list[str]:
        """Serialize curated case studies with non-empty expert corrections to JSONL lines."""
        norm_status = _validate_case_status(status)
        norm_domain = _validate_domain(domain) if domain else None
        rows = await CaseStudyRepository(session).list_for_dpo_export(
            status=norm_status,
            domain=norm_domain,
        )
        return [
            json.dumps(format_dpo_record(row), ensure_ascii=False)
            for row in rows
            if row.expert_correction_text.strip()
        ]
