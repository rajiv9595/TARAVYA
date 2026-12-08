"""Versioned authentication and refresh-token rotation endpoints (``/api/v1/auth``)."""

from __future__ import annotations

from typing import Annotated, Final

from fastapi import APIRouter, Body, Depends, Header, Request, Response, status

from src.api.dependencies import get_app_settings, get_auth_service, get_current_user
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
from src.core.config import Settings
from src.core.exceptions import AuthenticationError
from src.models.user import User
from src.services.auth_service import AuthService, AuthTokenBundle

router = APIRouter(prefix="/auth", tags=["auth"])

_REFRESH_COOKIE_NAME: Final[str] = "taravya_refresh_token"


def _resolve_client_platform(raw_header: str | None) -> str | None:
    if raw_header is None:
        return None
    cleaned = raw_header.strip().lower()
    return cleaned or None


def _is_secure_cookie_env(settings: Settings) -> bool:
    return settings.env in ("staging", "production")


def _set_refresh_cookie(response: Response, *, refresh_token: str, settings: Settings) -> None:
    response.set_cookie(
        key=_REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=settings.jwt_refresh_token_expire_days * 86400,
        httponly=True,
        samesite="lax",
        secure=_is_secure_cookie_env(settings),
        path="/",
    )


def _clear_refresh_cookie(response: Response, *, settings: Settings) -> None:
    response.delete_cookie(
        key=_REFRESH_COOKIE_NAME,
        httponly=True,
        samesite="lax",
        secure=_is_secure_cookie_env(settings),
        path="/",
    )


def _apply_token_delivery(
    bundle: AuthTokenBundle,
    *,
    platform: str | None,
    response: Response,
    settings: Settings,
) -> AuthTokenResponse:
    if platform == "web":
        _set_refresh_cookie(response, refresh_token=bundle.refresh_token, settings=settings)
        body_refresh: str | None = None
    else:
        body_refresh = bundle.refresh_token

    return AuthTokenResponse(
        access_token=bundle.access_token,
        refresh_token=body_refresh,
        token_type="bearer",  # noqa: S106
        expires_in=bundle.expires_in,
        user=UserResponse.model_validate(bundle.user),
    )


def _extract_refresh_token(*, body_token: str | None, cookie_token: str | None) -> str:
    candidate = (body_token or "").strip() or (cookie_token or "").strip()
    if not candidate:
        raise AuthenticationError(
            "Refresh token is required in JSON body or session cookie.",
            code="MISSING_REFRESH_TOKEN",
        )
    if len(candidate) < 16 or len(candidate) > 512:
        raise AuthenticationError(
            "Invalid refresh token format.",
            code="INVALID_REFRESH_TOKEN",
        )
    return candidate


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account and issue initial JWT + refresh tokens",
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def register_user(
    payload: AuthRegisterRequest,
    response: Response,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    x_client_platform: Annotated[str | None, Header(alias="X-Client-Platform")] = None,
) -> AuthTokenResponse:
    """Register local credentials using Argon2id hashing and issue an initial token pair."""
    bundle = await auth_service.register(email=payload.email, password=payload.password)
    return _apply_token_delivery(
        bundle,
        platform=_resolve_client_platform(x_client_platform),
        response=response,
        settings=settings,
    )


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate user credentials and issue JWT + refresh tokens",
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def login_user(
    payload: AuthLoginRequest,
    response: Response,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    x_client_platform: Annotated[str | None, Header(alias="X-Client-Platform")] = None,
) -> AuthTokenResponse:
    """Verify email/password with constant-time Argon2 check and return token pair."""
    bundle = await auth_service.login(email=payload.email, password=payload.password)
    return _apply_token_delivery(
        bundle,
        platform=_resolve_client_platform(x_client_platform),
        response=response,
        settings=settings,
    )


@router.post(
    "/refresh",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Rotate refresh token (revokes entire token family on reuse detection)",
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def refresh_tokens(
    request: Request,
    response: Response,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    payload: Annotated[RefreshTokenRequest | None, Body()] = None,
    x_client_platform: Annotated[str | None, Header(alias="X-Client-Platform")] = None,
) -> AuthTokenResponse:
    """Rotate opaque refresh token (JSON body or HttpOnly cookie) and issue a fresh JWT pair."""
    raw_token = _extract_refresh_token(
        body_token=payload.refresh_token if payload is not None else None,
        cookie_token=request.cookies.get(_REFRESH_COOKIE_NAME),
    )
    bundle = await auth_service.refresh(refresh_token=raw_token)
    return _apply_token_delivery(
        bundle,
        platform=_resolve_client_platform(x_client_platform),
        response=response,
        settings=settings,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke presented refresh token (idempotent)",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def logout_user(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    payload: Annotated[LogoutRequest | None, Body()] = None,
    x_client_platform: Annotated[str | None, Header(alias="X-Client-Platform")] = None,
) -> Response:
    """Idempotently revoke the presented refresh token (JSON body or cookie) and clear web cookie."""
    cookie_token = request.cookies.get(_REFRESH_COOKIE_NAME)
    raw_token = _extract_refresh_token(
        body_token=payload.refresh_token if payload is not None else None,
        cookie_token=cookie_token,
    )
    await auth_service.logout(refresh_token=raw_token, user_id=current_user.id)
    out = Response(status_code=status.HTTP_204_NO_CONTENT)
    platform = _resolve_client_platform(x_client_platform)
    if platform == "web" or cookie_token is not None:
        _clear_refresh_cookie(out, settings=settings)
    return out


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
