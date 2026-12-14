"""Database hardening regression: public app tables are RLS-protected.

This offline CI test does not authenticate against Supabase's public Data API.
Production grant/advisor verification is a separate release gate.
"""

from __future__ import annotations

import pytest
import sqlalchemy as sa
from src.core.config import Settings
from src.core.database import create_async_db_engine

_BACKEND_TABLES = (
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


@pytest.mark.integration
@pytest.mark.asyncio
async def test_backend_public_tables_have_rls_and_no_data_api_grants(
    integration_settings: Settings,
) -> None:
    engine = create_async_db_engine(integration_settings)
    try:
        async with engine.connect() as conn:
            rows = (
                await conn.execute(
                    sa.text(
                        """
                        SELECT c.relname, c.relrowsecurity
                          FROM pg_class AS c
                         WHERE c.relnamespace = 'public'::regnamespace
                           AND c.relkind = 'r'
                           AND c.relname = ANY(:table_names)
                        """
                    ),
                    {"table_names": list(_BACKEND_TABLES)},
                )
            ).all()
            assert len(rows) == len(_BACKEND_TABLES)
            assert {row[0] for row in rows} == set(_BACKEND_TABLES)
            assert all(row[1] is True for row in rows)

            # The official CI Postgres image may omit Supabase-specific roles.
            # If those roles exist, enforce their lack of table DML grants.
            exposed = (
                await conn.execute(
                    sa.text(
                        """
                        SELECT r.rolname, c.relname,
                               has_table_privilege(r.rolname, c.oid, 'SELECT'),
                               has_table_privilege(r.rolname, c.oid, 'INSERT'),
                               has_table_privilege(r.rolname, c.oid, 'UPDATE'),
                               has_table_privilege(r.rolname, c.oid, 'DELETE')
                          FROM pg_roles r CROSS JOIN pg_class c
                         WHERE r.rolname IN ('anon', 'authenticated')
                           AND c.relnamespace = 'public'::regnamespace
                           AND c.relkind = 'r'
                           AND c.relname = ANY(:table_names)
                        """
                    ),
                    {"table_names": list(_BACKEND_TABLES)},
                )
            ).all()
            assert all(not any(row[2:]) for row in exposed)

            # The CI fixture grants sequence privileges before the 0009 upgrade.
            # Confirm the migration also removes those indirect write capabilities.
            sequence_grants = (
                await conn.execute(
                    sa.text(
                        """
                        SELECT r.rolname, c.relname,
                               has_sequence_privilege(r.rolname, c.oid, 'USAGE'),
                               has_sequence_privilege(r.rolname, c.oid, 'SELECT'),
                               has_sequence_privilege(r.rolname, c.oid, 'UPDATE')
                          FROM pg_roles r CROSS JOIN pg_class c
                         WHERE r.rolname IN ('anon', 'authenticated')
                           AND c.relnamespace = 'public'::regnamespace
                           AND c.relkind = 'S'
                        """
                    )
                )
            ).all()
            assert all(not any(row[2:]) for row in sequence_grants)
    finally:
        await engine.dispose()
