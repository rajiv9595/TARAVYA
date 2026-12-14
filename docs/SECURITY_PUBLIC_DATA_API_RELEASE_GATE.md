# TARAVYA — public Data API lockdown release gate

**Scope:** Draft [PR #13](https://github.com/rajiv9595/TARAVYA/pull/13), Alembic revision `0009_public_api_lockdown`.
**Status:** CI simulation passes at earlier head `10802539`; any subsequent commit must pass its own **final-head** checks. **Do not merge on CI evidence alone.**

## Why this requires controlled release

- Production Supabase project `xnjhmppezqqqnghodxml` currently has 14 application tables in the exposed `public` schema with RLS disabled and table CRUD permissions for `anon` and `authenticated`. No actual unauthorized access has been established.
- The backend Render service `srv-dcde3k942hec73bosvi0` automatically deploys GitHub `main` and starts with `uv run alembic upgrade head && uv run uvicorn ...`. A merge **can immediately mutate production PostgreSQL**.
- The worker Render service `srv-dceoo2uk1f9s73b0r7kg` also automatically deploys `main`, but starts ARQ without running Alembic. Both services have database connection environment variable names; the Render connector does **not** reveal their values or effective PostgreSQL username.
- Supabase lists no development branches. Creating a hosted branch can incur compute charges, so none was created.
- The isolated GitHub Actions test database uses PostgreSQL 17 and simulated `anon` and `authenticated` privileges; it is **not** a real Supabase Auth/PostgREST environment.

## Gate 1: Verify the actual DB runtime identity, safely

From an authorized shell **inside each Render service** (or an equivalent isolated diagnostic session using the same service environment), run from `Backend/`:

```bash
uv run python - <<'PY'
import asyncio
from sqlalchemy import text
from src.core.config import get_settings
from src.core.database import create_async_db_engine

async def main():
    engine = create_async_db_engine(get_settings())
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    text("""
                        SELECT current_user AS db_role,
                               current_setting('server_version') AS postgres_version,
                               (SELECT rolbypassrls
                                  FROM pg_roles
                                 WHERE rolname = current_user) AS bypass_rls,
                               (SELECT count(*)
                                  FROM pg_class
                                 WHERE relnamespace = 'public'::regnamespace
                                   AND relkind = 'r'
                                   AND pg_get_userbyid(relowner) = current_user)
                                   AS owned_public_tables,
                               has_table_privilege(
                                   current_user, 'public.users', 'SELECT'
                               ) AS currently_can_select_users
                    """)
                )
            ).mappings().one()
            print(dict(row))  # No URL, password, tokens, or row data.
    finally:
        await engine.dispose()

asyncio.run(main())
PY
```

Expected **pre-release**: confirm both services' role names and whether each is a table owner or has `BYPASSRLS`. If the backend or worker uses a different, non-owner, non-bypass role, **STOP**: enabling RLS without explicit backend policies could break legitimate queries. Do **not** print or share `DATABASE_URL`, `TARAVYA_DATABASE_URL`, JWT keys, API keys, or connection details. SQL run from the Supabase management connector as `postgres` is **not** proof of the Render service's actual identity.

If Render Shell is unavailable on a service plan, do not guess its runtime role. Use a safe diagnostic method approved for that service before release.

## Gate 2: Confirm isolated test and future-object coverage

On the PR's **final commit**, require both GitHub jobs green: `quality-and-tests`, `client-quality`. Security integration must prove:

1. All 14 known backend public tables have `relrowsecurity = true`.
2. Neither simulated `anon` nor `authenticated` retains any table SELECT/INSERT/UPDATE/DELETE grants or sequence USAGE/SELECT/UPDATE grants.
3. A real `SET LOCAL ROLE anon/authenticated` SQL query cannot read `public.users`; transaction rollback restores the backend connection's original identity.
4. Newly created public tables and sequences owned by the migration principal do not automatically grant access to those roles.
5. Backend auth, birth-profile, jobs, and Redis integration tests still pass under PostgreSQL 17.

**Caveat:** Supabase also has separate default privileges for objects created by `supabase_admin`. The migration modifies defaults for **its executing role only** (normally `postgres` on Supabase). Review future objects owned by `supabase_admin` separately; do not assume they have been locked down.

## Gate 3: Actual staging validation (not yet satisfied)

Use an **independent, explicitly approved** Supabase/Auth/PostgREST staging setup with synthetic users and data. Test:

- Anonymous public Data API read of `public.users`, `birth_profiles`, `ai_chat_messages`, and `refresh_tokens` is denied, without returning private rows.
- Authenticated users cannot bypass the FastAPI authorization layer through direct Data API requests.
- FastAPI registration/login/session rotation, two-user profile isolation, chart creation, chat sessions, worker PDF and ingestion jobs, and storage still function with the intended database role.
- Release does not require exposing Supabase `service_role` / secret keys to browser or mobile clients.

No production Data API write probes or external paid models are permitted as part of staging.

## Gate 4: Controlled production rollout

Do not merge while Render is configured to deploy `main` automatically without first establishing the deployment window and backups. Confirm verified database backup/restore options, recovery owner, and an acceptable maintenance window. Migration `0009` intentionally has **no automatic downgrade**: a blind downgrade must never re-open public permissions.

After approval, apply the reviewed migration once using the documented production deploy route; monitor service startup, auth and chart smoke tests, worker heartbeats and logs. Repeat the read-only Supabase table/RLS/grant/default-privilege audit and rerun Supabase Security Advisor checks. Treat remaining public RLS findings or broken legitimate functionality as a release failure.

**Do not announce production as secure based on a passing synthetic CI run.**

## Official references

- https://supabase.com/docs/guides/api/securing-your-api
- https://supabase.com/docs/guides/database/database-linter?lint=0013_rls_disabled_in_public
- https://supabase.com/docs/guides/platform/manage-your-usage/branching
- https://github.com/rajiv9595/TARAVYA/issues/11
- https://github.com/rajiv9595/TARAVYA/issues/12
