"""Unit tests for Milestone 5 JWT auth, Argon2id hashing, token rotation, IDOR, and rate limit."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from pydantic import ValidationError
from redis.exceptions import RedisError
from src.api.dependencies import (
    get_auth_service,
    get_current_user,
    get_db_engine,
    get_db_session,
    get_ephemeris_engine,
    get_idempotency_service,
    get_profile_service,
    get_redis_client,
    require_admin,
)
from src.api.rate_limit import RateLimitResult, evaluate_sliding_window, extract_client_ip
from src.api.v1 import health as health_mod
from src.core.config import Settings
from src.core.exceptions import AuthenticationError, AuthorizationError, ConfigurationError
from src.main import create_app
from src.models.refresh_token import RefreshToken
from src.models.user import User
from src.services import auth_service as auth_mod
from src.services.auth_service import (
    AuthService,
    AuthTokenBundle,
    decode_access_token,
    hash_password_sync,
    hash_refresh_token,
    verify_password_sync,
)
from starlette.requests import Request

from tests.conftest import TEST_JWT_SECRET


def _unit_settings(
    *,
    jwt_secret: str | None = TEST_JWT_SECRET,
    env: Literal["development", "test", "staging", "production"] = "test",
    min_mobile_version: str = "1.0.0",
) -> Settings:
    return Settings(
        env=env,
        database_url="postgresql+asyncpg://taravya:pass@localhost:5434/taravya",
        redis_url="redis://localhost:6379/0",
        jwt_secret_key=jwt_secret,
        log_json=False,
        min_mobile_version=min_mobile_version,
    )


@pytest.mark.unit
def test_argon2id_hash_and_jwt_decode_validation() -> None:
    """Verify Argon2id hash/verify and JWT claims, wrong-type, expiry, and dev guard."""
    hashed = hash_password_sync("TaravyaPass123!")
    assert hashed.startswith("$argon2id$")
    assert verify_password_sync("TaravyaPass123!", hashed) is True
    assert verify_password_sync("WrongPassword9", hashed) is False
    assert verify_password_sync("anything", "not-a-valid-hash") is False

    settings = _unit_settings()
    user = User(
        id=uuid4(),
        email="astro@taravya.test",
        password_hash=hashed,
        role="user",
        is_active=True,
    )
    now = datetime.now(UTC)
    valid_token = jwt.encode(
        {
            "sub": str(user.id),
            "role": "user",
            "type": "access",
            "jti": uuid4().hex,
            "iss": "taravya-api",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=15)).timestamp()),
        },
        TEST_JWT_SECRET,
        algorithm="HS256",
    )
    claims = decode_access_token(valid_token, settings)
    assert claims.user_id == user.id
    assert claims.role == "user"

    # Expired token rejected
    expired_token = jwt.encode(
        {
            "sub": str(user.id),
            "role": "user",
            "type": "access",
            "jti": uuid4().hex,
            "iss": "taravya-api",
            "iat": int((now - timedelta(minutes=30)).timestamp()),
            "exp": int((now - timedelta(minutes=5)).timestamp()),
        },
        TEST_JWT_SECRET,
        algorithm="HS256",
    )
    with pytest.raises(AuthenticationError):
        decode_access_token(expired_token, settings)

    # Wrong token type rejected
    wrong_type_token = jwt.encode(
        {
            "sub": str(user.id),
            "role": "user",
            "type": "refresh",
            "jti": uuid4().hex,
            "iss": "taravya-api",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=15)).timestamp()),
        },
        TEST_JWT_SECRET,
        algorithm="HS256",
    )
    with pytest.raises(AuthenticationError):
        decode_access_token(wrong_type_token, settings)

    # Development env without jwt_secret_key raises ConfigurationError
    dev_settings = _unit_settings(jwt_secret=None, env="development")
    with pytest.raises(ConfigurationError, match="TARAVYA_JWT_SECRET_KEY"):
        decode_access_token(valid_token, dev_settings)


@pytest.mark.unit
async def test_auth_service_dummy_timing_verify_and_refresh_reuse_revokes_family(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify dummy Argon2 verify on unknown email & commit-before-raise on reuse detection."""
    verify_calls: list[tuple[str, str]] = []
    real_verify = verify_password_sync

    def _spy_verify(plain: str, hashed: str) -> bool:
        verify_calls.append((plain, hashed))
        return real_verify(plain, hashed)

    monkeypatch.setattr(auth_mod, "verify_password_sync", _spy_verify)

    user_id = uuid4()
    family_id = uuid4()
    active_user = User(
        id=user_id,
        email="holder@taravya.test",
        password_hash=hash_password_sync("SecretPass123"),
        role="user",
        is_active=True,
        created_at=datetime.now(UTC),
    )

    tokens_by_hash: dict[str, RefreshToken] = {}
    revoked_families: list[UUID] = []
    commits = 0

    class _FakeSession:
        async def commit(self) -> None:
            nonlocal commits
            commits += 1

        async def rollback(self) -> None:
            return None

    class _FakeUserRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def get_by_email(self, email: str) -> User | None:
            if email == active_user.email:
                return active_user
            return None

        async def get_by_id(self, uid: UUID) -> User | None:
            if uid == user_id:
                return active_user
            return None

    class _FakeRefreshRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def create(
            self,
            *,
            user_id: UUID,
            token_hash: str,
            family_id: UUID,
            expires_at: datetime,
        ) -> RefreshToken:
            row = RefreshToken(
                id=uuid4(),
                user_id=user_id,
                token_hash=token_hash,
                family_id=family_id,
                expires_at=expires_at,
                revoked_at=None,
            )
            tokens_by_hash[token_hash] = row
            return row

        async def get_by_token_hash_for_update(self, token_hash: str) -> RefreshToken | None:
            return tokens_by_hash.get(token_hash)

        async def revoke_token(self, token_id: UUID, *, revoked_at: datetime | None = None) -> None:
            for row in tokens_by_hash.values():
                if row.id == token_id and row.revoked_at is None:
                    row.revoked_at = revoked_at or datetime.now(UTC)

        async def revoke_family(
            self,
            fid: UUID,
            *,
            revoked_at: datetime | None = None,
        ) -> int:
            revoked_families.append(fid)
            count = 0
            for row in tokens_by_hash.values():
                if row.family_id == fid and row.revoked_at is None:
                    row.revoked_at = revoked_at or datetime.now(UTC)
                    count += 1
            return count

    monkeypatch.setattr(auth_mod, "UserRepository", _FakeUserRepo)
    monkeypatch.setattr(auth_mod, "RefreshTokenRepository", _FakeRefreshRepo)

    svc = AuthService(session=_FakeSession(), settings=_unit_settings())  # type: ignore[arg-type]

    # 1. Unknown email runs dummy Argon2 check then raises 401
    with pytest.raises(AuthenticationError) as exc_unknown:
        await svc.login(email="nobody@taravya.test", password="SomePassword1")
    assert exc_unknown.value.status_code == 401
    assert len(verify_calls) == 1

    # 2. Rotation & replay detection
    first_raw = "raw-refresh-token-one-123456"
    tokens_by_hash[hash_refresh_token(first_raw)] = RefreshToken(
        id=uuid4(),
        user_id=user_id,
        token_hash=hash_refresh_token(first_raw),
        family_id=family_id,
        expires_at=datetime.now(UTC) + timedelta(days=10),
        revoked_at=None,
    )

    rotated = await svc.refresh(refresh_token=first_raw)
    assert rotated.refresh_token != first_raw
    commits_before_reuse = commits

    # Replaying already-rotated token revokes family AND commits BEFORE raising 401
    with pytest.raises(AuthenticationError) as exc_reuse:
        await svc.refresh(refresh_token=first_raw)
    assert exc_reuse.value.code == "REFRESH_TOKEN_REUSED"
    assert family_id in revoked_families
    assert commits == commits_before_reuse + 1
    assert tokens_by_hash[hash_refresh_token(rotated.refresh_token)].revoked_at is not None


@pytest.mark.unit
async def test_rate_limiter_proxy_ip_trust_and_fail_open_on_redis_error() -> None:
    """Verify untrusted XFF ignore by default, trusted proxy extraction, and fail-open."""
    scope: dict[str, Any] = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/login",
        "headers": [(b"x-forwarded-for", b"203.0.113.50, 10.0.0.1")],
        "client": ("198.51.100.7", 54321),
    }
    req = Request(scope)
    assert extract_client_ip(req, trust_proxy_headers=False) == "198.51.100.7"
    assert extract_client_ip(req, trust_proxy_headers=True) == "203.0.113.50"

    # Missing Redis fails open
    res_none = await evaluate_sliding_window(
        None,
        key="taravya:rl:v1:auth:ip:198.51.100.7",
        limit=10,
        window_seconds=60,
    )
    assert res_none.allowed is True
    assert res_none.degraded is True

    # Failing Redis script fails open
    class _BrokenRedis:
        def register_script(self, _lua: str) -> Any:
            async def _run(*_args: Any, **_kwargs: Any) -> Any:
                raise RedisError("redis connection dropped")

            return _run

    res_err = await evaluate_sliding_window(
        _BrokenRedis(),  # type: ignore[arg-type]
        key="taravya:rl:v1:auth:ip:198.51.100.7",
        limit=10,
        window_seconds=60,
    )
    assert res_err.allowed is True
    assert res_err.degraded is True
    assert isinstance(RateLimitResult(True, 10, 9, 100).to_headers(), dict)


@pytest.mark.unit
async def test_api_bearer_errors_admin_guard_and_rate_limit_headers_on_responses() -> None:
    """Verify 401 WWW-Authenticate envelope, 403 user_id mismatch, and X-RateLimit-* headers."""
    app = create_app(_unit_settings())

    user_a = User(
        id=uuid4(),
        email="usera@taravya.test",
        role="user",
        is_active=True,
        created_at=datetime.now(UTC),
    )

    class _FakeDbSession:
        async def commit(self) -> None:
            return None

    async def _fake_session() -> Any:
        yield _FakeDbSession()

    class _AllowRedis:
        def register_script(self, _lua: str) -> Any:
            async def _run(*_args: Any, **_kwargs: Any) -> list[int]:
                return [1, 29, 1899999999, 0]

            return _run

    app.state.redis = _AllowRedis()
    app.dependency_overrides[get_db_session] = _fake_session
    app.dependency_overrides[get_profile_service] = lambda: object()
    app.dependency_overrides[get_idempotency_service] = lambda: object()

    with pytest.raises(AuthorizationError):
        require_admin(user_a)
    admin_user = User(
        id=uuid4(),
        email="admin@taravya.test",
        role="admin",
        is_active=True,
        created_at=datetime.now(UTC),
    )
    assert require_admin(admin_user).role == "admin"

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        # 1. Missing Bearer token returns structured 401 with WWW-Authenticate: Bearer
        no_auth = await client.get("/api/v1/auth/me")
        assert no_auth.status_code == 401
        assert no_auth.headers.get("WWW-Authenticate") == "Bearer"
        assert no_auth.json()["error"]["code"] == "MISSING_ACCESS_TOKEN"

        # 2. Valid user receives 200 on /me plus X-RateLimit-* headers via middleware
        app.dependency_overrides[get_current_user] = lambda: user_a
        me_resp = await client.get("/api/v1/auth/me")
        assert me_resp.status_code == 200
        assert me_resp.json()["email"] == "usera@taravya.test"
        assert me_resp.headers["X-RateLimit-Limit"] == "120"
        assert me_resp.headers["X-RateLimit-Remaining"] == "29"
        assert me_resp.headers["X-RateLimit-Reset"] == "1899999999"

        # 3. Attempting POST /profiles for another user_id returns 403
        mismatch = await client.post(
            "/api/v1/profiles",
            json={
                "name": "Spoofed Owner",
                "birth_date": "1995-01-01",
                "birth_time": "10:00:00",
                "latitude": 28.6139,
                "longitude": 77.2090,
                "iana_timezone": "Asia/Kolkata",
                "user_id": str(uuid4()),
            },
        )
        assert mismatch.status_code == 403
        assert mismatch.json()["error"]["code"] == "PROFILE_USER_MISMATCH"
        assert mismatch.headers["X-RateLimit-Limit"] == "30"


@pytest.mark.unit
async def test_cors_preflight_allowed_origins_and_error_headers() -> None:
    """Verify CORSMiddleware handles allowed preflights, rejects unknown origins, and signs 401s."""
    with pytest.raises(ValidationError, match="TARAVYA_CORS_ORIGINS"):
        Settings(
            env="test",
            database_url="postgresql+asyncpg://taravya:pass@localhost:5434/taravya",
            redis_url="redis://localhost:6379/0",
            jwt_secret_key=TEST_JWT_SECRET,
            cors_allowed_origins=["*"],
        )

    app = create_app(_unit_settings())

    class _FakeDbSession:
        async def commit(self) -> None:
            return None

    async def _fake_session() -> Any:
        yield _FakeDbSession()

    app.dependency_overrides[get_db_session] = _fake_session

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        preflight = await client.options(
            "/api/v1/profiles",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Authorization, Content-Type, Idempotency-Key",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers.get("access-control-allow-origin") == "http://localhost:3000"
        assert "access-control-allow-credentials" not in preflight.headers

        evil_preflight = await client.options(
            "/api/v1/profiles",
            headers={
                "Origin": "http://evil.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert "access-control-allow-origin" not in evil_preflight.headers

        unauth = await client.get(
            "/api/v1/profiles",
            headers={"Origin": "http://127.0.0.1:3000"},
        )
        assert unauth.status_code == 401
        assert unauth.headers.get("access-control-allow-origin") == "http://127.0.0.1:3000"
        exposed = {
            h.strip().lower()
            for h in (unauth.headers.get("access-control-expose-headers") or "").split(",")
            if h.strip()
        }
        assert "content-disposition" in exposed
        assert "x-artifact-sha256" in exposed


@pytest.mark.unit
async def test_auth_dual_mode_mobile_web_and_health_min_mobile_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify X-Client-Platform dual-mode auth delivery and health min_mobile_version metadata."""
    user_obj = User(
        id=uuid4(),
        email="mobile@taravya.test",
        role="user",
        is_active=True,
        created_at=datetime.now(UTC),
    )

    class _FakeDbSession:
        async def commit(self) -> None:
            return None

    async def _fake_session() -> Any:
        yield _FakeDbSession()

    class _FakeAuthService:
        def __init__(self) -> None:
            self.refresh_calls: list[str] = []
            self.logout_calls: list[tuple[str, UUID]] = []

        async def register(self, *, email: str, password: str) -> AuthTokenBundle:
            assert email == "mobile@taravya.test"
            assert password == "StrongPass1!"
            return AuthTokenBundle(
                user=user_obj,
                access_token="access-register-token-1234",
                refresh_token="refresh-register-token-0123456789",
                token_type="bearer",
                expires_in=900,
            )

        async def login(self, *, email: str, password: str) -> AuthTokenBundle:
            assert email == "mobile@taravya.test"
            assert password == "StrongPass1!"
            return AuthTokenBundle(
                user=user_obj,
                access_token="access-login-token-1234",
                refresh_token="refresh-login-token-0123456789ab",
                token_type="bearer",
                expires_in=900,
            )

        async def refresh(self, *, refresh_token: str) -> AuthTokenBundle:
            self.refresh_calls.append(refresh_token)
            return AuthTokenBundle(
                user=user_obj,
                access_token="access-rotated-token-1234",
                refresh_token="refresh-rotated-token-0123456789",
                token_type="bearer",
                expires_in=900,
            )

        async def logout(self, *, refresh_token: str, user_id: UUID) -> None:
            self.logout_calls.append((refresh_token, user_id))

    async def _ok_health(_arg: Any) -> bool:
        return True

    class _FakeEphemeris:
        def verify_ephemeris_files(self) -> None:
            return None

    class _AllowRedis:
        def register_script(self, _lua: str) -> Any:
            async def _run(*_args: Any, **_kwargs: Any) -> list[int]:
                return [1, 29, 1899999999, 0]

            return _run

    monkeypatch.setattr(health_mod, "check_database_health", _ok_health)
    monkeypatch.setattr(health_mod, "check_redis_health", _ok_health)

    def _wire_app(app: Any, fake_auth: _FakeAuthService) -> None:
        app.dependency_overrides[get_db_session] = _fake_session
        app.dependency_overrides[get_auth_service] = lambda: fake_auth
        app.dependency_overrides[get_current_user] = lambda: user_obj
        app.dependency_overrides[get_db_engine] = lambda: object()
        app.dependency_overrides[get_redis_client] = lambda: _AllowRedis()
        app.dependency_overrides[get_ephemeris_engine] = lambda: _FakeEphemeris()

    fake_auth_test = _FakeAuthService()
    app_test = create_app(_unit_settings(env="test", min_mobile_version="1.0.0"))
    _wire_app(app_test, fake_auth_test)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app_test),
        base_url="http://testserver",
    ) as client:
        # CORS preflight allows X-Client-Platform header
        preflight = await client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Authorization, Content-Type, X-Client-Platform",
            },
        )
        assert preflight.status_code == 200
        allow_headers = {
            h.strip().lower()
            for h in (preflight.headers.get("access-control-allow-headers") or "").split(",")
            if h.strip()
        }
        assert "x-client-platform" in allow_headers

        # Mobile register (mixed case) -> JSON refresh_token, no Set-Cookie
        reg_mobile = await client.post(
            "/api/v1/auth/register",
            headers={"X-Client-Platform": "MoBiLe"},
            json={"email": "mobile@taravya.test", "password": "StrongPass1!"},
        )
        assert reg_mobile.status_code == 201
        assert reg_mobile.json()["refresh_token"] == "refresh-register-token-0123456789"
        assert "set-cookie" not in reg_mobile.headers

        # Absent X-Client-Platform (Next.js BFF) -> JSON refresh_token, no Set-Cookie
        login_bff = await client.post(
            "/api/v1/auth/login",
            json={"email": "mobile@taravya.test", "password": "StrongPass1!"},
        )
        assert login_bff.status_code == 200
        assert login_bff.json()["refresh_token"] == "refresh-login-token-0123456789ab"
        assert "set-cookie" not in login_bff.headers

        # Mobile login -> JSON refresh_token, no Set-Cookie
        login_mobile = await client.post(
            "/api/v1/auth/login",
            headers={"X-Client-Platform": "mobile"},
            json={"email": "mobile@taravya.test", "password": "StrongPass1!"},
        )
        assert login_mobile.status_code == 200
        assert login_mobile.json()["refresh_token"] == "refresh-login-token-0123456789ab"
        assert "set-cookie" not in login_mobile.headers

        # Web login in env=test -> HttpOnly SameSite=lax non-Secure cookie + refresh_token=None
        login_web = await client.post(
            "/api/v1/auth/login",
            headers={"X-Client-Platform": "web"},
            json={"email": "mobile@taravya.test", "password": "StrongPass1!"},
        )
        assert login_web.status_code == 200
        assert login_web.json()["refresh_token"] is None
        web_cookie = login_web.headers.get("set-cookie", "")
        assert "taravya_refresh_token=refresh-login-token-0123456789ab" in web_cookie
        assert "httponly" in web_cookie.lower()
        assert "samesite=lax" in web_cookie.lower()
        assert "; secure" not in web_cookie.lower()

        # Web refresh using HttpOnly cookie with no JSON body
        client.cookies.clear()
        refresh_web = await client.post(
            "/api/v1/auth/refresh",
            headers={
                "X-Client-Platform": "web",
                "Cookie": "taravya_refresh_token=refresh-login-token-0123456789ab",
            },
        )
        assert refresh_web.status_code == 200
        assert refresh_web.json()["refresh_token"] is None
        assert fake_auth_test.refresh_calls[-1] == "refresh-login-token-0123456789ab"
        assert "taravya_refresh_token=refresh-rotated-token-0123456789" in refresh_web.headers.get(
            "set-cookie", ""
        )

        # Mobile refresh using JSON body (no cookies)
        client.cookies.clear()
        refresh_mobile = await client.post(
            "/api/v1/auth/refresh",
            headers={"X-Client-Platform": "mobile"},
            json={"refresh_token": "mobile-refresh-payload-0123456789"},
        )
        assert refresh_mobile.status_code == 200
        assert refresh_mobile.json()["refresh_token"] == "refresh-rotated-token-0123456789"
        assert "set-cookie" not in refresh_mobile.headers
        assert fake_auth_test.refresh_calls[-1] == "mobile-refresh-payload-0123456789"

        # Missing both JSON body and cookie -> 401 MISSING_REFRESH_TOKEN
        client.cookies.clear()
        missing_refresh = await client.post(
            "/api/v1/auth/refresh",
            headers={"X-Client-Platform": "mobile"},
        )
        assert missing_refresh.status_code == 401
        assert missing_refresh.json()["error"]["code"] == "MISSING_REFRESH_TOKEN"

        missing_logout = await client.post(
            "/api/v1/auth/logout",
            headers={"X-Client-Platform": "web"},
        )
        assert missing_logout.status_code == 401
        assert missing_logout.json()["error"]["code"] == "MISSING_REFRESH_TOKEN"

        # Mobile logout via JSON body
        logout_mobile = await client.post(
            "/api/v1/auth/logout",
            headers={"X-Client-Platform": "mobile"},
            json={"refresh_token": "mobile-logout-payload-0123456789"},
        )
        assert logout_mobile.status_code == 204
        assert fake_auth_test.logout_calls[-1] == ("mobile-logout-payload-0123456789", user_obj.id)

        # Web logout via cookie clears cookie
        logout_web = await client.post(
            "/api/v1/auth/logout",
            headers={
                "X-Client-Platform": "web",
                "Cookie": "taravya_refresh_token=refresh-rotated-token-0123456789",
            },
        )
        assert logout_web.status_code == 204
        assert fake_auth_test.logout_calls[-1] == ("refresh-rotated-token-0123456789", user_obj.id)
        cleared_cookie = logout_web.headers.get("set-cookie", "").lower()
        assert "taravya_refresh_token=" in cleared_cookie
        assert "max-age=0" in cleared_cookie

        # Health endpoints report default min_mobile_version
        live = await client.get("/health/live")
        assert live.status_code == 200
        assert live.json()["min_mobile_version"] == "1.0.0"

        ready = await client.get("/health/ready")
        assert ready.status_code == 200
        assert ready.json()["min_mobile_version"] == "1.0.0"

    # Production env sets Secure cookie flag and reflects custom min_mobile_version
    fake_auth_prod = _FakeAuthService()
    app_prod = create_app(_unit_settings(env="production", min_mobile_version="1.2.3"))
    _wire_app(app_prod, fake_auth_prod)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app_prod),
        base_url="http://testserver",
    ) as prod_client:
        prod_web = await prod_client.post(
            "/api/v1/auth/login",
            headers={"X-Client-Platform": "web"},
            json={"email": "mobile@taravya.test", "password": "StrongPass1!"},
        )
        assert prod_web.status_code == 200
        assert "; secure" in prod_web.headers.get("set-cookie", "").lower()

        prod_live = await prod_client.get("/health/live")
        assert prod_live.status_code == 200
        assert prod_live.json()["min_mobile_version"] == "1.2.3"

        prod_ready = await prod_client.get("/health/ready")
        assert prod_ready.status_code == 200
        assert prod_ready.json()["min_mobile_version"] == "1.2.3"
