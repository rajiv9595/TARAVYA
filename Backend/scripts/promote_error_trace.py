"""Promote PII-free error traces or Practice Vault CaseStudies into RuleCard / GoldenCase drafts.

Usage:
    uv run python scripts/promote_error_trace.py --input trace.json --target both
    uv run python scripts/promote_error_trace.py --case-study-code cap_abcd1234 --target golden-case --output draft_case.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from src.core.config import get_settings  # noqa: E402
from src.core.database import create_async_db_engine, create_session_factory  # noqa: E402
from src.repositories.case_study_repo import CaseStudyRepository  # noqa: E402
from src.services.kb_feeding import (  # noqa: E402
    build_draft_rule_card_template,
    build_golden_case_template,
)


async def _load_trace_from_db(
    *,
    case_study_id: str | None,
    case_study_code: str | None,
) -> dict[str, Any]:
    settings = get_settings()
    engine = create_async_db_engine(settings)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as session:
            repo = CaseStudyRepository(session)
            row = None
            if case_study_id:
                row = await repo.get_by_id(UUID(case_study_id))
            elif case_study_code:
                row = await repo.get_by_case_code(case_study_code.strip())
            if row is None:
                raise LookupError("Requested CaseStudy record was not found.")
            return {
                "case_code": row.case_code,
                "title": row.title,
                "system": row.system,
                "domain": row.domain,
                "chart_summary_text": row.chart_summary_text,
                "question_text": row.question_text,
                "ai_draft_text": row.ai_draft_text,
                "expert_correction_text": row.expert_correction_text,
                "outcome_notes": row.outcome_notes,
                "signatures_json": dict(row.signatures_json or {}),
            }
    finally:
        await engine.dispose()


def _promote_payload(
    trace_payload: dict[str, Any],
    *,
    target: str,
    case_id: str | None,
    rule_id: str | None,
) -> dict[str, Any]:
    if target == "golden-case":
        return build_golden_case_template(trace_payload, case_id=case_id)
    if target == "rule-card":
        return build_draft_rule_card_template(trace_payload, rule_id=rule_id)
    return {
        "golden_case_draft": build_golden_case_template(trace_payload, case_id=case_id),
        "rule_card_draft": build_draft_rule_card_template(trace_payload, rule_id=rule_id),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Promote PII-free Council error traces or CaseStudies into RuleCard / GoldenCase drafts."
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--input", help="Path to PII-free error trace or exported CaseStudy JSON file."
    )
    source.add_argument("--case-study-id", help="UUID of Practice Vault CaseStudy in Postgres.")
    source.add_argument(
        "--case-study-code", help="case_code of Practice Vault CaseStudy in Postgres."
    )

    parser.add_argument(
        "--target",
        choices=("golden-case", "rule-card", "both"),
        default="both",
        help="Draft template format to generate. Default: both.",
    )
    parser.add_argument("--case-id", default=None, help="Optional override case_id for GoldenCase.")
    parser.add_argument("--rule-id", default=None, help="Optional override id for RuleCard.")
    parser.add_argument(
        "--output",
        default=None,
        help="Optional output JSON path (prints formatted JSON to stdout when omitted).",
    )
    args = parser.parse_args()

    if args.input:
        in_path = Path(args.input).resolve()
        if not in_path.exists():
            print(f"ERROR: Input JSON not found: {in_path}", file=sys.stderr)
            return 2
        raw_payload = json.loads(in_path.read_text(encoding="utf-8"))
        if not isinstance(raw_payload, dict):
            print("ERROR: Trace JSON root must be an object.", file=sys.stderr)
            return 2
        trace_payload = raw_payload
    else:
        try:
            trace_payload = asyncio.run(
                _load_trace_from_db(
                    case_study_id=args.case_study_id,
                    case_study_code=args.case_study_code,
                )
            )
        except Exception as exc:
            print(f"ERROR: Failed to load CaseStudy: {exc}", file=sys.stderr)
            return 1

    promoted = _promote_payload(
        trace_payload,
        target=args.target,
        case_id=args.case_id,
        rule_id=args.rule_id,
    )
    rendered = json.dumps(promoted, indent=2, ensure_ascii=False) + "\n"

    if args.output:
        out_path = Path(args.output).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        print(f"Wrote promoted draft(s) cleanly to {out_path}")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
