"""Milestone 3 core relational tables: users, birth_profiles, chart_snapshots, idempotency_keys.

Revision ID: 0002_milestone3_core_tables
Revises: 0001_initial_baseline
Create Date: 2026-12-07 15:20:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_milestone3_core_tables"
down_revision: str | Sequence[str] | None = "0001_initial_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create users, birth_profiles, chart_snapshots, and idempotency_keys tables."""
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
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
        sa.CheckConstraint("version >= 1", name=op.f("ck_users_version_positive")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    op.create_table(
        "birth_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("birth_date", sa.Date(), nullable=False),
        sa.Column("birth_time", sa.Time(), nullable=False),
        sa.Column("latitude", sa.Double(), nullable=False),
        sa.Column("longitude", sa.Double(), nullable=False),
        sa.Column("iana_timezone", sa.String(length=64), nullable=False),
        sa.Column("dst_ambiguity_policy", sa.String(length=16), nullable=False),
        sa.Column("place_name", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "latitude >= -90.0 AND latitude <= 90.0",
            name=op.f("ck_birth_profiles_latitude_bounds"),
        ),
        sa.CheckConstraint(
            "longitude >= -180.0 AND longitude <= 180.0",
            name=op.f("ck_birth_profiles_longitude_bounds"),
        ),
        sa.CheckConstraint(
            "dst_ambiguity_policy IN ('raise', 'earlier', 'later')",
            name=op.f("ck_birth_profiles_dst_policy"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_birth_profiles_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_birth_profiles")),
    )
    op.create_index(
        "ix_birth_profiles_created_id",
        "birth_profiles",
        [sa.literal_column("created_at DESC"), "id"],
        unique=False,
    )
    op.create_index(
        "ix_birth_profiles_user_created",
        "birth_profiles",
        ["user_id", sa.literal_column("created_at DESC"), "id"],
        unique=False,
    )

    op.create_table(
        "chart_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("birth_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chart_type", sa.String(length=32), nullable=False),
        sa.Column("engine_version", sa.String(length=32), nullable=False),
        sa.Column("ayanamsa", sa.String(length=32), nullable=False),
        sa.Column("house_system", sa.String(length=32), nullable=False),
        sa.Column("node_type", sa.String(length=16), nullable=False),
        sa.Column("rule_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "chart_type IN ('vedic', 'kp', 'jaimini', 'western', 'numerology', 'panchang')",
            name=op.f("ck_chart_snapshots_chart_type_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["birth_profile_id"],
            ["birth_profiles.id"],
            name=op.f("fk_chart_snapshots_birth_profile_id_birth_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chart_snapshots")),
        sa.UniqueConstraint(
            "birth_profile_id",
            "chart_type",
            "engine_version",
            "ayanamsa",
            "house_system",
            "node_type",
            "rule_fingerprint",
            name="uq_chart_snapshots_version_key",
        ),
    )
    op.create_index(
        "ix_chart_snapshots_birth_profile_id",
        "chart_snapshots",
        ["birth_profile_id"],
        unique=False,
    )

    op.create_table(
        "idempotency_keys",
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("endpoint", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("response_status_code", sa.Integer(), nullable=True),
        sa.Column("response_body", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('in_progress', 'completed', 'failed')",
            name=op.f("ck_idempotency_keys_status_valid"),
        ),
        sa.PrimaryKeyConstraint("idempotency_key", "endpoint", name=op.f("pk_idempotency_keys")),
    )
    op.create_index(
        "ix_idempotency_keys_expires_at",
        "idempotency_keys",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_idempotency_keys_key_endpoint_hash",
        "idempotency_keys",
        ["idempotency_key", "endpoint", "request_hash"],
        unique=False,
    )


def downgrade() -> None:
    """Drop idempotency_keys, chart_snapshots, birth_profiles, and users tables."""
    op.drop_index("ix_idempotency_keys_key_endpoint_hash", table_name="idempotency_keys")
    op.drop_index("ix_idempotency_keys_expires_at", table_name="idempotency_keys")
    op.drop_table("idempotency_keys")

    op.drop_index("ix_chart_snapshots_birth_profile_id", table_name="chart_snapshots")
    op.drop_table("chart_snapshots")

    op.drop_index("ix_birth_profiles_user_created", table_name="birth_profiles")
    op.drop_index("ix_birth_profiles_created_id", table_name="birth_profiles")
    op.drop_table("birth_profiles")

    op.drop_table("users")
