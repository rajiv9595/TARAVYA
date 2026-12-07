"""Async PostgreSQL 16 engine, pool lifecycle, statement_timeout guard, and Base metadata."""

from __future__ import annotations

from typing import Any, Final

from sqlalchemy import MetaData, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncAttrs,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from src.core.config import Settings
from src.core.exceptions import DatabaseConnectionError

NAMING_CONVENTION: Final[dict[str, str]] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(AsyncAttrs, DeclarativeBase):
    """Declarative base with deterministic constraint & index naming conventions."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def create_async_db_engine(settings: Settings) -> AsyncEngine:
    """Build a pooled asyncpg engine with pool-connect ``statement_timeout`` protection."""
    timeout_ms = int(settings.db_statement_timeout_ms)
    engine = create_async_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_recycle=settings.db_pool_recycle_seconds,
        pool_pre_ping=True,
        echo=settings.db_echo,
        connect_args={
            "command_timeout": max(timeout_ms / 1000.0 + 1.0, 2.0),
            "server_settings": {
                "application_name": "taravya-backend",
                "statement_timeout": str(timeout_ms),
            },
        },
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _apply_statement_timeout_on_connect(dbapi_connection: Any, _record: Any) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute(f"SET statement_timeout = {timeout_ms}")
        finally:
            cursor.close()

    return engine


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Build an async session factory safe for concurrent FastAPI/ARQ usage."""
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


async def check_database_health(engine: AsyncEngine) -> bool:
    """Execute ``SELECT 1`` to verify PostgreSQL pool and connectivity."""
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            return result.scalar_one() == 1
    except SQLAlchemyError as exc:
        raise DatabaseConnectionError(
            "PostgreSQL healthcheck failed",
            code="DB_HEALTHCHECK_FAILED",
            details={"reason": str(exc)},
        ) from exc
