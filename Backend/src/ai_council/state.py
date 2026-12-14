"""Typed LangGraph state schema & routing vocabulary for the Neuro-Symbolic Council."""

from __future__ import annotations

from typing import Any, Final, Literal, NotRequired, TypedDict

EmotionTone = Literal[
    "calm_curious",
    "worried_anxious",
    "angry_skeptical",
    "urgent_decision",
    "severe_distress",
]

AstroDomain = Literal[
    "career",
    "marriage",
    "finance",
    "health",
    "timing",
    "dosha",
    "remedies",
    "general",
]

SpecialistStance = Literal["favorable", "mixed", "challenging", "neutral"]
ConvergenceLabel = Literal["high_convergence", "moderate_convergence", "divergent"]

VALID_EMOTION_TONES: Final[tuple[EmotionTone, ...]] = (
    "calm_curious",
    "worried_anxious",
    "angry_skeptical",
    "urgent_decision",
    "severe_distress",
)

VALID_ASTRO_DOMAINS: Final[tuple[AstroDomain, ...]] = (
    "career",
    "marriage",
    "finance",
    "health",
    "timing",
    "dosha",
    "remedies",
    "general",
)

VALID_STANCES: Final[tuple[SpecialistStance, ...]] = (
    "favorable",
    "mixed",
    "challenging",
    "neutral",
)

# Normalize AI Phase 2 prompt domains to AI Phase 1 PostgreSQL rule store domain vocabulary.
_RAG_DOMAIN_NORMALIZATION: Final[dict[AstroDomain, str]] = {
    "career": "career",
    "marriage": "relationships",
    "finance": "wealth",
    "health": "health",
    "timing": "timing",
    "dosha": "dosha",
    "remedies": "remedies",
    "general": "general",
}


class CitedCaseStudyItem(TypedDict):
    """Strictly PII-free Practice Vault analog precedent retrieved via vector similarity."""

    case_study_id: str
    domain: str
    chart_summary: str
    expert_guidance: str
    outcome_notes: NotRequired[str]
    similarity_score: float


def normalize_domain_for_rag(domain: AstroDomain) -> str:
    """Map consultation domain label to Phase 1 ``ai_astrological_rules.domain``."""
    return _RAG_DOMAIN_NORMALIZATION.get(domain, "general")


class CouncilState(TypedDict, total=False):
    """Typed graph state shared across all 5 stages of TARAVYA's AI Council."""

    profile_id: str
    session_id: str
    user_message: str
    # Deterministic topic continuity for short elliptical follow-ups. The
    # original user_message remains authoritative and used for safety checks.
    contextualized_question: str
    followup_domain: AstroDomain | None
    conversation_history: list[dict[str, str]]
    kp_horary_number: int | None
    fact_pack: dict[str, Any]

    # Node 0: Affective Emotion & Intent Router
    emotion_state: EmotionTone
    domain: AstroDomain
    rag_domain: str
    is_greeting: bool
    is_direct_fact: bool
    safety_bypass: bool
    deep_rethink_mode: bool
    compassionate_remedy_mode: bool
    active_systems: list[str]
    response_depth: str
    response_style: str
    routing_reason_codes: list[str]

    # Node 1: Hybrid RAG Knowledge Retrieval + Approved Analog Precedents
    cited_rules: list[dict[str, Any]]
    cited_case_studies: list[CitedCaseStudyItem]

    # Node 2: Parallel Multi-System Specialist Agents
    specialist_opinions: list[dict[str, Any]]

    # Node 3: Convergence Judge & Deep Rethink
    convergence_score: float
    convergence_label: ConvergenceLabel
    deep_rethink_notes: str | None
    draft_response: str

    # Node 4: Deterministic Symbolic Hard-Check Verifier
    verification_report: dict[str, Any]
    retry_count: int
    needs_retry: bool
    final_response: str
