"""AI Phase 3 Practice Vault schema upgrade on ``ai_case_studies``.

Revision ID: 0007_ai_phase3_practice_vault
Revises: 0006_ai_phase2_chat_sessions
Create Date: 2026-12-08 14:15:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0007_ai_phase3_practice_vault"
down_revision: str | Sequence[str] | None = "0006_ai_phase2_chat_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add Practice Vault DPO capture/correction columns & update status check constraint."""
    op.drop_constraint(
        op.f("ck_ai_case_studies_status_valid"),
        "ai_case_studies",
        type_="check",
    )
    op.execute("UPDATE ai_case_studies SET status = 'draft' WHERE status = 'pending_review'")
    op.execute("UPDATE ai_case_studies SET status = 'archived' WHERE status = 'rejected'")

    op.alter_column(
        "ai_case_studies",
        "status",
        existing_type=sa.String(length=24),
        server_default=sa.text("'draft'"),
        existing_nullable=False,
    )

    op.add_column(
        "ai_case_studies",
        sa.Column("question_text", sa.Text(), server_default=sa.text("''"), nullable=False),
    )
    op.add_column(
        "ai_case_studies",
        sa.Column("ai_draft_text", sa.Text(), server_default=sa.text("''"), nullable=False),
    )
    op.add_column(
        "ai_case_studies",
        sa.Column(
            "expert_correction_text",
            sa.Text(),
            server_default=sa.text("''"),
            nullable=False,
        ),
    )
    op.add_column(
        "ai_case_studies",
        sa.Column("rating", sa.Integer(), nullable=True),
    )
    op.add_column(
        "ai_case_studies",
        sa.Column("embedding_model", sa.String(length=96), nullable=True),
    )
    op.add_column(
        "ai_case_studies",
        sa.Column("source_session_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "ai_case_studies",
        sa.Column("source_message_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "ai_case_studies",
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "ai_case_studies",
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_foreign_key(
        op.f("fk_ai_case_studies_approved_by_user_id_users"),
        "ai_case_studies",
        "users",
        ["approved_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        op.f("ck_ai_case_studies_status_valid"),
        "ai_case_studies",
        "status IN ('draft', 'approved', 'archived')",
    )
    op.create_check_constraint(
        op.f("ck_ai_case_studies_rating_bounds"),
        "ai_case_studies",
        "rating IS NULL OR (rating >= 1 AND rating <= 5)",
    )
    op.create_index(
        "ix_ai_case_studies_source_message_id",
        "ai_case_studies",
        ["source_message_id"],
        unique=True,
        postgresql_where=sa.text("source_message_id IS NOT NULL"),
    )


def downgrade() -> None:
    """Revert ai_case_studies Practice Vault extensions back to 0006 baseline."""
    op.drop_index("ix_ai_case_studies_source_message_id", table_name="ai_case_studies")
    op.drop_constraint(
        op.f("ck_ai_case_studies_rating_bounds"),
        "ai_case_studies",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_ai_case_studies_status_valid"),
        "ai_case_studies",
        type_="check",
    )
    op.drop_constraint(
        op.f("fk_ai_case_studies_approved_by_user_id_users"),
        "ai_case_studies",
        type_="foreignkey",
    )

    op.drop_column("ai_case_studies", "approved_at")
    op.drop_column("ai_case_studies", "approved_by_user_id")
    op.drop_column("ai_case_studies", "source_message_id")
    op.drop_column("ai_case_studies", "source_session_id")
    op.drop_column("ai_case_studies", "embedding_model")
    op.drop_column("ai_case_studies", "rating")
    op.drop_column("ai_case_studies", "expert_correction_text")
    op.drop_column("ai_case_studies", "ai_draft_text")
    op.drop_column("ai_case_studies", "question_text")

    op.execute("UPDATE ai_case_studies SET status = 'pending_review' WHERE status = 'draft'")
    op.execute("UPDATE ai_case_studies SET status = 'rejected' WHERE status = 'archived'")
    op.alter_column(
        "ai_case_studies",
        "status",
        existing_type=sa.String(length=24),
        server_default=sa.text("'approved'"),
        existing_nullable=False,
    )
    op.create_check_constraint(
        op.f("ck_ai_case_studies_status_valid"),
        "ai_case_studies",
        "status IN ('pending_review', 'approved', 'rejected')",
    )
