"""AI Phase 1 knowledge vault ORM models (`ai_astrological_rules`, `ai_ingestion_jobs`, `ai_case_studies`)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Final

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.database import Base

ASTRO_SYSTEMS: Final[tuple[str, ...]] = (
    "vedic",
    "kp",
    "western",
    "lal_kitab",
    "varshaphal",
    "prashna",
    "remedies",
    "general",
)

ASTRO_DOMAINS: Final[tuple[str, ...]] = (
    "career",
    "relationships",
    "health",
    "wealth",
    "spirituality",
    "timing",
    "remedies",
    "dosha",
    "general",
)

RULE_STATUSES: Final[tuple[str, ...]] = (
    "pending_review",
    "approved",
    "rejected",
)

CASE_STUDY_STATUSES: Final[tuple[str, ...]] = (
    "draft",
    "approved",
    "archived",
)

INGESTION_STATUSES: Final[tuple[str, ...]] = (
    "queued",
    "running",
    "completed",
    "failed",
)

RULE_SEARCH_VECTOR_SQL: Final[str] = (
    "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(system, '') || ' ' || coalesce(domain, '') "
    "|| ' ' || coalesce(source_book, '')), 'B') || "
    "setweight(to_tsvector('english', coalesce(effect_text, '')), 'C')"
)

EMBEDDING_VECTOR_DIM: Final[int] = 768


class IngestionJob(Base):
    """Persistent knowledge-source extraction & ingestion ledger (`ai_ingestion_jobs`)."""

    __tablename__ = "ai_ingestion_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    background_job_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("background_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    source_title: Mapped[str] = mapped_column(String(240), nullable=False)
    source_book: Mapped[str] = mapped_column(String(180), nullable=False)
    system: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="vedic",
        server_default=text("'vedic'"),
    )
    default_domain: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="general",
        server_default=text("'general'"),
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="queued",
        server_default=text("'queued'"),
    )
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    extracted_rules_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    extracted_rules: Mapped[list[AstrologicalRule]] = relationship(
        "AstrologicalRule",
        back_populates="ingestion_job",
        lazy="raise",
    )

    __table_args__ = (
        CheckConstraint("source_type IN ('text', 'pdf')", name="source_type_valid"),
        CheckConstraint(
            "system IN ('vedic', 'kp', 'western', 'lal_kitab', 'varshaphal', 'prashna', 'remedies', 'general')",
            name="system_valid",
        ),
        CheckConstraint(
            "default_domain IN ('career', 'relationships', 'health', 'wealth', 'spirituality', 'timing', 'remedies', 'dosha', 'general')",
            name="default_domain_valid",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="status_valid",
        ),
        CheckConstraint(
            "chunk_count >= 0 AND extracted_rules_count >= 0",
            name="counts_non_negative",
        ),
        Index("ix_ai_ingestion_jobs_status_created", "status", "created_at"),
        Index("ix_ai_ingestion_jobs_created_by", "created_by_user_id"),
    )


class AstrologicalRule(Base):
    """Atomic classical/empirical astrological rule indexed for Hybrid RAG (`ai_astrological_rules`)."""

    __tablename__ = "ai_astrological_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    rule_code: Mapped[str] = mapped_column(String(96), nullable=False, unique=True)
    system: Mapped[str] = mapped_column(String(32), nullable=False)
    domain: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    condition_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    effect_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_book: Mapped[str] = mapped_column(String(180), nullable=False)
    source_reference: Mapped[str] = mapped_column(
        String(180),
        nullable=False,
        default="",
        server_default=text("''"),
    )
    confidence: Mapped[float] = mapped_column(
        Double,
        nullable=False,
        default=0.85,
        server_default=text("0.85"),
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="pending_review",
        server_default=text("'pending_review'"),
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ai_ingestion_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(EMBEDDING_VECTOR_DIM),
        nullable=True,
    )
    embedding_model: Mapped[str | None] = mapped_column(String(96), nullable=True)
    search_vector: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(RULE_SEARCH_VECTOR_SQL, persisted=True),
        nullable=True,
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        server_default=func.now(),
    )

    ingestion_job: Mapped[IngestionJob | None] = relationship(
        "IngestionJob",
        back_populates="extracted_rules",
        lazy="raise",
    )

    __table_args__ = (
        CheckConstraint(
            "system IN ('vedic', 'kp', 'western', 'lal_kitab', 'varshaphal', 'prashna', 'remedies', 'general')",
            name="system_valid",
        ),
        CheckConstraint(
            "domain IN ('career', 'relationships', 'health', 'wealth', 'spirituality', 'timing', 'remedies', 'dosha', 'general')",
            name="domain_valid",
        ),
        CheckConstraint(
            "status IN ('pending_review', 'approved', 'rejected')",
            name="status_valid",
        ),
        CheckConstraint("confidence >= 0.0 AND confidence <= 1.0", name="confidence_bounds"),
        Index("ix_ai_rules_status_system_domain", "status", "system", "domain"),
        Index("ix_ai_rules_source_book", "source_book"),
        Index("ix_ai_rules_ingestion_job_id", "ingestion_job_id"),
        Index("ix_ai_rules_search_vector_gin", "search_vector", postgresql_using="gin"),
        Index(
            "ix_ai_rules_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_where=text("status = 'approved' AND embedding IS NOT NULL"),
        ),
    )


class CaseStudy(Base):
    """Curated reference case-study vectors for analog retrieval (`ai_case_studies`)."""

    __tablename__ = "ai_case_studies"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    case_code: Mapped[str] = mapped_column(String(96), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    system: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="vedic",
        server_default=text("'vedic'"),
    )
    domain: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="general",
        server_default=text("'general'"),
    )
    chart_summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    question_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default=text("''"),
    )
    ai_draft_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default=text("''"),
    )
    expert_correction_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default=text("''"),
    )
    outcome_notes: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default=text("''"),
    )
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    signatures_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    source_reference: Mapped[str] = mapped_column(
        String(180),
        nullable=False,
        default="",
        server_default=text("''"),
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="draft",
        server_default=text("'draft'"),
    )
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(EMBEDDING_VECTOR_DIM),
        nullable=True,
    )
    embedding_model: Mapped[str | None] = mapped_column(String(96), nullable=True)
    source_session_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
    )
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint(
            "system IN ('vedic', 'kp', 'western', 'lal_kitab', 'varshaphal', 'prashna', 'remedies', 'general')",
            name="system_valid",
        ),
        CheckConstraint(
            "domain IN ('career', 'relationships', 'health', 'wealth', 'spirituality', 'timing', 'remedies', 'dosha', 'general')",
            name="domain_valid",
        ),
        CheckConstraint(
            "status IN ('draft', 'approved', 'archived')",
            name="status_valid",
        ),
        CheckConstraint(
            "rating IS NULL OR (rating >= 1 AND rating <= 5)",
            name="rating_bounds",
        ),
        Index("ix_ai_case_studies_status_system_domain", "status", "system", "domain"),
        Index(
            "ix_ai_case_studies_source_message_id",
            "source_message_id",
            unique=True,
            postgresql_where=text("source_message_id IS NOT NULL"),
        ),
        Index(
            "ix_ai_case_studies_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_where=text("status = 'approved' AND embedding IS NOT NULL"),
        ),
    )
