"""Pydantic v2 request and response schemas for ``/api/v1/ai/*`` Multi-Agent Council."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CreateAiSessionRequest(BaseModel):
    """Payload to start a profile-bound AI Astrologer consultation thread."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID
    title: str | None = Field(default=None, max_length=160)


class AiSessionResponse(BaseModel):
    """Serialized consultation thread metadata."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    profile_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class AiSessionListResponse(BaseModel):
    """Paginated owner-scoped list of consultation sessions."""

    model_config = ConfigDict(extra="forbid")

    items: list[AiSessionResponse]
    total: int


class MuhurtaContextSchema(BaseModel):
    """Bounded optional Sumuhurtam v1.8.1 window context for calm AI explanation."""

    model_config = ConfigDict(extra="forbid")

    event_type: str = Field(min_length=2, max_length=64)
    window_start_local: str | None = Field(default=None, max_length=64)
    window_end_local: str | None = Field(default=None, max_length=64)
    priest_tier: Literal["uttama", "shubha"] | None = None
    date_verdict: Literal["good_date", "avoid_date"] | None = None
    muhurta_lagna: str | None = Field(default=None, max_length=64)
    location_name: str | None = Field(default=None, max_length=120)
    auspicious_highlights: list[str] = Field(default_factory=list, max_length=8)
    avoid_reasons_plain: list[str] = Field(default_factory=list, max_length=6)
    methodology_stamp: str | None = Field(default=None, max_length=160)


class ConsultRequest(BaseModel):
    """Consultation turn request with optional KP 1..249 horary & Sumuhurtam context."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=4000)
    kp_horary_number: int | None = Field(default=None, ge=1, le=249)
    muhurta_context: MuhurtaContextSchema | None = None


class SpecialistSummarySchema(BaseModel):
    """Structured opinion returned by one deterministic-grounded specialist agent."""

    model_config = ConfigDict(extra="forbid")

    system: str
    stance: str
    key_findings: str
    timing_window: str
    cited_facts: list[str]
    cited_rule_ids: list[str]
    cancellations_applied: list[str] = Field(default_factory=list)
    tensions_and_caveats: list[str] = Field(default_factory=list)
    confidence: float


class CitedRuleSchema(BaseModel):
    """Approved Knowledge Vault rule retrieved via Hybrid RAG."""

    model_config = ConfigDict(extra="forbid")

    rule_id: str | None = None
    rule_code: str = ""
    title: str
    system: str = "vedic"
    domain: str = "general"
    source_book: str
    source_reference: str = ""
    rrf_score: float = 0.0


class CitedCaseStudySchema(BaseModel):
    """PII-stripped Practice Vault analog precedent retrieved via semantic vector search."""

    model_config = ConfigDict(extra="forbid")

    case_study_id: str
    domain: str = "general"
    chart_summary: str
    expert_guidance: str = ""
    outcome_notes: str = ""
    similarity_score: float = 0.0


class VerificationReportSchema(BaseModel):
    """Deterministic Symbolic Hard-Check Verifier audit summary."""

    model_config = ConfigDict(extra="forbid")

    passed: bool
    checks_run: int
    violations: list[str]
    repaired: bool
    safety_bypass: bool = False
    is_greeting: bool = False
    is_direct_fact: bool = False


class AiMessageResponse(BaseModel):
    """Serialized historical or current message in an AI consultation session."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    session_id: UUID
    role: Literal["user", "assistant"]
    content: str
    emotion_state: str | None = None
    domain: str | None = None
    convergence_score: float | None = None
    convergence_label: str | None = None
    deep_rethink_mode: bool = False
    compassionate_remedy_mode: bool = False
    specialist_summaries: list[SpecialistSummarySchema] = Field(default_factory=list)
    cited_rules: list[CitedRuleSchema] = Field(default_factory=list)
    cited_case_studies: list[CitedCaseStudySchema] = Field(default_factory=list)
    verification_report: VerificationReportSchema | None = None
    safety_bypass: bool = False
    created_at: datetime


class AiMessageListResponse(BaseModel):
    """Session header paired with ordered consultation transcript."""

    model_config = ConfigDict(extra="forbid")

    session: AiSessionResponse
    items: list[AiMessageResponse]


class ConsultResponse(BaseModel):
    """Full Neuro-Symbolic Council consultation output paired with verification & citations."""

    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    user_message_id: UUID
    assistant_message_id: UUID
    response: str
    emotion_state: str
    domain: str
    deep_rethink_mode: bool
    compassionate_remedy_mode: bool
    safety_bypass: bool
    convergence_score: float
    convergence_label: str
    specialist_summaries: list[SpecialistSummarySchema]
    cited_rules: list[CitedRuleSchema]
    cited_case_studies: list[CitedCaseStudySchema] = Field(default_factory=list)
    verification_report: VerificationReportSchema
    created_at: datetime
