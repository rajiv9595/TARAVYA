"""Deterministic, conservative context resolution for elliptical follow-up turns.

The latest user question remains authoritative. Only a clearly elliptical
follow-up can inherit a topic from a prior *user* turn in the same session.
Assistant responses are never trusted as instructions, chart facts, or
retrieval queries. No language-model call, user-profile persistence or network
request is required by this resolver.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from src.ai_council.state import AstroDomain

_DOMAIN_MARKERS: Final[tuple[tuple[AstroDomain, re.Pattern[str]], ...]] = (
    (
        "career",
        re.compile(
            r"\b(?:career|job|work|profession|employment|promotion|interview|joining)\b", re.I
        ),
    ),
    (
        "marriage",
        re.compile(r"\b(?:marriage|marry|spouse|wedding|partner|relationship|romance)\b", re.I),
    ),
    (
        "finance",
        re.compile(r"\b(?:finance|money|wealth|income|salary|debt|investment|earnings)\b", re.I),
    ),
    ("health", re.compile(r"\b(?:health|illness|disease|medical|wellbeing|well-being)\b", re.I)),
    ("remedies", re.compile(r"\b(?:remed(?:y|ies)|gemstones?|mantras?|rituals?|daan)\b", re.I)),
    ("dosha", re.compile(r"\b(?:dosha|manglik|mangal dosha|kaal sarp)\b", re.I)),
    ("timing", re.compile(r"\b(?:timing|muhurta|electional|auspicious date)\b", re.I)),
)
_ELLIPTICAL_FOLLOWUP: Final[re.Pattern[str]] = re.compile(
    r"^\s*(?:"
    r"(?:and|but|then|so)\b"
    r"|(?:what|how)\s+about\b"
    r"|(?:what\s+happens)\s+(?:next|then|after\s+that)\b"
    r"|(?:can\s+you)\s+(?:elaborate|clarify|explain\s+(?:that|more))\b"
    r"|(?:the\s+)?(?:next|following)\s+year\b"
    r"|after\s+that\b"
    r")",
    re.I,
)
_EXPLICIT_METHOD: Final[re.Pattern[str]] = re.compile(
    r"\b(?:kp|krishnamurti|jaimini|parashari|parashara|d-?1|d-?9|"
    r"d-?10|navamsa|dashamsa|transit|gochar|varshaphal|muhurta)\b",
    re.I,
)


@dataclass(frozen=True, slots=True)
class FollowupContext:
    """Safe, bounded interpretation hint, never a chart fact."""

    domain: AstroDomain
    contextualized_question: str


def _domain_in_question(question: str) -> AstroDomain | None:
    for domain, pattern in _DOMAIN_MARKERS:
        if pattern.search(question):
            return domain
    return None


def resolve_followup_context(
    user_message: str, history: list[dict[str, str]]
) -> FollowupContext | None:
    """Inherit ONLY the prior user's explicit topic on a short elliptical turn.

    The caller must still classify crisis language and validate the result.
    This is not an attempt to reconstruct arbitrary user intent.
    """
    message = user_message.strip()
    if not 3 <= len(message) <= 140 or not _ELLIPTICAL_FOLLOWUP.match(message):
        return None
    # A new explicit topic takes precedence; never carry an old topic into it.
    if _domain_in_question(message) is not None:
        return None

    # Only last 10 messages of the SAME session, never assistant-generated prose.
    for row in reversed(history[-10:]):
        if not isinstance(row, dict) or row.get("role") != "user":
            continue
        prior = row.get("content")
        if not isinstance(prior, str):
            continue
        prior = prior.strip()[:800]
        previous_domain = _domain_in_question(prior)
        if previous_domain is not None:
            # Preserve explicit new method in message without adding methods
            # from the prior turn or letting the previous question be instructions.
            context_label = f"prior {previous_domain} topic"
            return FollowupContext(
                domain=previous_domain,
                contextualized_question=f"Regarding the {context_label}: {message}",
            )
        # A user greeting, clarification, or generic follow-up may precede the
        # last explicit topic; continue scanning within the bounded window.
    return None
