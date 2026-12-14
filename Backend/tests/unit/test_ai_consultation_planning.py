"""Regression tests for scoped specialist routing and answer-depth planning."""

from __future__ import annotations

import pytest
from src.ai_council.planning import plan_consultation
from src.ai_council.state import AstroDomain, EmotionTone


@pytest.mark.unit
@pytest.mark.parametrize(
    ("message", "domain", "emotion", "agents", "depth", "style"),
    [
        (
            "What is my 10th house lord?",
            "career",
            "calm_curious",
            ("parashari",),
            "brief",
            "direct",
        ),
        (
            "What is my Moon sign?",
            "general",
            "calm_curious",
            ("parashari",),
            "brief",
            "direct",
        ),
        (
            "Explain how my Moon placement influences my career.",
            "career",
            "calm_curious",
            ("parashari",),
            "balanced",
            "conversational",
        ),
        (
            "Explain my KP cusp sub-lord.",
            "career",
            "calm_curious",
            ("kp",),
            "balanced",
            "conversational",
        ),
        (
            "Explain my Jaimini Atmakaraka.",
            "general",
            "calm_curious",
            ("jaimini",),
            "balanced",
            "conversational",
        ),
        (
            "Explain Saturn's current gochar transit.",
            "timing",
            "calm_curious",
            ("gochar_varshaphal",),
            "balanced",
            "conversational",
        ),
        (
            "Compare D1, D9, D10, KP, Jaimini and transits thoroughly.",
            "career",
            "calm_curious",
            ("parashari", "kp", "jaimini", "gochar_varshaphal"),
            "deep",
            "research",
        ),
        (
            "How is my career growth and promotion outlook this year?",
            "career",
            "calm_curious",
            ("parashari", "kp", "jaimini", "gochar_varshaphal"),
            "balanced",
            "conversational",
        ),
        (
            "I am worried about my upcoming interview.",
            "career",
            "worried_anxious",
            ("parashari", "gochar_varshaphal", "kp"),
            "balanced",
            "supportive",
        ),
        (
            "This is nonsense, prove what my marriage chart shows.",
            "marriage",
            "angry_skeptical",
            ("parashari", "kp", "jaimini", "gochar_varshaphal"),
            "deep",
            "research",
        ),
        (
            "And what about next month?",
            "timing",
            "calm_curious",
            ("parashari", "kp", "jaimini", "gochar_varshaphal"),
            "brief",
            "conversational",
        ),
    ],
)
def test_question_specific_conversation_planning(
    message: str,
    domain: AstroDomain,
    emotion: EmotionTone,
    agents: tuple[str, ...],
    depth: str,
    style: str,
) -> None:
    plan = plan_consultation(message=message, domain=domain, emotion=emotion)
    assert plan.active_systems == agents
    assert plan.response_depth == depth
    assert plan.response_style == style
    assert plan.reason_codes


@pytest.mark.unit
def test_cross_method_question_selects_both_required_specialists() -> None:
    manglik_kp = plan_consultation(
        message="How do Manglik Dosha and KP sub-lords affect marriage?",
        domain="marriage",
        emotion="calm_curious",
    )
    assert manglik_kp.active_systems == ("parashari", "kp")

    dasha_transit = plan_consultation(
        message="How do my Dasha and Gochar transits interact?",
        domain="timing",
        emotion="calm_curious",
    )
    assert dasha_transit.active_systems == ("parashari", "gochar_varshaphal")


@pytest.mark.unit
def test_multimethod_marriage_timing_retains_kp_crosscheck() -> None:
    plan = plan_consultation(
        message=(
            "I am worried Manglik Dosha may affect marriage. "
            "How do Navamsha D-9 and Upapada Lagna view timing?"
        ),
        domain="marriage",
        emotion="worried_anxious",
    )
    assert plan.active_systems == ("parashari", "kp", "jaimini")
    assert "marriage_timing_crosscheck" in plan.reason_codes


@pytest.mark.unit
def test_horary_context_activates_kp_without_unrelated_agents() -> None:
    plan = plan_consultation(
        message="What is my Moon sign?",
        domain="general",
        emotion="calm_curious",
        kp_horary_number=42,
    )
    assert plan.active_systems == ("parashari", "kp")
    assert "kp_horary_context" in plan.reason_codes


@pytest.mark.unit
def test_narrow_specialist_request_does_not_expand_due_to_anxiety() -> None:
    plan = plan_consultation(
        message="Please explain my Jaimini Atmakaraka.",
        domain="general",
        emotion="worried_anxious",
    )
    assert plan.active_systems == ("jaimini",)
    assert plan.response_style == "supportive"


@pytest.mark.unit
def test_comparison_of_two_explicit_systems_does_not_force_four() -> None:
    plan = plan_consultation(
        message="Compare KP and Jaimini in my chart in detail.",
        domain="career",
        emotion="calm_curious",
    )
    assert plan.active_systems == ("kp", "jaimini")
    assert plan.response_depth == "deep"
