"""Async repository for ``users`` persistence with optimistic locking support."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import raiseload

from src.models.user import User


class UserRepository:
    """Strict async data-access wrapper for ``User`` records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        email: str,
        password_hash: str | None = None,
        role: str = "user",
        is_active: bool = True,
    ) -> User:
        """Stage a new ``User`` record in the active session."""
        user = User(
            email=email.strip().lower(),
            password_hash=password_hash,
            role=role,
            is_active=is_active,
        )
        self._session.add(user)
        await self._session.flush()
        return user

    async def get_by_id(self, user_id: UUID) -> User | None:
        """Fetch a ``User`` by primary key without lazy relationships."""
        stmt = select(User).where(User.id == user_id).options(raiseload("*"))
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        """Fetch a ``User`` by normalized lowercase email."""
        stmt = select(User).where(User.email == email.strip().lower()).options(raiseload("*"))
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def set_active(self, user: User, *, is_active: bool) -> User:
        """Update activation flag exercising SQLAlchemy optimistic version check."""
        user.is_active = is_active
        await self._session.flush()
        return user
