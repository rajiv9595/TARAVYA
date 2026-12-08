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
