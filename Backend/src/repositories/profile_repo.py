"""Async repository for immutable ``birth_profiles``."""

from __future__ import annotations

from datetime import date, time
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import raiseload, selectinload

from src.models.birth_profile import BirthProfile


class BirthProfileRepository:
    """Async repository enforcing N+1 safety and write immutability."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        name: str,
        birth_date: date,
        birth_time: time,
        latitude: float,
        longitude: float,
        iana_timezone: str,
        dst_ambiguity_policy: str,
        place_name: str | None = None,
        user_id: UUID | None = None,
    ) -> BirthProfile:
        """Persist a validated immutable birth profile."""
        profile = BirthProfile(
            user_id=user_id,
            name=name,
            birth_date=birth_date,
            birth_time=birth_time,
            latitude=latitude,
            longitude=longitude,
            iana_timezone=iana_timezone,
            dst_ambiguity_policy=dst_ambiguity_policy,
            place_name=place_name,
        )
        self._session.add(profile)
        await self._session.flush()
        return profile

    async def get_by_id(
        self,
        profile_id: UUID,
        *,
        owner_user_id: UUID | None = None,
        include_snapshots: bool = False,
    ) -> BirthProfile | None:
        """Fetch a ``BirthProfile`` with explicit loading policy and optional owner scoping."""
        stmt = select(BirthProfile).where(BirthProfile.id == profile_id)
        if owner_user_id is not None:
            stmt = stmt.where(BirthProfile.user_id == owner_user_id)
        if include_snapshots:
            stmt = stmt.options(selectinload(BirthProfile.chart_snapshots))
        else:
            stmt = stmt.options(raiseload("*"))
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_paginated(
        self,
        *,
        user_id: UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[BirthProfile], int]:
        """Return ordered slice of birth profiles and total matching count."""
        base_stmt = select(BirthProfile).options(raiseload("*"))
        count_stmt = select(func.count(BirthProfile.id))
        if user_id is not None:
            base_stmt = base_stmt.where(BirthProfile.user_id == user_id)
            count_stmt = count_stmt.where(BirthProfile.user_id == user_id)

        rows_stmt = (
            base_stmt.order_by(BirthProfile.created_at.desc(), BirthProfile.id.asc())
            .limit(limit)
            .offset(offset)
        )
        rows_res = await self._session.execute(rows_stmt)
        count_res = await self._session.execute(count_stmt)
        return list(rows_res.scalars().all()), int(count_res.scalar_one())
