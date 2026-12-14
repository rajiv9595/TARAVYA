"""Database hardening regression: public app tables are RLS-protected.

This offline CI test does not authenticate against Supabase's public Data API.
Production grant/advisor verification is a separate release gate.
"""

from __future__ import annotations

import os

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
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


@pytest.mark.integration
@pytest.mark.asyncio
async def test_future_public_objects_do_not_inherit_data_api_grants(
    integration_settings: Settings,
) -> None:
    """Protect against Supabase's pre-existing default ACLs reopening exposure."""
    engine = create_async_db_engine(integration_settings)
    try:
        async with engine.begin() as conn:
            roles = ("anon", "authenticated")
            role_count = await conn.scalar(
                sa.text("SELECT count(*) FROM pg_roles WHERE rolname IN ('anon', 'authenticated')")
            )
            if role_count != len(roles):
                # Developers may run integration tests against plain PostgreSQL.
                # GitHub CI deliberately creates both roles before migration 0009.
                if os.getenv("CI") == "true":
                    pytest.fail("CI must exercise both simulated Supabase Data API roles")
                pytest.skip("Requires both Supabase Data API database roles")

            # DDL is transactional: failure rolls back the probe objects.
            await conn.execute(sa.text("CREATE TABLE public._taravya_acl_probe (id integer)"))
            await conn.execute(sa.text("CREATE SEQUENCE public._taravya_acl_probe_seq"))
            for role in roles:
                for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                    allowed = await conn.scalar(
                        sa.text(
                            "SELECT has_table_privilege("
                            ":role, 'public._taravya_acl_probe', :privilege)"
                        ),
                        {"role": role, "privilege": privilege},
                    )
                    assert allowed is False, (
                        f"Future table unexpectedly grants {privilege} to {role}"
                    )
                for privilege in ("USAGE", "SELECT", "UPDATE"):
                    allowed = await conn.scalar(
                        sa.text(
                            "SELECT has_sequence_privilege("
                            ":role, 'public._taravya_acl_probe_seq', :privilege)"
                        ),
                        {"role": role, "privilege": privilege},
                    )
                    assert allowed is False, (
                        f"Future sequence unexpectedly grants {privilege} to {role}"
                    )
            await conn.execute(sa.text("DROP TABLE public._taravya_acl_probe"))
            await conn.execute(sa.text("DROP SEQUENCE public._taravya_acl_probe_seq"))
    finally:
        await engine.dispose()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_data_api_roles_cannot_read_private_user_rows(
    integration_settings: Settings,
) -> None:
    """Prove real SQL access denial after SET ROLE, not only absence of ACL grants."""
    engine = create_async_db_engine(integration_settings)
    try:
        async with engine.connect() as conn:
            role_count = await conn.scalar(
                sa.text("SELECT count(*) FROM pg_roles WHERE rolname IN ('anon', 'authenticated')")
            )
            if role_count != 2:
                if os.getenv("CI") == "true":
                    pytest.fail("Both simulated Supabase roles are mandatory in CI")
                pytest.skip("Requires Supabase-style Data API roles")

            # The backend-owner database connection can still read the table.
            await conn.execute(sa.text("SELECT count(*) FROM public.users"))
            await conn.rollback()

            for role_name in ("anon", "authenticated"):
                try:
                    # SET LOCAL is scoped to the transaction: rollback must
                    # restore the application's original privileged identity.
                    await conn.execute(sa.text(f'SET LOCAL ROLE "{role_name}"'))
                    with pytest.raises(DBAPIError, match="permission denied"):
                        await conn.execute(sa.text("SELECT count(*) FROM public.users"))
                finally:
                    await conn.rollback()

            # Prove the role switch cannot contaminate the pooled connection.
            await conn.execute(sa.text("SELECT count(*) FROM public.users"))
            await conn.rollback()
    finally:
        await engine.dispose()
