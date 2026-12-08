"""AI Phase 2 multi-agent consultation sessions and verified messages tables.

Revision ID: 0006_ai_phase2_chat_sessions
Revises: 0005_ai_phase1_rag_vector_store
Create Date: 2026-12-08 10:35:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0006_ai_phase2_chat_sessions"
down_revision: str | Sequence[str] | None = "0005_ai_phase1_rag_vector_store"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create ai_chat_sessions and ai_chat_messages tables and indexes."""
    op.create_table(
        "ai_chat_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["birth_profiles.id"],
            name=op.f("fk_ai_chat_sessions_profile_id_birth_profiles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_ai_chat_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_chat_sessions")),
    )
    op.create_index(
        "ix_ai_chat_sessions_user_updated",
        "ai_chat_sessions",
        ["user_id", "updated_at"],
        unique=False,
    )
    op.create_index(
        "ix_ai_chat_sessions_user_profile",
        "ai_chat_sessions",
        ["user_id", "profile_id"],
        unique=False,
    )

    op.create_table(
        "ai_chat_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("emotion_state", sa.String(length=32), nullable=True),
        sa.Column("domain", sa.String(length=32), nullable=True),
        sa.Column("convergence_score", sa.Double(), nullable=True),
        sa.Column(
            "active_systems_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "cited_rules_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "verification_report_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "safety_bypass",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "role IN ('user', 'assistant')",
            name=op.f("ck_ai_chat_messages_role_valid"),
        ),
        sa.CheckConstraint(
            "convergence_score IS NULL OR (convergence_score >= 0.0 AND convergence_score <= 1.0)",
            name=op.f("ck_ai_chat_messages_convergence_bounds"),
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["ai_chat_sessions.id"],
            name=op.f("fk_ai_chat_messages_session_id_ai_chat_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_chat_messages")),
    )
    op.create_index(
        "ix_ai_chat_messages_session_created",
        "ai_chat_messages",
        ["session_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop ai_chat_messages and ai_chat_sessions tables and indexes."""
    op.drop_index("ix_ai_chat_messages_session_created", table_name="ai_chat_messages")
    op.drop_table("ai_chat_messages")

    op.drop_index("ix_ai_chat_sessions_user_profile", table_name="ai_chat_sessions")
    op.drop_index("ix_ai_chat_sessions_user_updated", table_name="ai_chat_sessions")
    op.drop_table("ai_chat_sessions")
