"""Small, offline deterministic knowledge-citation integrity gates."""

from __future__ import annotations

from typing import Any

import pytest
from src.ai_council.nodes import _allowlisted_specialist_rule_codes


@pytest.mark.unit
def test_specialist_cannot_claim_a_rule_that_retrieval_did_not_provide() -> None:
    retrieved: list[dict[str, Any]] = [
        {"rule_code": "APPROVED_CAREER_001", "source_book": "QA Test source"},
        {"rule_code": "APPROVED_CAREER_002", "source_book": "QA Test source"},
    ]
    cited = _allowlisted_specialist_rule_codes(
        ["APPROVED_CAREER_002", "INVENTED_BPHSPASSAGE_999", "APPROVED_CAREER_001"],
        retrieved,
    )
    assert cited == ["APPROVED_CAREER_002", "APPROVED_CAREER_001"]
    assert "INVENTED_BPHSPASSAGE_999" not in cited


@pytest.mark.unit
def test_empty_retrieval_cannot_produce_model_citations() -> None:
    assert _allowlisted_specialist_rule_codes(["MADE_UP_RULE_003"], []) == []
    assert _allowlisted_specialist_rule_codes(None, [{"rule_code": "KNOWN_RULE"}]) == []


@pytest.mark.unit
def test_unrecognized_rule_codes_do_not_become_evidence() -> None:
    assert _allowlisted_specialist_rule_codes(
        ["known", "wrong"], [{"rule_code": "KNOWN"}]
    ) == []
