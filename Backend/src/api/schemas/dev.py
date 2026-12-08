"""Pydantic v2 request and response schemas for ``/api/v1/dev/*`` Knowledge Gateway."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

AstroSystemLiteral = Literal[
    "vedic",
    "kp",
    "western",
    "lal_kitab",
    "varshaphal",
    "prashna",
    "remedies",
    "general",
]

AstroDomainLiteral = Literal[
    "career",
    "relationships",
    "health",
    "wealth",
    "spirituality",
    "timing",
    "remedies",
    "dosha",
    "general",
]

RuleStatusLiteral = Literal["pending_review", "approved", "rejected"]
CaseStudyStatusLiteral = Literal["draft", "approved", "archived"]
IngestionStatusLiteral = Literal["queued", "running", "completed", "failed"]


class DevAccessResponse(BaseModel):
    """Confirmation payload returned by ``GET /api/v1/dev/access``."""

    model_config = ConfigDict(extra="forbid")

    authorized: bool
    user_id: UUID
    email: str
    role: str
    auth_reason: Literal["developer_role", "allowlisted_email"]


class RuleSummaryCounts(BaseModel):
    """Aggregate rule counts by moderation and vector-indexing state."""

    model_config = ConfigDict(extra="forbid")

    total: int
    approved: int
    pending_review: int
    rejected: int
    indexed_approved: int


class AstrologicalRuleResponse(BaseModel):
    """Serialized atomic astrological rule without raw 768-dim vector payload."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    rule_code: str
    system: AstroSystemLiteral
    domain: AstroDomainLiteral
    title: str
    condition_json: dict[str, Any]
    effect_text: str
    source_book: str
    source_reference: str
    confidence: float
    status: RuleStatusLiteral
    ingestion_job_id: UUID | None
    embedding_model: str | None
    has_embedding: bool
    approved_by_user_id: UUID | None
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class RuleListResponse(BaseModel):
    """Paginated listing of rules alongside vault status counters."""

    model_config = ConfigDict(extra="forbid")

    items: list[AstrologicalRuleResponse]
    total: int
    limit: int
    offset: int
    summary: RuleSummaryCounts


class RuleCreateRequest(BaseModel):
    """Payload to manually insert a classical or empirical rule."""

    model_config = ConfigDict(extra="forbid")

    rule_code: str = Field(min_length=2, max_length=96)
    system: AstroSystemLiteral = "vedic"
    domain: AstroDomainLiteral = "general"
    title: str = Field(min_length=2, max_length=240)
    condition_json: dict[str, Any] = Field(default_factory=dict)
    effect_text: str = Field(min_length=3, max_length=10000)
    source_book: str = Field(min_length=2, max_length=180)
    source_reference: str = Field(default="", max_length=180)
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)
    status: RuleStatusLiteral = "pending_review"


class RulePatchRequest(BaseModel):
    """Partial update payload allowing edits, approval, or rejection of a rule."""

    model_config = ConfigDict(extra="forbid")

    status: RuleStatusLiteral | None = None
    system: AstroSystemLiteral | None = None
    domain: AstroDomainLiteral | None = None
    title: str | None = Field(default=None, min_length=2, max_length=240)
    condition_json: dict[str, Any] | None = None
    effect_text: str | None = Field(default=None, min_length=3, max_length=10000)
    source_book: str | None = Field(default=None, min_length=2, max_length=180)
    source_reference: str | None = Field(default=None, max_length=180)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _ensure_non_empty_patch(self) -> Self:
        fields = (
            self.status,
            self.system,
            self.domain,
            self.title,
            self.condition_json,
            self.effect_text,
            self.source_book,
            self.source_reference,
            self.confidence,
        )
        if all(item is None for item in fields):
            raise ValueError("At least one field must be provided when updating a rule.")
        return self


class RuleBulkActionRequest(BaseModel):
    """Bulk moderation (approve/reject) or deletion request for Knowledge Vault rules."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "reject", "delete"]
    rule_ids: list[UUID] | None = Field(default=None, max_length=1000)
    apply_to_filter: bool = False
    status: RuleStatusLiteral | None = None
    system: AstroSystemLiteral | None = None
    domain: AstroDomainLiteral | None = None
    search: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _ensure_targets(self) -> Self:
        has_ids = bool(self.rule_ids and len(self.rule_ids) > 0)
        if not has_ids and not self.apply_to_filter:
            raise ValueError("Either rule_ids or apply_to_filter=True must be provided.")
        return self


class RuleBulkActionResponse(BaseModel):
    """Summary returned after bulk moderation or deletion of Knowledge Vault rules."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "reject", "delete"]
    affected_count: int
    embedded_count: int = 0
    summary: RuleSummaryCounts


class TextIngestRequest(BaseModel):
    """JSON payload for submitting plain classical text / commentary for ingestion."""

    model_config = ConfigDict(extra="forbid")

    source_title: str = Field(min_length=2, max_length=240)
    source_book: str = Field(min_length=2, max_length=180)
    system: AstroSystemLiteral = "vedic"
    default_domain: AstroDomainLiteral = "general"
    raw_text: str = Field(min_length=10, max_length=500000)


class IngestionJobResponse(BaseModel):
    """Serialized knowledge ingestion ledger status."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    background_job_id: UUID | None
    source_type: Literal["text", "pdf"]
    source_title: str
    source_book: str
    system: AstroSystemLiteral
    default_domain: AstroDomainLiteral
    status: IngestionStatusLiteral
    chunk_count: int
    extracted_rules_count: int
    error_message: str | None
    metadata_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class IngestionJobListResponse(BaseModel):
    """Paginated list of recent ingestion jobs."""

    model_config = ConfigDict(extra="forbid")

    items: list[IngestionJobResponse]
    total: int


class RagSearchRequest(BaseModel):
    """Query payload for Hybrid RAG (HNSW cosine + TSVECTOR + RRF) diagnostics."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=1000)
    system: AstroSystemLiteral | None = None
    domain: AstroDomainLiteral | None = None
    limit: int = Field(default=10, ge=1, le=30)
    rrf_k: int = Field(default=60, ge=1, le=200)


class RagSearchHitResponse(BaseModel):
    """Single Hybrid RAG result item with dense, sparse, and RRF rank metrics."""

    model_config = ConfigDict(extra="forbid")

    rule: AstrologicalRuleResponse
    rrf_score: float
    dense_rank: int | None
    sparse_rank: int | None
    dense_similarity: float | None
    sparse_bm25_score: float | None


class RagSearchResponse(BaseModel):
    """Complete Hybrid RAG diagnostic response with latency breakdown."""

    model_config = ConfigDict(extra="forbid")

    query: str
    system_filter: AstroSystemLiteral | None
    domain_filter: AstroDomainLiteral | None
    rrf_k: int
    embedding_model: str
    dense_candidate_count: int
    sparse_candidate_count: int
    embed_latency_ms: float
    dense_latency_ms: float
    sparse_latency_ms: float
    total_latency_ms: float
    hits: list[RagSearchHitResponse]


class CaseStudySummaryCounts(BaseModel):
    """Aggregate Practice Vault counts by status, indexed vectors, and DPO-ready pairs."""

    model_config = ConfigDict(extra="forbid")

    total: int
    draft: int
    approved: int
    archived: int
    indexed_approved: int
    dpo_ready: int


class CaseStudyResponse(BaseModel):
    """Serialized PII-stripped Practice Vault case study without raw embedding payload."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    case_code: str
    title: str
    system: AstroSystemLiteral
    domain: AstroDomainLiteral
    chart_summary_text: str
    question_text: str
    ai_draft_text: str
    expert_correction_text: str
    outcome_notes: str
    rating: int | None
    signatures_json: dict[str, Any]
    source_reference: str
    status: CaseStudyStatusLiteral
    embedding_model: str | None
    has_embedding: bool
    source_session_id: UUID | None
    source_message_id: UUID | None
    approved_by_user_id: UUID | None
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CaseStudyListResponse(BaseModel):
    """Paginated Practice Vault listing alongside aggregate status counters."""

    model_config = ConfigDict(extra="forbid")

    items: list[CaseStudyResponse]
    total: int
    limit: int
    offset: int
    summary: CaseStudySummaryCounts


class CaseStudyCaptureRequest(BaseModel):
    """Payload to capture & anonymize an owned AI Astrologer chat message into Practice Vault."""

    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    message_id: UUID


class CaseStudyCreateRequest(BaseModel):
    """Payload to manually insert an anonymized case study into Practice Vault."""

    model_config = ConfigDict(extra="forbid")

    case_code: str = Field(min_length=2, max_length=96)
    title: str = Field(min_length=2, max_length=240)
    system: AstroSystemLiteral = "vedic"
    domain: AstroDomainLiteral = "general"
    chart_summary_text: str = Field(min_length=2, max_length=5000)
    question_text: str = Field(min_length=1, max_length=4000)
    ai_draft_text: str = Field(default="", max_length=20000)
    expert_correction_text: str = Field(default="", max_length=20000)
    outcome_notes: str = Field(default="", max_length=10000)
    rating: int | None = Field(default=None, ge=1, le=5)
    signatures_json: dict[str, Any] = Field(default_factory=dict)
    source_reference: str = Field(default="", max_length=180)
    status: CaseStudyStatusLiteral = "draft"


class CaseStudyPatchRequest(BaseModel):
    """Partial update allowing expert correction, rating, outcome notes, or status transition."""

    model_config = ConfigDict(extra="forbid")

    status: CaseStudyStatusLiteral | None = None
    system: AstroSystemLiteral | None = None
    domain: AstroDomainLiteral | None = None
    title: str | None = Field(default=None, min_length=2, max_length=240)
    chart_summary_text: str | None = Field(default=None, min_length=2, max_length=5000)
    question_text: str | None = Field(default=None, min_length=1, max_length=4000)
    ai_draft_text: str | None = Field(default=None, max_length=20000)
    expert_correction_text: str | None = Field(default=None, max_length=20000)
    outcome_notes: str | None = Field(default=None, max_length=10000)
    rating: int | None = Field(default=None, ge=1, le=5)
    source_reference: str | None = Field(default=None, max_length=180)

    @model_validator(mode="after")
    def _ensure_non_empty_patch(self) -> Self:
        fields = (
            self.status,
            self.system,
            self.domain,
            self.title,
            self.chart_summary_text,
            self.question_text,
            self.ai_draft_text,
            self.expert_correction_text,
            self.outcome_notes,
            self.rating,
            self.source_reference,
        )
        if all(item is None for item in fields):
            raise ValueError("At least one field must be provided when updating a case study.")
        return self
