"""Versioned authentication and refresh-token rotation endpoints (``/api/v1/auth``)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from src.api.dependencies import get_auth_service, get_current_user
from src.api.rate_limit import (
    enforce_auth_rate_limit,
    enforce_read_rate_limit,
    enforce_write_rate_limit,
)
from src.api.schemas.auth import (
    AuthLoginRequest,
    AuthRegisterRequest,
    AuthTokenResponse,
    LogoutRequest,
    RefreshTokenRequest,
    UserResponse,
)
from src.models.user import User
from src.services.auth_service import AuthService, AuthTokenBundle

router = APIRouter(prefix="/auth", tags=["auth"])


def _to_token_response(bundle: AuthTokenBundle) -> AuthTokenResponse:
    return AuthTokenResponse(
        access_token=bundle.access_token,
        refresh_token=bundle.refresh_token,
        token_type="bearer",  # noqa: S106
        expires_in=bundle.expires_in,
        user=UserResponse.model_validate(bundle.user),
    )


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account and issue initial JWT + refresh tokens",
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def register_user(
    payload: AuthRegisterRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthTokenResponse:
    """Register local credentials using Argon2id hashing and issue an initial token pair."""
    bundle = await auth_service.register(email=payload.email, password=payload.password)
    return _to_token_response(bundle)


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate user credentials and issue JWT + refresh tokens",
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def login_user(
    payload: AuthLoginRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthTokenResponse:
    """Verify email/password with constant-time Argon2 check and return token pair."""
    bundle = await auth_service.login(email=payload.email, password=payload.password)
    return _to_token_response(bundle)


@router.post(
    "/refresh",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Rotate refresh token (revokes entire token family on reuse detection)",
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def refresh_tokens(
    payload: RefreshTokenRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthTokenResponse:
    """Rotate opaque refresh token and issue a fresh JWT access token."""
    bundle = await auth_service.refresh(refresh_token=payload.refresh_token)
    return _to_token_response(bundle)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke presented refresh token (idempotent)",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def logout_user(
    payload: LogoutRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> Response:
    """Idempotently revoke the presented refresh token for the authenticated user."""
    await auth_service.logout(refresh_token=payload.refresh_token, user_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Return the authenticated user's profile",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def get_authenticated_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    """Return profile details for the authenticated JWT principal."""
    return UserResponse.model_validate(current_user)
