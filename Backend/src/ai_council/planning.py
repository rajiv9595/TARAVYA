"""Deterministic consultation planning, independent of the language model's prose style.

The LLM classifies domain and emotional tone; this module chooses the smallest
relevant specialist set for explicit, narrow questions and communicates an answer
depth contract. It never interprets astrological placements or overrides safety.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final, Literal

from src.ai_council.state import AstroDomain, EmotionTone

ResponseDepth = Literal["brief", "balanced", "deep"]
ResponseStyle = Literal["direct", "conversational", "supportive", "research"]

_ALL_SPECIALISTS: Final[tuple[str, ...]] = (
    "parashari",
    "kp",
    "jaimini",
    "gochar_varshaphal",
)
_METHOD_MARKERS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    (
        "parashari",
        re.compile(
            r"\b(?:parashari|parashara|d-?1|d-?9|d-?10|navamsa|dashamsa|"
            r"shadbala|lagna|ascendant|rashi|house lord|nakshatra|"
            r"manglik|dosha|neecha|bhanga|vimshottari|mahadasha|"
            r"antardasha|pratyantardasha|dasha|vargottama|vipareeta|yoga)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "kp",
        re.compile(
            r"\b(?:kp|krishnamurti|sub[\s-]?lord|cusp\s+sub|stellar\s+significator)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "jaimini",
        re.compile(
            r"\b(?:jaimini|chara\s+dasha|atma\s*karaka|atmakaraka|"
            r"amatyakaraka|darakaraka|karakamsha|upapada)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "gochar_varshaphal",
        re.compile(
            r"\b(?:transits?|gochar|varshaphal|solar return|"
            r"sade[\s-]?sati|ashtakavarga|muhurta)\b",
            re.IGNORECASE,
        ),
    ),
)
_DEEP_REQUEST: Final[re.Pattern[str]] = re.compile(
    r"\b(?:in[\s-]depth|detailed|deep dive|comprehensive|thorough|"
    r"full analysis|compare|comparison|contrast|research|all systems|"
    r"multiple systems|step[\s-]by[\s-]step|prove)\b",
    re.IGNORECASE,
)
_FACT_QUESTION: Final[re.Pattern[str]] = re.compile(
    r"^(?:hi[,!]?\s*|please\s+)?"
    r"(?:what(?:'s| is)|which|who is|tell me|show me)\s+"
    r"(?:my\s+|the\s+)?(?:current\s+)?"
    r"(?:[0-9]{1,2}(?:st|nd|rd|th)\s+house\s+(?:lord|sign)|"
    r"(?:moon|sun|rising)\s+sign|moon\s+rashi|"
    r"lagna|ascendant|rashi|nakshatra|"
    r"mahadasha|antardasha|planet\s+in\s+my\s+\d{1,2}(?:st|nd|rd|th)\s+house)\b",
    re.IGNORECASE,
)
_NATAL_PLACEMENT_FOCUS: Final[re.Pattern[str]] = re.compile(
    r"\b(?:moon|sun|mars|mercury|venus|jupiter|saturn|rahu|ketu)\s+"
    r"(?:placement|position)\b",
    re.IGNORECASE,
)
_FOLLOW_UP: Final[re.Pattern[str]] = re.compile(
    r"^(?:and|but|then|so|what about|how about|why is that|can you clarify)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class ConsultationPlan:
    """The safe, auditable routing and presentation plan for one consultation."""

    active_systems: tuple[str, ...]
    response_depth: ResponseDepth
    response_style: ResponseStyle
    reason_codes: tuple[str, ...]


def plan_consultation(
    *,
    message: str,
    domain: AstroDomain,
    emotion: EmotionTone,
    kp_horary_number: int | None = None,
) -> ConsultationPlan:
    """Route by actual question requirements, not by emotional tone alone.

    Broad or ambiguous questions conservatively retain the existing specialist
    coverage. Narrow questions explicitly naming a method use only that method.
    """
    clean = message.strip()
    explicit = tuple(name for name, marker in _METHOD_MARKERS if marker.search(clean))
    deep = bool(_DEEP_REQUEST.search(clean))
    factual = (
        len(clean) <= 160
        and not deep
        and bool(_FACT_QUESTION.search(clean))
        and not re.search(r"\b(?:why|how|when|forecast|predict|future)\b", clean, re.I)
    )
    follow_up = len(clean) <= 120 and bool(_FOLLOW_UP.search(clean))

    if factual:
        depth: ResponseDepth = "brief"
    elif deep:
        depth = "deep"
    elif follow_up:
        depth = "brief"
    else:
        depth = "balanced"

    reasons: list[str] = []
    if factual:
        reasons.append("narrow_factual_question")
    if deep:
        reasons.append("explicit_depth_request")
    if follow_up:
        reasons.append("conversational_follow_up")

    if explicit:
        selected = list(explicit)
        reasons.append("explicit_specialist_scope")
    elif factual:
        selected = ["parashari"]
        reasons.append("single_chart_fact")
    elif (
        _NATAL_PLACEMENT_FOCUS.search(clean)
        and not deep
        and domain in ("career", "marriage", "finance", "health", "general")
    ):
        selected = ["parashari"]
        reasons.append("single_natal_placement_focus")
    else:
        # Retain broad coverage unless the user supplies a narrower scope.
        if emotion == "angry_skeptical" or deep:
            selected = list(_ALL_SPECIALISTS)
        elif emotion == "urgent_decision":
            selected = ["kp", "gochar_varshaphal", "parashari"]
        elif emotion == "worried_anxious":
            selected = ["parashari", "gochar_varshaphal", "kp"]
        elif domain in ("career", "marriage", "finance", "timing"):
            selected = list(_ALL_SPECIALISTS)
        else:
            selected = ["parashari", "kp", "gochar_varshaphal"]
        reasons.append("broad_question_coverage")

    # A multi-method marriage-timing question benefits from an independent KP
    # house-significator cross-check, even when KP is not named explicitly.
    if (
        domain == "marriage"
        and len(explicit) >= 2
        and "kp" not in selected
        and re.search(r"\b(?:timing|when|deadline|upcoming)\b", clean, re.I)
    ):
        selected.insert(1 if "parashari" in selected else 0, "kp")
        reasons.append("marriage_timing_crosscheck")

    if kp_horary_number is not None and "kp" not in selected:
        selected.append("kp")
        reasons.append("kp_horary_context")

    if emotion == "worried_anxious":
        style: ResponseStyle = "supportive"
    elif deep:
        style = "research"
    elif factual:
        style = "direct"
    else:
        style = "conversational"

    return ConsultationPlan(
        active_systems=tuple(selected),
        response_depth=depth,
        response_style=style,
        reason_codes=tuple(reasons),
    )
