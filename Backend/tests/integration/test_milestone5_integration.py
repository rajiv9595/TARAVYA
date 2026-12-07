"""Live Docker PostgreSQL 16 + Redis 7 integration tests for Milestone 5."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, func, select, text
from src.core.config import Settings
from src.core.database import create_async_db_engine, create_session_factory
from src.core.redis import close_redis_client, create_redis_client
from src.main import create_app
from src.models.background_job import BackgroundJob
from src.models.birth_profile import BirthProfile
from src.models.idempotency import IdempotencyKey
from src.models.refresh_token import RefreshToken
from src.models.user import User
from src.services.auth_service import hash_refresh_token
from src.workers.tasks import purge_expired_refresh_tokens_cron
from src.workers.worker import shutdown as worker_shutdown
from src.workers.worker import startup as worker_startup

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _upgrade_to_head(database_url: str) -> None:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")


async def _flush_rate_limit_keys(settings: Settings) -> None:
    redis = create_redis_client(settings)
    try:
        keys = await redis.keys("taravya:rl:v1:*")
        if keys:
            await redis.delete(*keys)
    finally:
        await close_redis_client(redis)


@pytest.fixture
async def live_m5_client(
    integration_settings: Settings,
    ephe_dir: Path,
    tmp_path: Path,
) -> AsyncIterator[tuple[httpx.AsyncClient, Settings]]:
    """Provide real lifespan ASGI client with deterministic low rate-limit thresholds."""
    await asyncio.to_thread(_upgrade_to_head, integration_settings.database_url)
    runtime_settings = integration_settings.model_copy(
        update={
            "ephe_dir": ephe_dir,
            "artifacts_dir": tmp_path / "m5_artifacts",
            "rate_limit_enabled": True,
            "rate_limit_window_seconds": 30,
            "rate_limit_auth_requests": 5,
            "rate_limit_write_requests": 6,
            "rate_limit_read_requests": 8,
            "log_json": False,
        }
    )
    await _flush_rate_limit_keys(runtime_settings)
    app = create_app(runtime_settings)

    try:
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client,
        ):
            yield client, runtime_settings
    finally:
        await _flush_rate_limit_keys(runtime_settings)


@pytest.mark.integration
async def test_auth_lifecycle_rotation_reuse_revocation_and_logout_e2e(
    live_m5_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """E2E: register -> me -> login -> rotate -> reuse detection (401 + family revoked) -> logout."""
    client, settings = live_m5_client
    email = f"auth-e2e-{uuid4().hex}@taravya.test"
    password = "StrongPassword123!"
    user_id: UUID | None = None

    try:
        reg = await client.post(
            "/api/v1/auth/register",
            json={"email": f"  {email.upper()}  ", "password": password},
        )
        assert reg.status_code == 201
        reg_body = reg.json()
        assert reg_body["token_type"] == "bearer"
        assert reg_body["user"]["email"] == email
        assert reg_body["user"]["role"] == "user"
        user_id = UUID(reg_body["user"]["id"])
        access_1 = reg_body["access_token"]
        refresh_1 = reg_body["refresh_token"]

        # Duplicate registration -> 409 Conflict
        dup = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert dup.status_code == 409

        # Authenticated /me
        me = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_1}"},
        )
        assert me.status_code == 200
        assert me.json()["id"] == str(user_id)
        assert me.headers["X-RateLimit-Limit"] == "8"

        # Wrong password -> 401
        bad_login = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "WrongPassword999"},
        )
        assert bad_login.status_code == 401

        # Refresh rotation: refresh_1 -> refresh_2 (same family_id)
        rot = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_1},
        )
        assert rot.status_code == 200
        refresh_2 = rot.json()["refresh_token"]
        assert refresh_2 != refresh_1

        # Replay already-rotated refresh_1 -> 401 REFRESH_TOKEN_REUSED + whole family revoked!
        replay = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_1},
        )
        assert replay.status_code == 401
        assert replay.json()["error"]["code"] == "REFRESH_TOKEN_REUSED"

        # Clear auth bucket before testing post-revocation token refusal & fresh login
        await _flush_rate_limit_keys(settings)

        # Trying refresh_2 after family revocation also fails with 401
        after_revoke = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_2},
        )
        assert after_revoke.status_code == 401

        # Verify in PostgreSQL that every token for this family is revoked
        engine = create_async_db_engine(settings)
        session_factory = create_session_factory(engine)
        try:
            async with session_factory() as check_session:
                active_count = (
                    await check_session.execute(
                        select(func.count(RefreshToken.id)).where(
                            RefreshToken.user_id == user_id,
                            RefreshToken.revoked_at.is_(None),
                        )
                    )
                ).scalar_one()
                assert int(active_count) == 0
        finally:
            await engine.dispose()

        # Clear auth IP bucket so login -> logout proceeds cleanly under low test limits
        await _flush_rate_limit_keys(settings)

        # Fresh login + idempotent logout
        login_ok = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert login_ok.status_code == 200
        access_3 = login_ok.json()["access_token"]
        refresh_3 = login_ok.json()["refresh_token"]

        logout1 = await client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {access_3}"},
            json={"refresh_token": refresh_3},
        )
        assert logout1.status_code == 204
        assert logout1.headers["X-RateLimit-Limit"] == "6"

        logout2 = await client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {access_3}"},
            json={"refresh_token": refresh_3},
        )
        assert logout2.status_code == 204

        use_logged_out = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_3},
        )
        assert use_logged_out.status_code == 401
    finally:
        if user_id is not None:
            engine = create_async_db_engine(settings)
            session_factory = create_session_factory(engine)
            try:
                async with session_factory() as cleanup:
                    await cleanup.execute(delete(User).where(User.id == user_id))
                    await cleanup.commit()
            finally:
                await engine.dispose()


@pytest.mark.integration
async def test_idor_isolation_and_cross_user_idempotency_scoping_e2e(
    integration_settings: Settings,
    ephe_dir: Path,
    tmp_path: Path,
) -> None:
    """E2E: strict JWT on all /api/v1/*, 404 IDOR across User A & User B, and scoped idempotency."""
    await asyncio.to_thread(_upgrade_to_head, integration_settings.database_url)
    runtime_settings = integration_settings.model_copy(
        update={
            "ephe_dir": ephe_dir,
            "artifacts_dir": tmp_path / "idor_artifacts",
            "rate_limit_enabled": False,
            "log_json": False,
        }
    )
    app = create_app(runtime_settings)

    user_a_id: UUID | None = None
    user_b_id: UUID | None = None
    profile_a_id: UUID | None = None
    profile_b_id: UUID | None = None
    job_a_id: UUID | None = None
    job_b_id: UUID | None = None
    shared_profile_idem = f"shared-prof-{uuid4().hex}"
    shared_report_idem = f"shared-rep-{uuid4().hex}"

    try:
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client,
        ):
            # Health probes stay open; protected routes reject unauthenticated calls with 401
            assert (await client.get("/health/live")).status_code == 200
            unauth_prof = await client.get("/api/v1/profiles")
            assert unauth_prof.status_code == 401
            assert unauth_prof.headers.get("WWW-Authenticate") == "Bearer"
            assert (await client.post("/api/v1/panchang", json={})).status_code == 401

            reg_a = await client.post(
                "/api/v1/auth/register",
                json={"email": f"user-a-{uuid4().hex}@taravya.test", "password": "UserAPass123"},
            )
            reg_b = await client.post(
                "/api/v1/auth/register",
                json={"email": f"user-b-{uuid4().hex}@taravya.test", "password": "UserBPass123"},
            )
            assert reg_a.status_code == 201 and reg_b.status_code == 201
            user_a_id = UUID(reg_a.json()["user"]["id"])
            user_b_id = UUID(reg_b.json()["user"]["id"])
            hdr_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}
            hdr_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

            # User A cannot forge profile creation under User B's ID -> 403
            forged = await client.post(
                "/api/v1/profiles",
                headers=hdr_a,
                json={
                    "name": "Forged Owner",
                    "birth_date": "1995-05-05",
                    "birth_time": "10:00:00",
                    "latitude": 28.6139,
                    "longitude": 77.2090,
                    "iana_timezone": "Asia/Kolkata",
                    "user_id": str(user_b_id),
                },
            )
            assert forged.status_code == 403

            # Both User A & User B create a profile with the EXACT same Idempotency-Key -> zero collision
            prof_body = {
                "name": "Isolated Subject",
                "birth_date": "1994-06-12",
                "birth_time": "09:45:00",
                "latitude": 28.6139,
                "longitude": 77.2090,
                "iana_timezone": "Asia/Kolkata",
            }
            pa_resp = await client.post(
                "/api/v1/profiles",
                headers={**hdr_a, "Idempotency-Key": shared_profile_idem},
                json=prof_body,
            )
            pb_resp = await client.post(
                "/api/v1/profiles",
                headers={**hdr_b, "Idempotency-Key": shared_profile_idem},
                json=prof_body,
            )
            assert pa_resp.status_code == 201 and pb_resp.status_code == 201
            profile_a_id = UUID(pa_resp.json()["id"])
            profile_b_id = UUID(pb_resp.json()["id"])
            assert profile_a_id != profile_b_id
            assert pa_resp.json()["user_id"] == str(user_a_id)
            assert pb_resp.json()["user_id"] == str(user_b_id)

            # Both enqueue Kundli PDF reports with the SAME Idempotency-Key -> zero DB collision
            ja_resp = await client.post(
                "/api/v1/reports/kundli",
                headers={**hdr_a, "Idempotency-Key": shared_report_idem},
                json={"profile_id": str(profile_a_id), "vimshottari_max_level": 2},
            )
            jb_resp = await client.post(
                "/api/v1/reports/kundli",
                headers={**hdr_b, "Idempotency-Key": shared_report_idem},
                json={"profile_id": str(profile_b_id), "vimshottari_max_level": 2},
            )
            assert ja_resp.status_code == 202 and jb_resp.status_code == 202
            job_a_id = UUID(ja_resp.json()["id"])
            job_b_id = UUID(jb_resp.json()["id"])
            assert job_a_id != job_b_id

            # IDOR matrix: User B trying any of User A's resources MUST receive 404 Not Found
            assert (
                await client.get(f"/api/v1/profiles/{profile_a_id}", headers=hdr_b)
            ).status_code == 404
            list_b = await client.get("/api/v1/profiles", headers=hdr_b)
            assert list_b.status_code == 200
            returned_b_ids = {item["id"] for item in list_b.json()["items"]}
            assert str(profile_a_id) not in returned_b_ids
            assert str(profile_b_id) in returned_b_ids

            for chart_ep in (
                "/api/v1/charts/vedic",
                "/api/v1/charts/kp",
                "/api/v1/charts/jaimini",
                "/api/v1/charts/western",
                "/api/v1/charts/numerology",
                "/api/v1/panchang",
            ):
                idor_chart = await client.post(
                    chart_ep,
                    headers=hdr_b,
                    json={"profile_id": str(profile_a_id)},
                )
                assert idor_chart.status_code == 404, (
                    f"Expected 404 on {chart_ep}, got {idor_chart.status_code}"
                )

            idor_match = await client.post(
                "/api/v1/matchmaking",
                headers=hdr_b,
                json={"bride_profile_id": str(profile_b_id), "groom_profile_id": str(profile_a_id)},
            )
            assert idor_match.status_code == 404

            idor_rep = await client.post(
                "/api/v1/reports/kundli",
                headers=hdr_b,
                json={"profile_id": str(profile_a_id)},
            )
            assert idor_rep.status_code == 404

            assert (await client.get(f"/api/v1/jobs/{job_a_id}", headers=hdr_b)).status_code == 404
            assert (
                await client.get(f"/api/v1/reports/{job_a_id}/download", headers=hdr_b)
            ).status_code == 404

            # User A still succeeds normally on their own resources
            assert (
                await client.post(
                    "/api/v1/charts/vedic", headers=hdr_a, json={"profile_id": str(profile_a_id)}
                )
            ).status_code == 200
            assert (await client.get(f"/api/v1/jobs/{job_a_id}", headers=hdr_a)).status_code == 200
    finally:
        engine = create_async_db_engine(runtime_settings)
        session_factory = create_session_factory(engine)
        redis = create_redis_client(runtime_settings)
        try:
            async with session_factory() as cleanup:
                for jid in (job_a_id, job_b_id):
                    if jid is not None:
                        await cleanup.execute(delete(BackgroundJob).where(BackgroundJob.id == jid))
                for pid in (profile_a_id, profile_b_id):
                    if pid is not None:
                        await cleanup.execute(delete(BirthProfile).where(BirthProfile.id == pid))
                await cleanup.execute(
                    delete(IdempotencyKey).where(
                        IdempotencyKey.idempotency_key.in_(
                            [shared_profile_idem, shared_report_idem]
                        )
                    )
                )
                for uid in (user_a_id, user_b_id):
                    if uid is not None:
                        await cleanup.execute(delete(User).where(User.id == uid))
                await cleanup.commit()
            for jid in (job_a_id, job_b_id):
                if jid is not None:
                    await redis.delete(f"arq:job:{jid}")
            ks = await redis.keys("taravya:snapshot:v1:*")
            if ks:
                await redis.delete(*ks)
        finally:
            await close_redis_client(redis)
            await engine.dispose()


@pytest.mark.integration
async def test_live_redis_sliding_window_rate_limits_429_and_headers_e2e(
    live_m5_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """E2E: live Redis Lua rate limiter returns 429 + Retry-After + X-RateLimit-* headers."""
    client, settings = live_m5_client
    user_ids: list[UUID] = []

    try:
        # 1. Register two distinct users (2/5 auth requests)
        reg1 = await client.post(
            "/api/v1/auth/register",
            json={"email": f"rl-u1-{uuid4().hex}@taravya.test", "password": "RateLimitPass1"},
        )
        reg2 = await client.post(
            "/api/v1/auth/register",
            json={"email": f"rl-u2-{uuid4().hex}@taravya.test", "password": "RateLimitPass2"},
        )
        assert reg1.status_code == 201 and reg2.status_code == 201
        user_ids.extend([UUID(reg1.json()["user"]["id"]), UUID(reg2.json()["user"]["id"])])
        hdr1 = {"Authorization": f"Bearer {reg1.json()['access_token']}"}
        hdr2 = {"Authorization": f"Bearer {reg2.json()['access_token']}"}

        # Exhaust remaining 3 requests of auth IP bucket (limit = 5)
        for _ in range(3):
            r = await client.post(
                "/api/v1/auth/login",
                json={"email": "nobody@taravya.test", "password": "BadPassword1"},
            )
            assert r.status_code == 401
            assert r.headers["X-RateLimit-Limit"] == "5"

        blocked_auth = await client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@taravya.test", "password": "BadPassword1"},
        )
        assert blocked_auth.status_code == 429
        assert int(blocked_auth.headers["Retry-After"]) >= 1
        assert blocked_auth.headers["X-RateLimit-Limit"] == "5"
        assert blocked_auth.headers["X-RateLimit-Remaining"] == "0"
        assert blocked_auth.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"

        # 2. Write tier per-user isolation (limit = 6): exhaust User 1, verify User 2 still succeeds
        panchang_req = {
            "local_date": "2025-01-14",
            "local_time": "08:00:00",
            "latitude": 25.3176,
            "longitude": 82.9739,
            "iana_timezone": "Asia/Kolkata",
        }
        for idx in range(6):
            ok_w = await client.post("/api/v1/panchang", headers=hdr1, json=panchang_req)
            assert ok_w.status_code == 200
            assert ok_w.headers["X-RateLimit-Limit"] == "6"
            assert ok_w.headers["X-RateLimit-Remaining"] == str(5 - idx)

        blocked_w1 = await client.post("/api/v1/panchang", headers=hdr1, json=panchang_req)
        assert blocked_w1.status_code == 429
        assert int(blocked_w1.headers["Retry-After"]) >= 1
        assert blocked_w1.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"

        # User 2 is in a separate per-user bucket and passes cleanly
        ok_u2 = await client.post("/api/v1/panchang", headers=hdr2, json=panchang_req)
        assert ok_u2.status_code == 200
        assert ok_u2.headers["X-RateLimit-Remaining"] == "5"
    finally:
        engine = create_async_db_engine(settings)
        session_factory = create_session_factory(engine)
        redis = create_redis_client(settings)
        try:
            async with session_factory() as cleanup:
                if user_ids:
                    await cleanup.execute(delete(User).where(User.id.in_(user_ids)))
                await cleanup.commit()
            ks = await redis.keys("taravya:panchang:v1:*")
            if ks:
                await redis.delete(*ks)
        finally:
            await close_redis_client(redis)
            await engine.dispose()


@pytest.mark.integration
async def test_purge_expired_refresh_tokens_cron_integration(
    integration_settings: Settings,
    ephe_dir: Path,
    tmp_path: Path,
) -> None:
    """Verify scheduled cron task purges expired refresh_tokens while preserving live ones."""
    await asyncio.to_thread(_upgrade_to_head, integration_settings.database_url)
    runtime_settings = integration_settings.model_copy(
        update={
            "ephe_dir": ephe_dir,
            "artifacts_dir": tmp_path / "rtok_cron",
            "refresh_token_cleanup_batch_size": 100,
            "log_json": False,
        }
    )

    engine = create_async_db_engine(runtime_settings)
    session_factory = create_session_factory(engine)
    user_id = uuid4()
    expired_hash = hash_refresh_token(f"expired-{uuid4().hex}")
    active_hash = hash_refresh_token(f"active-{uuid4().hex}")
    now = datetime.now(UTC)

    try:
        async with session_factory() as setup_sess:
            setup_sess.add(
                User(
                    id=user_id,
                    email=f"rtok-cron-{uuid4().hex}@taravya.test",
                    role="user",
                    is_active=True,
                )
            )
            await setup_sess.flush()
            setup_sess.add_all(
                [
                    RefreshToken(
                        id=uuid4(),
                        user_id=user_id,
                        token_hash=expired_hash,
                        family_id=uuid4(),
                        expires_at=now - timedelta(days=1),
                    ),
                    RefreshToken(
                        id=uuid4(),
                        user_id=user_id,
                        token_hash=active_hash,
                        family_id=uuid4(),
                        expires_at=now + timedelta(days=7),
                    ),
                ]
            )
            await setup_sess.commit()

        ctx: dict[str, Any] = {}
        await worker_startup(ctx, settings=runtime_settings)
        try:
            cron_res = await purge_expired_refresh_tokens_cron(ctx)
            assert cron_res["deleted_count"] >= 1
        finally:
            await worker_shutdown(ctx)

        async with session_factory() as verify_sess:
            exp_row = (
                await verify_sess.execute(
                    select(RefreshToken).where(RefreshToken.token_hash == expired_hash)
                )
            ).scalar_one_or_none()
            assert exp_row is None

            act_row = (
                await verify_sess.execute(
                    select(RefreshToken).where(RefreshToken.token_hash == active_hash)
                )
            ).scalar_one_or_none()
            assert act_row is not None
    finally:
        async with session_factory() as cleanup:
            await cleanup.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": user_id})
            await cleanup.commit()
        await engine.dispose()
