"""Idempotent CLI seed & validation script for structured Jyotisha Rule Cards."""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import httpx  # noqa: E402
from src.core.config import get_settings  # noqa: E402
from src.core.database import create_async_db_engine, create_session_factory  # noqa: E402
from src.integrations.gemini_client import build_embedding_provider  # noqa: E402
from src.repositories.rag_repo import AstrologicalRuleRepository  # noqa: E402
from src.services.kb_rule_schema import (  # noqa: E402
    RuleCard,
    load_kb_rule_cards,
    rule_card_to_condition_json,
)
from src.services.rag_service import format_rule_for_embedding  # noqa: E402


@dataclass(frozen=True, slots=True)
class SeedRuleSpec:
    """Typed specification for one canonical Knowledge Base rule."""

    rule_code: str
    system: str
    domain: str
    title: str
    condition_json: dict[str, Any]
    effect_text: str
    source_book: str
    source_reference: str
    confidence: float


def _card_to_seed_spec(card: RuleCard) -> SeedRuleSpec:
    return SeedRuleSpec(
        rule_code=card.id,
        system=card.system,
        domain=card.domain,
        title=card.title,
        condition_json=rule_card_to_condition_json(card),
        effect_text=card.classical_synthesis,
        source_book=card.provenance.source_book,
        source_reference=card.provenance.source_reference,
        confidence=card.confidence,
    )


KB_RULE_CARDS: Final[tuple[RuleCard, ...]] = tuple(load_kb_rule_cards())
STARTER_ASTRO_RULES: Final[tuple[SeedRuleSpec, ...]] = tuple(
    _card_to_seed_spec(card) for card in KB_RULE_CARDS
)


def validate_kb_corpus() -> int:
    """Validate all JSON Rule Cards offline and print structured corpus telemetry."""
    cards = load_kb_rule_cards()
    by_system = dict(sorted(Counter(c.system for c in cards).items()))
    by_sub_system = dict(sorted(Counter(c.sub_system for c in cards).items()))
    by_domain = dict(sorted(Counter(c.domain for c in cards).items()))
    by_provenance = dict(sorted(Counter(c.provenance.status for c in cards).items()))

    print(f"Validated {len(cards)} Rule Cards across Backend/data/kb/*.json (0 errors).")
    print(f"By DB system: {by_system}")
    print(f"By sub_system: {by_sub_system}")
    print(f"By DB domain: {by_domain}")
    print(f"By provenance.status: {by_provenance}")
    return len(cards)


async def seed_starter_rules() -> int:
    """Embed and idempotently upsert all curated Rule Cards into PostgreSQL."""
    settings = get_settings()
    engine = create_async_db_engine(settings)
    session_factory = create_session_factory(engine)

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(settings.gemini_timeout_seconds),
        follow_redirects=False,
    ) as http_client:
        embedding_provider = build_embedding_provider(settings, http_client=http_client)
        docs = [
            format_rule_for_embedding(
                system=spec.system,
                domain=spec.domain,
                title=spec.title,
                condition_json=spec.condition_json,
                effect_text=spec.effect_text,
                source_book=spec.source_book,
                source_reference=spec.source_reference,
            )
            for spec in STARTER_ASTRO_RULES
        ]
        vectors = await embedding_provider.embed_batch(docs, task_type="RETRIEVAL_DOCUMENT")

    now = datetime.now(UTC)
    async with session_factory() as session:
        repo = AstrologicalRuleRepository(session)
        for spec, vec in zip(STARTER_ASTRO_RULES, vectors, strict=True):
            await repo.upsert_by_rule_code(
                rule_code=spec.rule_code,
                system=spec.system,
                domain=spec.domain,
                title=spec.title,
                condition_json=spec.condition_json,
                effect_text=spec.effect_text,
                source_book=spec.source_book,
                source_reference=spec.source_reference,
                confidence=spec.confidence,
                status="approved",
                embedding=vec,
                embedding_model=embedding_provider.model_name,
                approved_at=now,
            )
        await session.commit()

    await engine.dispose()
    print(
        f"Seeded {len(STARTER_ASTRO_RULES)} approved rules using "
        f"embedding_model={embedding_provider.model_name} (dim={embedding_provider.dimension})."
    )
    return len(STARTER_ASTRO_RULES)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate or seed structured Jyotisha Rule Cards into PostgreSQL."
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate Backend/data/kb/*.json Rule Cards offline without database connection.",
    )
    args = parser.parse_args()

    if args.validate_only:
        validate_kb_corpus()
        return 0

    asyncio.run(seed_starter_rules())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
