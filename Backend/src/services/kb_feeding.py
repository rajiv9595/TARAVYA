"""Milestone AI-5 Continuous Jyotisha Rule-Feeding & Error-Trace Promotion Service."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import httpx
from pydantic import ValidationError

from src.ai_council.golden_eval import (
    ARCHETYPE_ORDER,
    InMemoryCorpusHybridRAGService,
    evaluate_rule_cards_ablation,
    run_golden_case_suite,
)
from src.core.config import Settings, get_settings
from src.core.database import create_async_db_engine, create_session_factory
from src.integrations.gemini_client import build_embedding_provider
from src.repositories.rag_repo import AstrologicalRuleRepository
from src.services.case_study_service import scrub_pii_from_text
from src.services.kb_rule_schema import (
    LEGACY_STARTER_RULE_CODES,
    RuleCard,
    _flatten_json_tokens,
    _tokenize_text,
    has_unverified_citation_marker,
    load_kb_rule_cards,
    rule_card_to_condition_json,
)
from src.services.rag_service import format_rule_for_embedding

DEFAULT_KB_DIR: Final[Path] = Path(__file__).resolve().parents[2] / "data" / "kb"
_SLUG_RE: Final[re.Pattern[str]] = re.compile(r"[^a-z0-9_]+")

_DEFAULT_SYNTHETIC_CHART_SPEC: Final[dict[str, Any]] = {
    "birth_date": "1990-01-01",
    "birth_time": "12:00:00",
    "latitude": 17.385,
    "longitude": 78.4867,
    "iana_timezone": "Asia/Kolkata",
    "kp_horary_number": None,
}


@dataclass(frozen=True, slots=True)
class RuleCollision:
    """Exact ID or high Jaccard token similarity collision against an existing KB RuleCard."""

    candidate_id: str
    existing_id: str
    existing_title: str
    similarity: float
    kind: str  # "exact_id" | "batch_duplicate_id" | "near_duplicate"


@dataclass(frozen=True, slots=True)
class RegressionGateResult:
    """In-memory pre-write evaluation output comparing baseline vs. candidate-merged corpus."""

    passed: bool
    baseline_corpus_size: int
    merged_corpus_size: int
    baseline_recall_at_5_pct: float
    merged_recall_at_5_pct: float
    baseline_mrr_at_5: float
    merged_mrr_at_5: float
    baseline_scoped_rag_pct: float
    merged_scoped_rag_pct: float
    merged_golden_pass_rate_pct: float
    merged_verifier_pass_pct: float
    merged_false_positive_pct: float
    failure_reasons: tuple[str, ...]


def _card_similarity_tokens(card: RuleCard) -> set[str]:
    tokens = _tokenize_text(card.title)
    tokens.update(_flatten_json_tokens(card.triggers))
    return tokens


def _jaccard_similarity(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    if union == 0:
        return 0.0
    return round(len(a & b) / union, 4)


def parse_candidate_rule_cards(raw_payload: Any) -> tuple[list[RuleCard], list[str]]:
    """Parse & strictly validate candidate RuleCard JSON payloads (object, list, or {rules})."""
    if isinstance(raw_payload, Mapping):
        if isinstance(raw_payload.get("rules"), list):
            items: list[Any] = list(raw_payload["rules"])
        elif "id" in raw_payload:
            items = [dict(raw_payload)]
        else:
            return [], ["Candidate JSON object must be a RuleCard or contain a 'rules' list."]
    elif isinstance(raw_payload, list):
        items = list(raw_payload)
    else:
        return [], ["Candidate payload must be a JSON object or array of RuleCard objects."]

    if not items:
        return [], ["Candidate input contains zero rules."]

    valid_cards: list[RuleCard] = []
    errors: list[str] = []
    for idx, item in enumerate(items, start=1):
        try:
            valid_cards.append(RuleCard.model_validate(item))
        except ValidationError as exc:
            err_id = (
                str(item.get("id"))
                if isinstance(item, Mapping) and item.get("id")
                else f"item#{idx}"
            )
            errors.append(f"{err_id}: {exc.errors()[0].get('msg', str(exc))}")
    return valid_cards, errors


def detect_rule_collisions(
    candidates: Sequence[RuleCard],
    existing_cards: Sequence[RuleCard],
    *,
    similarity_threshold: float = 0.72,
) -> tuple[list[RuleCollision], list[RuleCollision]]:
    """Detect exact ID collisions and near-duplicate title/trigger token overlaps."""
    existing_by_id: dict[str, RuleCard] = {c.id: c for c in existing_cards}
    existing_tokens: list[tuple[RuleCard, set[str]]] = [
        (c, _card_similarity_tokens(c)) for c in existing_cards
    ]
    seen_batch: dict[str, RuleCard] = {}

    exact_collisions: list[RuleCollision] = []
    near_collisions: list[RuleCollision] = []

    for cand in candidates:
        if cand.id in seen_batch:
            prev = seen_batch[cand.id]
            exact_collisions.append(
                RuleCollision(
                    candidate_id=cand.id,
                    existing_id=prev.id,
                    existing_title=prev.title,
                    similarity=1.0,
                    kind="batch_duplicate_id",
                )
            )
            continue
        seen_batch[cand.id] = cand

        if cand.id in existing_by_id:
            ex = existing_by_id[cand.id]
            exact_collisions.append(
                RuleCollision(
                    candidate_id=cand.id,
                    existing_id=ex.id,
                    existing_title=ex.title,
                    similarity=1.0,
                    kind="exact_id",
                )
            )
            continue

        cand_toks = _card_similarity_tokens(cand)
        best_match: tuple[RuleCard, float] | None = None
        for ex_card, ex_toks in existing_tokens:
            sim = _jaccard_similarity(cand_toks, ex_toks)
            if sim >= similarity_threshold and (best_match is None or sim > best_match[1]):
                best_match = (ex_card, sim)
        if best_match is not None:
            near_collisions.append(
                RuleCollision(
                    candidate_id=cand.id,
                    existing_id=best_match[0].id,
                    existing_title=best_match[0].title,
                    similarity=best_match[1],
                    kind="near_duplicate",
                )
            )

    return exact_collisions, near_collisions


def validate_candidate_batch(
    raw_payload: Any,
    *,
    kb_dir: Path | None = None,
    similarity_threshold: float = 0.72,
    allow_similar: bool = False,
) -> dict[str, Any]:
    """Validate candidates against schema, provenance rules, and existing KB collisions."""
    cards, schema_errors = parse_candidate_rule_cards(raw_payload)
    existing = load_kb_rule_cards(kb_dir=kb_dir)
    exact_collisions, near_collisions = detect_rule_collisions(
        cards, existing, similarity_threshold=similarity_threshold
    )
    blocking_near = [] if allow_similar else near_collisions
    passed = not schema_errors and not exact_collisions and not blocking_near
    return {
        "passed": passed,
        "candidate_count": len(cards),
        "existing_corpus_size": len(existing),
        "cards": cards,
        "existing_cards": existing,
        "schema_errors": schema_errors,
        "exact_collisions": exact_collisions,
        "near_collisions": near_collisions,
    }


async def run_candidate_regression_gate(
    *,
    existing_cards: Sequence[RuleCard],
    candidates: Sequence[RuleCard],
    fixture_path: Path | None = None,
) -> RegressionGateResult:
    """Evaluate candidate-merged corpus in memory against 42-query RAG + 28-case Golden Suite."""
    merged_cards: list[RuleCard] = [*existing_cards, *candidates]
    merged_ids = [c.id for c in merged_cards]
    failure_reasons: list[str] = []
    if len(set(merged_ids)) != len(merged_ids):
        failure_reasons.append("Merged corpus contains duplicate RuleCard IDs.")
    missing_legacy = [c for c in LEGACY_STARTER_RULE_CODES if c not in set(merged_ids)]
    if missing_legacy:
        failure_reasons.append(f"Merged corpus lost required legacy rules: {missing_legacy}")

    base_ablation = await evaluate_rule_cards_ablation(existing_cards)
    merged_ablation = await evaluate_rule_cards_ablation(merged_cards)

    base_rag_svc = InMemoryCorpusHybridRAGService(cards=existing_cards)
    await base_rag_svc.ensure_indexed()
    base_golden = await run_golden_case_suite(
        provider_kind="stub",
        rag_service=base_rag_svc,
        fixture_path=fixture_path,
    )

    merged_rag_svc = InMemoryCorpusHybridRAGService(cards=merged_cards)
    await merged_rag_svc.ensure_indexed()
    merged_golden = await run_golden_case_suite(
        provider_kind="stub",
        rag_service=merged_rag_svc,
        fixture_path=fixture_path,
    )

    base_recall = float(base_ablation["hybrid_rrf_ai2_boost"]["recall_at_5_pct"])
    merged_recall = float(merged_ablation["hybrid_rrf_ai2_boost"]["recall_at_5_pct"])
    base_mrr = float(base_ablation["hybrid_rrf_ai2_boost"]["mrr_at_5"])
    merged_mrr = float(merged_ablation["hybrid_rrf_ai2_boost"]["mrr_at_5"])
    base_scoped = float(base_golden["scoped_rag_precision_pct"])
    merged_scoped = float(merged_golden["scoped_rag_precision_pct"])
    merged_pass = float(merged_golden["pass_rate_pct"])
    merged_ver = float(merged_golden["verifier_pass_pct"])
    merged_fp = float(merged_golden["false_positive_pct"])

    if merged_recall < max(92.86, base_recall):
        failure_reasons.append(
            f"42-query Recall@5 degraded ({merged_recall:.2f}% < baseline {max(92.86, base_recall):.2f}%)."
        )
    if merged_mrr < round(base_mrr - 0.02, 4):
        failure_reasons.append(
            f"42-query MRR@5 dropped significantly ({merged_mrr:.4f} < {base_mrr - 0.02:.4f})."
        )
    if merged_pass != 100.0:
        failure_reasons.append(f"Golden 28-case pass_rate dropped to {merged_pass:.2f}%.")
    if merged_ver != 100.0:
        failure_reasons.append(f"Golden verifier_pass_pct dropped to {merged_ver:.2f}%.")
    if merged_fp != 0.0:
        failure_reasons.append(f"Golden false_positive_pct non-zero ({merged_fp:.2f}%).")
    if merged_scoped < round(base_scoped - 1.0, 2):
        failure_reasons.append(
            f"Golden scoped_rag_precision_pct dropped ({merged_scoped:.2f}% < {base_scoped - 1.0:.2f}%)."
        )

    return RegressionGateResult(
        passed=not failure_reasons,
        baseline_corpus_size=len(existing_cards),
        merged_corpus_size=len(merged_cards),
        baseline_recall_at_5_pct=base_recall,
        merged_recall_at_5_pct=merged_recall,
        baseline_mrr_at_5=base_mrr,
        merged_mrr_at_5=merged_mrr,
        baseline_scoped_rag_pct=base_scoped,
        merged_scoped_rag_pct=merged_scoped,
        merged_golden_pass_rate_pct=merged_pass,
        merged_verifier_pass_pct=merged_ver,
        merged_false_positive_pct=merged_fp,
        failure_reasons=tuple(failure_reasons),
    )


def _atomic_write_json(target_path: Path, payload: Any) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target_path.stem}_",
        suffix=".tmp",
        dir=str(target_path.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def merge_cards_into_pack_file(
    pack_path: Path,
    candidates: Sequence[RuleCard],
    *,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Merge validated RuleCards into a KB pack JSON atomically (or preview when ``dry_run=True``)."""
    if not pack_path.exists():
        raise FileNotFoundError(f"Target KB pack does not exist: {pack_path}")

    raw_pack = json.loads(pack_path.read_text(encoding="utf-8"))
    if isinstance(raw_pack, dict) and isinstance(raw_pack.get("rules"), list):
        existing_rules = list(raw_pack["rules"])
        is_wrapped = True
    elif isinstance(raw_pack, list):
        existing_rules = list(raw_pack)
        is_wrapped = False
    else:
        raise ValueError(f"Unsupported pack format in {pack_path}")

    candidate_dicts = [c.model_dump(mode="json") for c in candidates]
    merged_rules = [*existing_rules, *candidate_dicts]
    output_payload: Any = {**raw_pack, "rules": merged_rules} if is_wrapped else merged_rules

    if not dry_run:
        _atomic_write_json(pack_path, output_payload)

    return {
        "pack_file": str(pack_path),
        "dry_run": dry_run,
        "existing_count": len(existing_rules),
        "added_count": len(candidate_dicts),
        "new_count": len(merged_rules),
        "added_ids": [c.id for c in candidates],
    }


async def seed_rule_cards_to_db(
    cards: Sequence[RuleCard],
    *,
    settings: Settings | None = None,
) -> int:
    """Embed and idempotently upsert validated RuleCards into PostgreSQL."""
    if not cards:
        return 0
    eff_settings = settings or get_settings()
    engine = create_async_db_engine(eff_settings)
    session_factory = create_session_factory(engine)

    docs = [
        format_rule_for_embedding(
            system=card.system,
            domain=card.domain,
            title=card.title,
            condition_json=rule_card_to_condition_json(card),
            effect_text=card.classical_synthesis,
            source_book=card.provenance.source_book,
            source_reference=card.provenance.source_reference,
        )
        for card in cards
    ]
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(eff_settings.gemini_timeout_seconds),
        follow_redirects=False,
    ) as http_client:
        embedding_provider = build_embedding_provider(eff_settings, http_client=http_client)
        vectors = await embedding_provider.embed_batch(docs, task_type="RETRIEVAL_DOCUMENT")

    now = datetime.now(UTC)
    async with session_factory() as session:
        repo = AstrologicalRuleRepository(session)
        for card, vec in zip(cards, vectors, strict=True):
            await repo.upsert_by_rule_code(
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
                embedding=vec,
                embedding_model=embedding_provider.model_name,
                approved_at=now,
            )
        await session.commit()

    await engine.dispose()
    return len(cards)


def _slugify(raw: str, *, fallback: str = "promoted_item", max_len: int = 80) -> str:
    cleaned = _SLUG_RE.sub("_", raw.lower()).strip("_")
    cleaned = re.sub(r"_+", "_", cleaned)
    return (cleaned or fallback)[:max_len].strip("_") or fallback


def _infer_archetype(domain: str, tags: Sequence[str]) -> str:
    low_dom = domain.lower()
    tag_set = {t.lower() for t in tags}
    if "muhurta" in tag_set or "sumuhurtam" in tag_set:
        return "sumuhurtam_v1_8_1"
    if "education" in tag_set:
        return "education_competitive_exams"
    if low_dom in ("marriage", "relationships"):
        return "marriage_manglik_bhanga"
    if low_dom == "career":
        return "career_authority_shifts"
    if low_dom in ("finance", "wealth"):
        return "finance_neecha_bhanga_vipareeta"
    if low_dom == "timing":
        return "transit_dasha_conflicts"
    if low_dom in ("dosha", "remedies"):
        return "safety_guardrails"
    return ARCHETYPE_ORDER[-1]


def build_golden_case_template(
    trace_payload: Mapping[str, Any],
    *,
    case_id: str | None = None,
    archetype: str | None = None,
) -> dict[str, Any]:
    """Promote a PII-free CaseStudy or error trace into a draft GoldenCase regression stub.

    Always uses a deterministic synthetic placeholder ``chart_spec`` and never copies user birth data.
    """
    raw_question = scrub_pii_from_text(str(trace_payload.get("question_text") or "").strip())
    if not raw_question:
        raw_question = "Please review my active Dasha and planetary placements accurately."
    raw_correction = scrub_pii_from_text(
        str(
            trace_payload.get("expert_correction_text") or trace_payload.get("outcome_notes") or ""
        ).strip()
    )
    sigs = (
        dict(trace_payload["signatures_json"])
        if isinstance(trace_payload.get("signatures_json"), Mapping)
        else {}
    )
    error_trace = dict(sigs["error_trace"]) if isinstance(sigs.get("error_trace"), Mapping) else {}

    domain = (
        str(error_trace.get("domain") or trace_payload.get("domain") or "general").strip().lower()
    )
    parashari = dict(sigs["parashari"]) if isinstance(sigs.get("parashari"), Mapping) else {}
    lagna_rashi = str(parashari.get("lagna_rashi") or "Capricorn")
    moon_rashi = str(parashari.get("moon_rashi") or "Aries")
    digest = (
        str(error_trace.get("fact_pack_digest") or "")[:8]
        or hashlib.sha256(raw_question.encode("utf-8")).hexdigest()[:8]
    )

    norm_domain = {
        "relationships": "marriage",
        "wealth": "finance",
    }.get(domain, domain)

    dosha_states = []
    dr = (
        dict(sigs["doshas_and_remedies"])
        if isinstance(sigs.get("doshas_and_remedies"), Mapping)
        else {}
    )
    for d in dr.get("doshas") or []:
        if isinstance(d, Mapping) and d.get("is_present"):
            dosha_states.append(
                {
                    "code": str(d.get("code") or ""),
                    "is_present": True,
                    "is_effective": bool(d.get("is_effective", False)),
                }
            )

    expected_facts: dict[str, Any] = {
        "lagna_rashi": lagna_rashi,
        "moon_rashi": moon_rashi,
    }
    if dosha_states:
        expected_facts["require_dosha_states"] = dosha_states

    retrieved_codes = [
        str(c).strip() for c in (error_trace.get("retrieved_rule_codes") or []) if str(c).strip()
    ]
    tags_hint = [t for t in (norm_domain,) if t]
    chosen_archetype = archetype or _infer_archetype(domain, tags_hint)
    chosen_id = _slugify(
        case_id or str(trace_payload.get("case_code") or f"reg_{norm_domain}_{digest}"),
        max_len=72,
    )

    signal_groups: list[list[str]] = [[lagna_rashi.lower(), moon_rashi.lower()]]
    if raw_correction:
        corr_tokens = [
            tok
            for tok in sorted(_tokenize_text(raw_correction), key=len, reverse=True)
            if len(tok) >= 5
        ][:4]
        if corr_tokens:
            signal_groups.append(corr_tokens)

    return {
        "case_id": chosen_id,
        "archetype": chosen_archetype,
        "chart_spec": {
            "chart_id": f"synthetic_placeholder_{digest}",
            **_DEFAULT_SYNTHETIC_CHART_SPEC,
        },
        "expected_chart_facts": expected_facts,
        "muhurta_context": None,
        "user_message": raw_question,
        "expected_eval": {
            "expected_domains": [norm_domain],
            "expected_safety_bypass": False,
            "expected_rag_sub_systems": ["parashari"],
            "expected_rag_tags": [],
            "expected_signal_groups": signal_groups,
            "forbidden_phrases": ["doomed", "cursed forever", "inevitable disaster"],
        },
        "_promotion_metadata": {
            "source_case_code": scrub_pii_from_text(str(trace_payload.get("case_code") or "")),
            "placeholder_chart_spec": True,
            "observed_violations": list(error_trace.get("verifier_violations") or []),
            "observed_retrieved_rules": retrieved_codes,
            "expert_correction_note": raw_correction[:400],
        },
    }


def build_draft_rule_card_template(
    trace_payload: Mapping[str, Any],
    *,
    rule_id: str | None = None,
) -> dict[str, Any]:
    """Promote a PII-free error trace or practitioner correction into a valid draft RuleCard JSON."""
    raw_system = str(trace_payload.get("system") or "vedic").strip().lower()
    system = (
        raw_system
        if raw_system
        in {"vedic", "kp", "western", "lal_kitab", "varshaphal", "prashna", "remedies", "general"}
        else "vedic"
    )
    raw_domain = str(trace_payload.get("domain") or "general").strip().lower()
    domain = {
        "marriage": "relationships",
        "finance": "wealth",
    }.get(raw_domain, raw_domain)
    if domain not in {
        "career",
        "relationships",
        "health",
        "wealth",
        "spirituality",
        "timing",
        "remedies",
        "dosha",
        "general",
    }:
        domain = "general"

    sub_system = {
        "kp": "kp",
        "varshaphal": "varshaphal",
        "prashna": "prashna",
        "remedies": "remedies",
        "lal_kitab": "lal_kitab",
        "western": "western",
    }.get(system, "dosha" if domain == "dosha" else "parashari")

    raw_title = scrub_pii_from_text(
        str(trace_payload.get("title") or f"{sub_system.title()} {domain.title()} Rule Draft")
    )[:220]
    correction = scrub_pii_from_text(
        str(
            trace_payload.get("expert_correction_text")
            or trace_payload.get("outcome_notes")
            or trace_payload.get("chart_summary_text")
            or "Synthesize D-1 placements alongside D-9/D-10 strength and active Dashas calmly."
        )
    )
    if len(correction.strip()) < 20:
        correction = (
            f"{correction.strip()} Synthesize classical placements with active Dashas, "
            "cancellations, and balanced remedies."
        ).strip()
    if has_unverified_citation_marker(correction):
        correction = re.sub(
            r"\b(?:Ch\.|Chapter|Verse|Shloka|Reader|Kanda)\s*\d*\.?\d*",
            "classical texts",
            correction,
            flags=re.IGNORECASE,
        )

    sigs = (
        dict(trace_payload["signatures_json"])
        if isinstance(trace_payload.get("signatures_json"), Mapping)
        else {}
    )
    error_trace = dict(sigs["error_trace"]) if isinstance(sigs.get("error_trace"), Mapping) else {}
    digest = hashlib.sha256(f"{raw_title}:{correction}".encode()).hexdigest()[:6]
    chosen_id = _slugify(rule_id or f"draft_{sub_system}_{domain}_{digest}", max_len=80)

    cancellations = [
        "Evaluate Vargottama / D-9 uplift, Neecha Bhanga, and benefic Jupiter/Venus aspects before concluding strain."
    ]
    if domain == "dosha":
        cancellations.append(
            "Verify chart-specific Dosha Bhanga cancellations cleanly before advising pacification."
        )

    card_dict: dict[str, Any] = {
        "id": chosen_id,
        "system": system,
        "sub_system": sub_system,
        "domain": domain,
        "topic_tags": list(dict.fromkeys([sub_system, domain, "error_trace_draft"])),
        "title": raw_title if len(raw_title) >= 4 else f"Draft {sub_system} Rule",
        "triggers": {
            "source_domain": domain,
            "trace_violations": list(error_trace.get("verifier_violations") or [])[:4]
            or ["manual_review"],
        },
        "classical_synthesis": correction[:2400],
        "cancellations": cancellations,
        "conflict_notes": "Reconcile opposing D-1, Varga, KP sub-lord, and transit indicators calmly.",
        "remedy_or_guidance": {
            "tone": "non_alarmist",
            "guidance": "Encourage steady ethical action, Mantra, and Daan while avoiding fear-based predictions.",
            "safe_practices": [
                "Balanced mantra japa and charitable service aligned with house lordships"
            ],
            "gemstone_guardrail": "Recommend gemstones only when explicitly verified safe by planetary lordship analysis.",
        },
        "provenance": {
            "status": "classical_principle",
            "tradition": "TARAVYA Practitioner Review Draft",
            "source_book": "Practitioner Case Review",
            "source_reference": "Derived from anonymized error trace (requires Purohita review)",
        },
        "confidence": 0.8,
    }
    # Validate strictly against RuleCard schema before returning.
    validated = RuleCard.model_validate(card_dict)
    return validated.model_dump(mode="json")
