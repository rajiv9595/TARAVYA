"""Versioned birth profile endpoints (``/api/v1/profiles``)."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.responses import JSONResponse

from src.api.dependencies import (
    get_current_user,
    get_idempotency_service,
    get_profile_service,
)
from src.api.rate_limit import enforce_read_rate_limit, enforce_write_rate_limit
from src.api.schemas.profiles import (
    PaginatedProfilesResponse,
    ProfileCreateRequest,
    ProfileResponse,
)
from src.core.exceptions import AuthorizationError
from src.models.user import User
from src.services.idempotency_service import IdempotencyService
from src.services.profile_service import ProfileService

router = APIRouter(prefix="/profiles", tags=["profiles"])


@router.post(
    "",
    response_model=ProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an immutable birth profile (supports optional Idempotency-Key)",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def create_profile(
    payload: ProfileCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    profile_service: Annotated[ProfileService, Depends(get_profile_service)],
    idempotency_service: Annotated[IdempotencyService, Depends(get_idempotency_service)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    """Validate coordinates/timezone/DST and persist an immutable BirthProfile."""
    if payload.user_id is not None and payload.user_id != current_user.id:
        raise AuthorizationError(
            "Cannot create a birth profile owned by another user.",
            code="PROFILE_USER_MISMATCH",
        )

    async def _create_action() -> tuple[int, dict[str, Any]]:
        profile = await profile_service.create_profile(
            name=payload.name,
            birth_date=payload.birth_date,
            birth_time=payload.birth_time,
            latitude=payload.latitude,
            longitude=payload.longitude,
            iana_timezone=payload.iana_timezone,
            dst_ambiguity_policy=payload.dst_ambiguity_policy,
            place_name=payload.place_name,
            user_id=current_user.id,
        )
        body = ProfileResponse.model_validate(profile).model_dump(mode="json")
        return status.HTTP_201_CREATED, body

    if idempotency_key is not None:
        status_code, body, replayed = await idempotency_service.execute_idempotent(
            idempotency_key=idempotency_key,
            endpoint="POST:/api/v1/profiles",
            actor_scope=f"u:{current_user.id}",
            request_payload=payload.model_dump(mode="json"),
            action=_create_action,
        )
        headers = {"X-Idempotency-Replayed": "true"} if replayed else None
        return JSONResponse(status_code=status_code, content=body, headers=headers)

    status_code, body = await _create_action()
    return JSONResponse(status_code=status_code, content=body)


@router.get(
    "/{profile_id}",
    response_model=ProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Fetch an immutable birth profile owned by the authenticated user",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def get_profile(
    profile_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    profile_service: Annotated[ProfileService, Depends(get_profile_service)],
) -> ProfileResponse:
    """Retrieve a persisted BirthProfile owned by ``current_user`` (404 otherwise)."""
    profile = await profile_service.get_profile(
        profile_id,
        owner_user_id=current_user.id,
    )
    return ProfileResponse.model_validate(profile)


@router.get(
    "",
    response_model=PaginatedProfilesResponse,
    status_code=status.HTTP_200_OK,
    summary="List authenticated user's birth profiles with pagination",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def list_profiles(
    current_user: Annotated[User, Depends(get_current_user)],
    profile_service: Annotated[ProfileService, Depends(get_profile_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedProfilesResponse:
    """List persisted BirthProfiles owned by ``current_user`` ordered newest-first."""
    items, total = await profile_service.list_profiles(
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )
    return PaginatedProfilesResponse(
        items=[ProfileResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )
