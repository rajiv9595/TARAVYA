"""Lock backend-owned public tables against unrestricted PostgREST access.

Revision ID: 0009_public_api_lockdown
Revises: 0008_outcome_default

Security fix: every backend-owned public table must have RLS enabled. The
application accesses PostgreSQL through SQLAlchemy; this migration does not
create anon/authenticated policies or change the database owner role.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_public_api_lockdown"
down_revision: str | Sequence[str] | None = "0008_outcome_default"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Audited against the 14 exposed application tables in taravya-production.
# Keep this list current when introducing new backend-owned public tables.
_BACKEND_TABLES: tuple[str, ...] = (
    "alembic_version",
    "users",
    "birth_profiles",
    "chart_snapshots",
    "refresh_tokens",
    "idempotency_keys",
    "background_jobs",
    "dead_letter_jobs",
    "webhook_events",
    "ai_ingestion_jobs",
    "ai_astrological_rules",
    "ai_chat_sessions",
    "ai_chat_messages",
    "ai_case_studies",
)


def upgrade() -> None:
    bind = op.get_bind()
    present_roles = (
        bind.execute(
            sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')")
        )
        .scalars()
        .all()
    )

    for table_name in _BACKEND_TABLES:
        # RLS blocks access even when an inherited PUBLIC grant exists.
        op.execute(sa.text(f'ALTER TABLE public."{table_name}" ENABLE ROW LEVEL SECURITY'))
        for role_name in present_roles:
            # The only dynamic role names are restricted by the SQL query above.
            op.execute(
                sa.text(f'REVOKE ALL PRIVILEGES ON TABLE public."{table_name}" FROM "{role_name}"')
            )

    for role_name in present_roles:
        op.execute(
            sa.text(f'REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM "{role_name}"')
        )
        # Supabase historically auto-granted Data API roles on objects created
        # by the migration owner. Harden future backend-owned tables as well.
        # Omitting FOR ROLE deliberately selects the current database role:
        # postgres on Supabase, taravya in isolated CI.
        op.execute(
            sa.text(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                f'REVOKE ALL PRIVILEGES ON TABLES FROM "{role_name}"'
            )
        )
        op.execute(
            sa.text(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                f'REVOKE ALL PRIVILEGES ON SEQUENCES FROM "{role_name}"'
            )
        )


def downgrade() -> None:
    # Intentional no-op: disabling RLS/regranting public CRUD on downgrade would
    # reopen the incident. A DBA must review any exceptional access rollback.
    pass
