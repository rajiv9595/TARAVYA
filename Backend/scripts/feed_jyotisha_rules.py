"""Continuous Jyotisha Rule-Card validation, regression-gated feeding, & DB upsert CLI.

Usage:
    uv run python scripts/feed_jyotisha_rules.py --input candidates.json --pack data/kb/01_parashari_core_yogas.json --dry-run
    uv run python scripts/feed_jyotisha_rules.py --input candidates.json --pack data/kb/01_parashari_core_yogas.json --write
    uv run python scripts/feed_jyotisha_rules.py --input candidates.json --pack data/kb/01_parashari_core_yogas.json --write --seed-db
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from src.services.kb_feeding import (  # noqa: E402
    DEFAULT_KB_DIR,
    merge_cards_into_pack_file,
    run_candidate_regression_gate,
    seed_rule_cards_to_db,
    validate_candidate_batch,
)
from src.services.kb_rule_schema import load_kb_rule_cards  # noqa: E402


def _run_cli(args: argparse.Namespace) -> int:
    input_path = Path(args.input).resolve()
    if not input_path.exists():
        print(f"ERROR: Candidate input file does not exist: {input_path}", file=sys.stderr)
        return 2

    try:
        raw_payload = json.loads(input_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"ERROR: Invalid JSON in {input_path}: {exc}", file=sys.stderr)
        return 2

    kb_dir = Path(args.kb_dir).resolve() if args.kb_dir else DEFAULT_KB_DIR
    validation = validate_candidate_batch(
        raw_payload,
        kb_dir=kb_dir,
        similarity_threshold=float(args.similarity_threshold),
        allow_similar=bool(args.allow_similar),
    )

    print(
        f"Validated {validation['candidate_count']} candidate card(s) against "
        f"{validation['existing_corpus_size']} existing card(s) in {kb_dir}."
    )
    if validation["schema_errors"]:
        print("Schema / Provenance Validation Errors:", file=sys.stderr)
        for err in validation["schema_errors"]:
            print(f"  - {err}", file=sys.stderr)
    if validation["exact_collisions"]:
        print("Exact ID Collisions:", file=sys.stderr)
        for col in validation["exact_collisions"]:
            print(
                f"  - {col.candidate_id!r} collides with {col.existing_id!r} ({col.kind})",
                file=sys.stderr,
            )
    if validation["near_collisions"]:
        stream = sys.stdout if args.allow_similar else sys.stderr
        label = (
            "Near-Duplicate Warnings (--allow-similar):"
            if args.allow_similar
            else "Near-Duplicate Collisions:"
        )
        print(label, file=stream)
        for col in validation["near_collisions"]:
            print(
                f"  - {col.candidate_id!r} ~ {col.existing_id!r} ({col.existing_title!r}, "
                f"jaccard={col.similarity:.2f})",
                file=stream,
            )

    if not validation["passed"]:
        print("ABORTED: Candidate batch failed validation or collision checks.", file=sys.stderr)
        return 1

    cards = validation["cards"]
    existing_cards = validation["existing_cards"]

    if not args.skip_regression:
        gate = asyncio.run(
            run_candidate_regression_gate(
                existing_cards=existing_cards,
                candidates=cards,
            )
        )
        print(
            f"Pre-Write In-Memory Gate: corpus {gate.baseline_corpus_size} -> {gate.merged_corpus_size} | "
            f"42-Query Recall@5: {gate.baseline_recall_at_5_pct:.2f}% -> {gate.merged_recall_at_5_pct:.2f}% | "
            f"MRR@5: {gate.baseline_mrr_at_5:.4f} -> {gate.merged_mrr_at_5:.4f} | "
            f"Golden: {gate.merged_golden_pass_rate_pct:.2f}% | "
            f"Verifier: {gate.merged_verifier_pass_pct:.2f}% | "
            f"FP: {gate.merged_false_positive_pct:.2f}% | "
            f"Scoped RAG: {gate.baseline_scoped_rag_pct:.2f}% -> {gate.merged_scoped_rag_pct:.2f}%"
        )
        if not gate.passed:
            print("ABORTED: Candidate regression gate failed:", file=sys.stderr)
            for reason in gate.failure_reasons:
                print(f"  - {reason}", file=sys.stderr)
            return 1

    pack_path = Path(args.pack).resolve()
    dry_run = not bool(args.write)
    merge_res = merge_cards_into_pack_file(pack_path, cards, dry_run=dry_run)

    if dry_run:
        print(
            f"DRY-RUN OK: Would add {merge_res['added_count']} card(s) to {merge_res['pack_file']} "
            f"({merge_res['existing_count']} -> {merge_res['new_count']}): {merge_res['added_ids']}"
        )
        return 0

    # Re-validate full disk corpus right after atomic write.
    post_cards = load_kb_rule_cards(kb_dir=kb_dir)
    print(
        f"WRITTEN OK: Merged {merge_res['added_count']} card(s) into {merge_res['pack_file']} "
        f"(total validated corpus={len(post_cards)}): {merge_res['added_ids']}"
    )

    if args.seed_db:
        seeded = asyncio.run(seed_rule_cards_to_db(cards))
        print(f"DB SEEDED OK: Upserted {seeded} approved card(s) into ai_astrological_rules.")

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate, regression-test in memory, and feed Jyotisha Rule Cards safely."
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to candidate RuleCard JSON file (single card, array, or {rules: [...]}).",
    )
    parser.add_argument(
        "--pack",
        required=True,
        help="Target KB pack JSON file under Backend/data/kb/ to merge candidates into.",
    )
    parser.add_argument(
        "--kb-dir",
        default=None,
        help="Optional override KB directory (defaults to Backend/data/kb).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview validation, collisions, and regression gate without modifying files (default unless --write is set).",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Atomically merge validated candidates into --pack after passing regression checks.",
    )
    parser.add_argument(
        "--seed-db",
        action="store_true",
        help="After --write, embed and upsert merged candidates into PostgreSQL ai_astrological_rules.",
    )
    parser.add_argument(
        "--allow-similar",
        action="store_true",
        help="Allow near-duplicate title/trigger Jaccard overlaps (exact ID collisions remain blocked).",
    )
    parser.add_argument(
        "--skip-regression",
        action="store_true",
        help="Skip the 42-query RAG + 28-case Golden regression gate (not recommended for commits).",
    )
    parser.add_argument(
        "--similarity-threshold",
        type=float,
        default=0.72,
        help="Jaccard similarity warning/blocking threshold against existing cards. Default: 0.72.",
    )
    args = parser.parse_args()
    return _run_cli(args)


if __name__ == "__main__":
    raise SystemExit(main())
