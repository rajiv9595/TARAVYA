"""Async repository for ``refresh_tokens`` rotation, revocation, and cleanup."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import raiseload

from src.models.refresh_token import RefreshToken


class RefreshTokenRepository:
    """Concurrency-safe refresh token store supporting rotation & reuse detection."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        user_id: UUID,
        token_hash: str,
        family_id: UUID,
        expires_at: datetime,
    ) -> RefreshToken:
        """Persist a new hashed refresh token within ``family_id``."""
        row = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            family_id=family_id,
            expires_at=expires_at,
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def get_by_token_hash_for_update(self, token_hash: str) -> RefreshToken | None:
        """Fetch refresh token by SHA-256 hash acquiring an exclusive ``FOR UPDATE`` row lock."""
        stmt = (
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .options(raiseload("*"))
            .with_for_update()
        )
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_token_hash(self, token_hash: str) -> RefreshToken | None:
        """Fetch refresh token by SHA-256 hash without locking."""
        stmt = (
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .options(raiseload("*"))
        )
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def revoke_token(
        self,
        token_id: UUID,
        *,
        revoked_at: datetime | None = None,
    ) -> None:
        """Mark an active refresh token row as revoked."""
        now = revoked_at or datetime.now(UTC)
        await self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.id == token_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    async def revoke_family(
        self,
        family_id: UUID,
        *,
        revoked_at: datetime | None = None,
    ) -> int:
        """Revoke all active tokens sharing ``family_id`` (rotation reuse response)."""
        now = revoked_at or datetime.now(UTC)
        res = await self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
            .returning(RefreshToken.id)
        )
        return len(res.scalars().all())

    async def revoke_all_for_user(
        self,
        user_id: UUID,
        *,
        revoked_at: datetime | None = None,
    ) -> int:
        """Revoke every active refresh token owned by ``user_id``."""
        now = revoked_at or datetime.now(UTC)
        res = await self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
            .returning(RefreshToken.id)
        )
        return len(res.scalars().all())

    async def purge_expired(self, *, batch_size: int = 500) -> int:
        """Delete expired refresh tokens in bounded batches to prevent table bloat."""
        now = datetime.now(UTC)
        expired_ids = (
            select(RefreshToken.id)
            .where(RefreshToken.expires_at <= now)
            .order_by(RefreshToken.expires_at.asc())
            .limit(batch_size)
        )
        res = await self._session.execute(
            delete(RefreshToken).where(RefreshToken.id.in_(expired_ids)).returning(RefreshToken.id)
        )
        return len(res.scalars().all())
