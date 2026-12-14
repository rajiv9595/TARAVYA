"""PostgreSQL 16/17 async pool, statement_timeout guard, and rollback safety tests."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from src.core.config import Settings
from src.core.database import (
    check_database_health,
    create_async_db_engine,
    create_session_factory,
)


@pytest.mark.integration
async def test_postgres_health_and_concurrent_pool_queries(
    integration_settings: Settings,
) -> None:
    """Verify supported PostgreSQL 16/17 connectivity and concurrent async pooling."""
    engine = create_async_db_engine(integration_settings)
    session_factory = create_session_factory(engine)
    try:
        assert await check_database_health(engine) is True

        async with engine.connect() as conn:
            version_str = str((await conn.execute(text("SELECT version()"))).scalar_one())
            assert version_str.startswith(("PostgreSQL 16.", "PostgreSQL 17."))

            timeout_val = str((await conn.execute(text("SHOW statement_timeout"))).scalar_one())
            assert timeout_val == "5s"

        async def run_select(idx: int) -> int:
            async with session_factory() as session:
                res = await session.execute(text("SELECT CAST(:n AS INTEGER)"), {"n": idx})
                return int(res.scalar_one())

        results = await asyncio.gather(*(run_select(i) for i in range(12)))
        assert results == list(range(12))
    finally:
        await engine.dispose()


@pytest.mark.integration
async def test_statement_timeout_guard_cancels_slow_query(
    integration_settings: Settings,
) -> None:
    """Pool-connect statement_timeout guard must abort queries exceeding threshold."""
    tight_settings = integration_settings.model_copy(
        update={"db_statement_timeout_ms": 100, "db_pool_size": 2, "db_max_overflow": 0}
    )
    engine = create_async_db_engine(tight_settings)
    try:
        async with engine.connect() as conn:
            timeout_val = str((await conn.execute(text("SHOW statement_timeout"))).scalar_one())
            assert timeout_val == "100ms"

            with pytest.raises(DBAPIError, match="statement timeout"):
                await conn.execute(text("SELECT pg_sleep(1.0)"))
    finally:
        await engine.dispose()
