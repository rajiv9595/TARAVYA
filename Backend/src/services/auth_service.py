"""Authentication, Argon2id password hashing, JWT issuance, and refresh rotation service."""

from __future__ import annotations

import asyncio
import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from jwt import InvalidTokenError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import Settings
from src.core.exceptions import (
    AuthenticationError,
    ConfigurationError,
    ConflictError,
    ValidationDomainError,
)
from src.models.user import User
from src.repositories.refresh_token_repo import RefreshTokenRepository
from src.repositories.user_repo import UserRepository

_JWT_ISSUER: Final[str] = "taravya-api"
_PASSWORD_HASHER: Final[PasswordHasher] = PasswordHasher()
# Constant-time defense against email-enumeration timing side channels.
_DUMMY_PASSWORD_HASH: Final[str] = _PASSWORD_HASHER.hash("taravya-dummy-timing-guard-9X!2")


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    """Validated claims extracted from a TARAVYA Bearer JWT."""

    user_id: UUID
    role: str
    jti: str


@dataclass(frozen=True, slots=True)
class AuthTokenBundle:
    """Authenticated user paired with freshly minted access & refresh tokens."""

    user: User
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int


def hash_password_sync(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id (CPU/memory intensive; run off event loop)."""
    return _PASSWORD_HASHER.hash(plain_password)


def verify_password_sync(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash safely."""
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, plain_password))
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def hash_refresh_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of an opaque refresh token (never store raw tokens)."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def validate_password_strength(password: str) -> None:
    """Enforce baseline password entropy/bounds to protect users and prevent Argon2 DoS."""
    if len(password) < 8 or len(password) > 128:
        raise ValidationDomainError(
            "Password must be between 8 and 128 characters.",
            code="WEAK_PASSWORD",
        )
    has_letter = any(ch.isalpha() for ch in password)
    has_digit = any(ch.isdigit() for ch in password)
    if not (has_letter and has_digit):
        raise ValidationDomainError(
            "Password must contain at least one letter and one digit.",
            code="WEAK_PASSWORD",
        )


def _require_jwt_secret(settings: Settings) -> str:
    secret = (settings.jwt_secret_key or "").strip()
    if len(secret) < 32:
        raise ConfigurationError(
            "TARAVYA_JWT_SECRET_KEY must be configured with at least 32 characters.",
            code="JWT_SECRET_UNCONFIGURED",
        )
    return secret


def decode_access_token(token: str, settings: Settings) -> AccessTokenClaims:
    """Verify JWT signature, issuer, expiration, and claims."""
    secret = _require_jwt_secret(settings)
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[settings.jwt_algorithm],
            issuer=_JWT_ISSUER,
            options={"require": ["sub", "role", "type", "jti", "iat", "exp", "iss"]},
        )
    except InvalidTokenError as exc:
        raise AuthenticationError(
            "Invalid or expired access token.",
            code="INVALID_ACCESS_TOKEN",
        ) from exc

    if payload.get("type") != "access":
        raise AuthenticationError(
            "Token type is not 'access'.",
            code="INVALID_TOKEN_TYPE",
        )

    role = payload.get("role")
    if role not in ("user", "admin", "developer"):
        raise AuthenticationError(
            "Invalid role claim in access token.", code="INVALID_ACCESS_TOKEN"
        )

    try:
        user_id = UUID(str(payload["sub"]))
    except (KeyError, ValueError) as exc:
        raise AuthenticationError(
            "Invalid subject claim in access token.",
            code="INVALID_ACCESS_TOKEN",
        ) from exc

    jti = str(payload.get("jti", "")).strip()
    if not jti:
        raise AuthenticationError("Missing JTI claim in access token.", code="INVALID_ACCESS_TOKEN")

    return AccessTokenClaims(user_id=user_id, role=str(role), jti=jti)


class AuthService:
    """Coordinates registration, Argon2id verification, JWT minting, and token rotation."""

    def __init__(self, *, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._user_repo = UserRepository(session)
        self._refresh_repo = RefreshTokenRepository(session)

    def _mint_access_token(self, user: User) -> tuple[str, int]:
        secret = _require_jwt_secret(self._settings)
        now = datetime.now(UTC)
        ttl_seconds = self._settings.jwt_access_token_expire_minutes * 60
        exp = now + timedelta(seconds=ttl_seconds)
        claims = {
            "sub": str(user.id),
            "role": user.role,
            "type": "access",
            "jti": uuid4().hex,
            "iss": _JWT_ISSUER,
            "iat": int(now.timestamp()),
            "exp": int(exp.timestamp()),
        }
        encoded = jwt.encode(claims, secret, algorithm=self._settings.jwt_algorithm)
        return encoded, ttl_seconds

    async def _issue_token_bundle(self, user: User, *, family_id: UUID) -> AuthTokenBundle:
        access_token, ttl_seconds = self._mint_access_token(user)
        raw_refresh = secrets.token_urlsafe(48)
        refresh_expires = datetime.now(UTC) + timedelta(
            days=self._settings.jwt_refresh_token_expire_days
        )
        await self._refresh_repo.create(
            user_id=user.id,
            token_hash=hash_refresh_token(raw_refresh),
            family_id=family_id,
            expires_at=refresh_expires,
        )
        return AuthTokenBundle(
            user=user,
            access_token=access_token,
            refresh_token=raw_refresh,
            token_type="bearer",  # noqa: S106
            expires_in=ttl_seconds,
        )

    async def register(self, *, email: str, password: str) -> AuthTokenBundle:
        """Register a new local user, hash password off-thread, and return initial token pair."""
        _require_jwt_secret(self._settings)
        normalized_email = email.strip().lower()
        validate_password_strength(password)

        existing = await self._user_repo.get_by_email(normalized_email)
        if existing is not None:
            raise ConflictError(
                "An account with this email address already exists.",
                code="EMAIL_ALREADY_EXISTS",
            )

        pw_hash = await asyncio.to_thread(hash_password_sync, password)
        try:
            user = await self._user_repo.create(
                email=normalized_email,
                password_hash=pw_hash,
                role="user",
                is_active=True,
            )
            bundle = await self._issue_token_bundle(user, family_id=uuid4())
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError(
                "An account with this email address already exists.",
                code="EMAIL_ALREADY_EXISTS",
            ) from exc

        return bundle

    async def login(self, *, email: str, password: str) -> AuthTokenBundle:
        """Authenticate local user credentials with constant-time Argon2 verification."""
        _require_jwt_secret(self._settings)
        normalized_email = email.strip().lower()
        user = await self._user_repo.get_by_email(normalized_email)

        target_hash = (
            user.password_hash
            if (user is not None and user.password_hash)
            else _DUMMY_PASSWORD_HASH
        )
        verified = await asyncio.to_thread(verify_password_sync, password, target_hash)

        if user is None or not user.password_hash or not verified:
            raise AuthenticationError(
                "Invalid email or password.",
                code="INVALID_CREDENTIALS",
            )

        if not user.is_active:
            raise AuthenticationError(
                "User account is inactive.",
                code="INACTIVE_USER",
            )

        if _PASSWORD_HASHER.check_needs_rehash(user.password_hash):
            user.password_hash = await asyncio.to_thread(hash_password_sync, password)

        bundle = await self._issue_token_bundle(user, family_id=uuid4())
        await self._session.commit()
        return bundle

    async def refresh(self, *, refresh_token: str) -> AuthTokenBundle:
        """Rotate an opaque refresh token, revoking the entire family on reuse replay."""
        _require_jwt_secret(self._settings)
        raw_clean = refresh_token.strip()
        if not raw_clean:
            raise AuthenticationError("Missing refresh token.", code="INVALID_REFRESH_TOKEN")

        token_hash = hash_refresh_token(raw_clean)
        row = await self._refresh_repo.get_by_token_hash_for_update(token_hash)
        if row is None:
            raise AuthenticationError(
                "Refresh token was not recognized.",
                code="INVALID_REFRESH_TOKEN",
            )

        now = datetime.now(UTC)
        if row.revoked_at is not None:
            # Explicit commit ensures family revocation persists despite subsequent 401 exception.
            await self._refresh_repo.revoke_family(row.family_id, revoked_at=now)
            await self._session.commit()
            raise AuthenticationError(
                "Refresh token reuse detected; token family has been revoked.",
                code="REFRESH_TOKEN_REUSED",
            )

        if row.expires_at <= now:
            await self._refresh_repo.revoke_token(row.id, revoked_at=now)
            await self._session.commit()
            raise AuthenticationError(
                "Refresh token has expired.",
                code="REFRESH_TOKEN_EXPIRED",
            )

        user = await self._user_repo.get_by_id(row.user_id)
        if user is None or not user.is_active:
            await self._refresh_repo.revoke_family(row.family_id, revoked_at=now)
            await self._session.commit()
            raise AuthenticationError(
                "User account is inactive or missing.",
                code="INACTIVE_USER",
            )

        await self._refresh_repo.revoke_token(row.id, revoked_at=now)
        bundle = await self._issue_token_bundle(user, family_id=row.family_id)
        await self._session.commit()
        return bundle

    async def logout(self, *, refresh_token: str, user_id: UUID | None = None) -> None:
        """Idempotently revoke a presented refresh token."""
        raw_clean = refresh_token.strip()
        if not raw_clean:
            return
        token_hash = hash_refresh_token(raw_clean)
        row = await self._refresh_repo.get_by_token_hash_for_update(token_hash)
        if row is not None and (user_id is None or row.user_id == user_id):
            await self._refresh_repo.revoke_token(row.id)
        await self._session.commit()
