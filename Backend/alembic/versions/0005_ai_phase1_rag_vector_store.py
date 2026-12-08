"""AI Phase 1 pgvector extension, knowledge vault tables, and developer role constraint.

Revision ID: 0005_ai_phase1_rag_vector_store
Revises: 0004_milestone5_auth_tokens
Create Date: 2026-12-08 09:50:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0005_ai_phase1_rag_vector_store"
down_revision: str | Sequence[str] | None = "0004_milestone5_auth_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RULE_SEARCH_VECTOR_SQL = (
    "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(system, '') || ' ' || coalesce(domain, '') "
    "|| ' ' || coalesce(source_book, '')), 'B') || "
    "setweight(to_tsvector('english', coalesce(effect_text, '')), 'C')"
)

_SYSTEMS_CHECK = "system IN ('vedic', 'kp', 'western', 'lal_kitab', 'varshaphal', 'prashna', 'remedies', 'general')"
_DOMAINS_CHECK = "domain IN ('career', 'relationships', 'health', 'wealth', 'spirituality', 'timing', 'remedies', 'dosha', 'general')"
_DEFAULT_DOMAINS_CHECK = "default_domain IN ('career', 'relationships', 'health', 'wealth', 'spirituality', 'timing', 'remedies', 'dosha', 'general')"


def upgrade() -> None:
    """Enable pgvector, widen users.role check constraint, and create AI knowledge tables."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.drop_constraint(op.f("ck_users_role_valid"), "users", type_="check")
    op.create_check_constraint(
        op.f("ck_users_role_valid"),
        "users",
        "role IN ('user', 'admin', 'developer')",
    )

    op.create_table(
        "ai_ingestion_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("background_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("source_title", sa.String(length=240), nullable=False),
        sa.Column("source_book", sa.String(length=180), nullable=False),
        sa.Column(
            "system",
            sa.String(length=32),
            server_default=sa.text("'vedic'"),
            nullable=False,
        ),
        sa.Column(
            "default_domain",
            sa.String(length=64),
            server_default=sa.text("'general'"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=24),
            server_default=sa.text("'queued'"),
            nullable=False,
        ),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column(
            "chunk_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "extracted_rules_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "source_type IN ('text', 'pdf')",
            name=op.f("ck_ai_ingestion_jobs_source_type_valid"),
        ),
        sa.CheckConstraint(
            _SYSTEMS_CHECK,
            name=op.f("ck_ai_ingestion_jobs_system_valid"),
        ),
        sa.CheckConstraint(
            _DEFAULT_DOMAINS_CHECK,
            name=op.f("ck_ai_ingestion_jobs_default_domain_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name=op.f("ck_ai_ingestion_jobs_status_valid"),
        ),
        sa.CheckConstraint(
            "chunk_count >= 0 AND extracted_rules_count >= 0",
            name=op.f("ck_ai_ingestion_jobs_counts_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["background_job_id"],
            ["background_jobs.id"],
            name=op.f("fk_ai_ingestion_jobs_background_job_id_background_jobs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_ingestion_jobs_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_ingestion_jobs")),
    )
    op.create_index(
        "ix_ai_ingestion_jobs_status_created",
        "ai_ingestion_jobs",
        ["status", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_ai_ingestion_jobs_created_by",
        "ai_ingestion_jobs",
        ["created_by_user_id"],
        unique=False,
    )

    op.create_table(
        "ai_astrological_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rule_code", sa.String(length=96), nullable=False),
        sa.Column("system", sa.String(length=32), nullable=False),
        sa.Column("domain", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column(
            "condition_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("effect_text", sa.Text(), nullable=False),
        sa.Column("source_book", sa.String(length=180), nullable=False),
        sa.Column(
            "source_reference",
            sa.String(length=180),
            server_default=sa.text("''"),
            nullable=False,
        ),
        sa.Column(
            "confidence",
            sa.Double(),
            server_default=sa.text("0.85"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=24),
            server_default=sa.text("'pending_review'"),
            nullable=False,
        ),
        sa.Column("ingestion_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("embedding", Vector(768), nullable=True),
        sa.Column("embedding_model", sa.String(length=96), nullable=True),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(_RULE_SEARCH_VECTOR_SQL, persisted=True),
            nullable=True,
        ),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            _SYSTEMS_CHECK,
            name=op.f("ck_ai_astrological_rules_system_valid"),
        ),
        sa.CheckConstraint(
            _DOMAINS_CHECK,
            name=op.f("ck_ai_astrological_rules_domain_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('pending_review', 'approved', 'rejected')",
            name=op.f("ck_ai_astrological_rules_status_valid"),
        ),
        sa.CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name=op.f("ck_ai_astrological_rules_confidence_bounds"),
        ),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_astrological_rules_approved_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["ingestion_job_id"],
            ["ai_ingestion_jobs.id"],
            name=op.f("fk_ai_astrological_rules_ingestion_job_id_ai_ingestion_jobs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_astrological_rules")),
        sa.UniqueConstraint("rule_code", name=op.f("uq_ai_astrological_rules_rule_code")),
    )
    op.create_index(
        "ix_ai_rules_status_system_domain",
        "ai_astrological_rules",
        ["status", "system", "domain"],
        unique=False,
    )
    op.create_index(
        "ix_ai_rules_source_book",
        "ai_astrological_rules",
        ["source_book"],
        unique=False,
    )
    op.create_index(
        "ix_ai_rules_ingestion_job_id",
        "ai_astrological_rules",
        ["ingestion_job_id"],
        unique=False,
    )
    op.create_index(
        "ix_ai_rules_search_vector_gin",
        "ai_astrological_rules",
        ["search_vector"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_ai_rules_embedding_hnsw",
        "ai_astrological_rules",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
        postgresql_where=sa.text("status = 'approved' AND embedding IS NOT NULL"),
    )

    op.create_table(
        "ai_case_studies",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_code", sa.String(length=96), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column(
            "system",
            sa.String(length=32),
            server_default=sa.text("'vedic'"),
            nullable=False,
        ),
        sa.Column(
            "domain",
            sa.String(length=64),
            server_default=sa.text("'general'"),
            nullable=False,
        ),
        sa.Column("chart_summary_text", sa.Text(), nullable=False),
        sa.Column("outcome_notes", sa.Text(), nullable=False),
        sa.Column(
            "signatures_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "source_reference",
            sa.String(length=180),
            server_default=sa.text("''"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=24),
            server_default=sa.text("'approved'"),
            nullable=False,
        ),
        sa.Column("embedding", Vector(768), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            _SYSTEMS_CHECK,
            name=op.f("ck_ai_case_studies_system_valid"),
        ),
        sa.CheckConstraint(
            _DOMAINS_CHECK,
            name=op.f("ck_ai_case_studies_domain_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('pending_review', 'approved', 'rejected')",
            name=op.f("ck_ai_case_studies_status_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_case_studies")),
        sa.UniqueConstraint("case_code", name=op.f("uq_ai_case_studies_case_code")),
    )
    op.create_index(
        "ix_ai_case_studies_status_system_domain",
        "ai_case_studies",
        ["status", "system", "domain"],
        unique=False,
    )
    op.create_index(
        "ix_ai_case_studies_embedding_hnsw",
        "ai_case_studies",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
        postgresql_where=sa.text("status = 'approved' AND embedding IS NOT NULL"),
    )


def downgrade() -> None:
    """Drop AI knowledge tables and restore users.role check constraint."""
    op.drop_index("ix_ai_case_studies_embedding_hnsw", table_name="ai_case_studies")
    op.drop_index("ix_ai_case_studies_status_system_domain", table_name="ai_case_studies")
    op.drop_table("ai_case_studies")

    op.drop_index("ix_ai_rules_embedding_hnsw", table_name="ai_astrological_rules")
    op.drop_index("ix_ai_rules_search_vector_gin", table_name="ai_astrological_rules")
    op.drop_index("ix_ai_rules_ingestion_job_id", table_name="ai_astrological_rules")
    op.drop_index("ix_ai_rules_source_book", table_name="ai_astrological_rules")
    op.drop_index("ix_ai_rules_status_system_domain", table_name="ai_astrological_rules")
    op.drop_table("ai_astrological_rules")

    op.drop_index("ix_ai_ingestion_jobs_created_by", table_name="ai_ingestion_jobs")
    op.drop_index("ix_ai_ingestion_jobs_status_created", table_name="ai_ingestion_jobs")
    op.drop_table("ai_ingestion_jobs")

    op.drop_constraint(op.f("ck_users_role_valid"), "users", type_="check")
    op.create_check_constraint(
        op.f("ck_users_role_valid"),
        "users",
        "role IN ('user', 'admin')",
    )
