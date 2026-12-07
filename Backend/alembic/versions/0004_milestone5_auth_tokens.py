"""Milestone 5 JWT authentication, refresh tokens, and user ownership scoping.

Revision ID: 0004_milestone5_auth_tokens
Revises: 0003_milestone4_jobs_webhooks
Create Date: 2026-12-07 16:50:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004_milestone5_auth_tokens"
down_revision: str | Sequence[str] | None = "0003_milestone4_jobs_webhooks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add auth columns, refresh_tokens table, and user ownership / idempotency scoping."""
    # 1. Extend users with local password hash seam and role
    op.add_column("users", sa.Column("password_hash", sa.String(length=255), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "role",
            sa.String(length=24),
            server_default=sa.text("'user'"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_users_role_valid"),
        "users",
        "role IN ('user', 'admin')",
    )

    # 2. Create refresh_tokens table with hashed token storage and family lineage
    op.create_table(
        "refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("family_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_refresh_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"], unique=False)
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"], unique=False)
    op.create_index("ix_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"], unique=False)

    # 3. Scope background_jobs ownership & per-user idempotency keys
    op.add_column(
        "background_jobs",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_background_jobs_user_id_users"),
        "background_jobs",
        "users",
        ["user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_background_jobs_user_id", "background_jobs", ["user_id"], unique=False)
    op.drop_constraint("uq_background_jobs_idempotency_key", "background_jobs", type_="unique")
    op.create_unique_constraint(
        "uq_background_jobs_user_idempotency_key",
        "background_jobs",
        ["user_id", "idempotency_key"],
        postgresql_nulls_not_distinct=True,
    )

    # 4. Scope idempotency_keys PK by actor_scope so distinct users never collide
    op.add_column(
        "idempotency_keys",
        sa.Column(
            "actor_scope",
            sa.String(length=64),
            server_default=sa.text("'anon'"),
            nullable=False,
        ),
    )
    op.drop_index("ix_idempotency_keys_key_endpoint_hash", table_name="idempotency_keys")
    op.drop_constraint(op.f("pk_idempotency_keys"), "idempotency_keys", type_="primary")
    op.create_primary_key(
        op.f("pk_idempotency_keys"),
        "idempotency_keys",
        ["idempotency_key", "endpoint", "actor_scope"],
    )
    op.create_index(
        "ix_idempotency_keys_key_endpoint_hash",
        "idempotency_keys",
        ["idempotency_key", "endpoint", "actor_scope", "request_hash"],
        unique=False,
    )


def downgrade() -> None:
    """Revert Milestone 5 auth, refresh_tokens, and ownership scoping columns."""
    op.drop_index("ix_idempotency_keys_key_endpoint_hash", table_name="idempotency_keys")
    op.drop_constraint(op.f("pk_idempotency_keys"), "idempotency_keys", type_="primary")
    op.create_primary_key(
        op.f("pk_idempotency_keys"),
        "idempotency_keys",
        ["idempotency_key", "endpoint"],
    )
    op.create_index(
        "ix_idempotency_keys_key_endpoint_hash",
        "idempotency_keys",
        ["idempotency_key", "endpoint", "request_hash"],
        unique=False,
    )
    op.drop_column("idempotency_keys", "actor_scope")

    op.drop_constraint(
        "uq_background_jobs_user_idempotency_key",
        "background_jobs",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_background_jobs_idempotency_key",
        "background_jobs",
        ["idempotency_key"],
    )
    op.drop_index("ix_background_jobs_user_id", table_name="background_jobs")
    op.drop_constraint(
        op.f("fk_background_jobs_user_id_users"),
        "background_jobs",
        type_="foreignkey",
    )
    op.drop_column("background_jobs", "user_id")

    op.drop_index("ix_refresh_tokens_expires_at", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_family_id", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")

    op.drop_constraint(op.f("ck_users_role_valid"), "users", type_="check")
    op.drop_column("users", "role")
    op.drop_column("users", "password_hash")
