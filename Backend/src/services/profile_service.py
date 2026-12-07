"""Business service for creating and querying immutable birth profiles."""

from __future__ import annotations

import asyncio
from datetime import date, time
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.julian import datetime_utc_to_jd_ut
from src.astro_engine.core.timezone import (
    DstAmbiguityPolicy,
    local_to_utc,
    resolve_iana_timezone,
)
from src.astro_engine.core.types import GeoLocation
from src.core.exceptions import NotFoundError
from src.models.birth_profile import BirthProfile
from src.repositories.profile_repo import BirthProfileRepository
from src.repositories.user_repo import UserRepository


class ProfileService:
    """Validates astronomical/timezone inputs before persisting immutable birth profiles."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._profile_repo = BirthProfileRepository(session)
        self._user_repo = UserRepository(session)

    async def create_profile(
        self,
        *,
        name: str,
        birth_date: date,
        birth_time: time,
        latitude: float,
        longitude: float,
        iana_timezone: str | None = None,
        dst_ambiguity_policy: DstAmbiguityPolicy = DstAmbiguityPolicy.RAISE,
        place_name: str | None = None,
        user_id: UUID | None = None,
    ) -> BirthProfile:
        """Validate coordinates, IANA timezone, DST rules, and ephemeris range, then persist."""
        if user_id is not None:
            user = await self._user_repo.get_by_id(user_id)
            if user is None:
                raise NotFoundError(
                    f"User {user_id} was not found",
                    code="USER_NOT_FOUND",
                    details={"user_id": str(user_id)},
                )

        # Validates latitude/longitude bounds strictly before timezone resolution.
        location = GeoLocation(latitude=latitude, longitude=longitude)

        resolved_tz = (
            iana_timezone.strip()
            if iana_timezone is not None and iana_timezone.strip()
            else await asyncio.to_thread(
                resolve_iana_timezone,
                location.latitude,
                location.longitude,
            )
        )
        localized = await asyncio.to_thread(
            local_to_utc,
            birth_date,
            birth_time,
            resolved_tz,
            ambiguity_policy=dst_ambiguity_policy,
        )
        jd_ut = datetime_utc_to_jd_ut(localized.utc_datetime)
        EphemerisEngine.validate_jd_range(jd_ut)

        profile = await self._profile_repo.create(
            user_id=user_id,
            name=name.strip(),
            birth_date=birth_date,
            birth_time=birth_time,
            latitude=location.latitude,
            longitude=location.longitude,
            iana_timezone=localized.iana_timezone,
            dst_ambiguity_policy=dst_ambiguity_policy.value,
            place_name=place_name.strip() if place_name is not None else None,
        )
        await self._session.commit()
        return profile

    async def get_profile(
        self,
        profile_id: UUID,
        *,
        owner_user_id: UUID | None = None,
        include_snapshots: bool = False,
    ) -> BirthProfile:
        """Retrieve a birth profile by UUID (optionally owner-scoped) or raise 404."""
        profile = await self._profile_repo.get_by_id(
            profile_id,
            owner_user_id=owner_user_id,
            include_snapshots=include_snapshots,
        )
        if profile is None:
            raise NotFoundError(
                f"Birth profile {profile_id} was not found",
                code="PROFILE_NOT_FOUND",
                details={"profile_id": str(profile_id)},
            )
        return profile

    async def list_profiles(
        self,
        *,
        user_id: UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[BirthProfile], int]:
        """List immutable birth profiles ordered newest-first with total count."""
        return await self._profile_repo.list_paginated(
            user_id=user_id,
            limit=limit,
            offset=offset,
        )
