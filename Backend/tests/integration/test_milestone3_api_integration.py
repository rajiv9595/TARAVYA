"""Live Docker PostgreSQL 16 + Redis 7 integration tests for Milestone 3 API."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.orm.exc import StaleDataError
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.vedic.config import VedicConfig
from src.core.config import Settings
from src.core.database import create_async_db_engine, create_session_factory
from src.core.exceptions import ImmutableRecordError
from src.core.redis import close_redis_client, create_redis_client
from src.main import create_app
from src.models.birth_profile import BirthProfile
from src.models.chart_snapshot import ChartSnapshot
from src.repositories.user_repo import UserRepository
from src.services.chart_service import ChartService
from src.workers.settings import ARQ_HEARTBEAT_PREFIX

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _upgrade_to_head(database_url: str) -> None:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")


@pytest.fixture
async def live_api_client(
    integration_settings: Settings,
    ephe_dir: Path,
) -> AsyncIterator[tuple[httpx.AsyncClient, Settings]]:
    """Provide an authenticated ASGI client bound to a real FastAPI lifespan."""
    await asyncio.to_thread(_upgrade_to_head, integration_settings.database_url)
    runtime_settings = integration_settings.model_copy(
        update={"ephe_dir": ephe_dir, "log_json": False, "rate_limit_enabled": False}
    )
    app = create_app(runtime_settings)

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client,
    ):
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"m3-{uuid4().hex}@taravya.test",
                "password": "TaravyaM3Password1!",
            },
        )
        assert reg.status_code == 201
        reg_body = reg.json()
        user_id = UUID(reg_body["user"]["id"])
        client.headers["Authorization"] = f"Bearer {reg_body['access_token']}"

        try:
            yield client, runtime_settings
        finally:
            engine = create_async_db_engine(runtime_settings)
            session_factory = create_session_factory(engine)
            try:
                async with session_factory() as cleanup:
                    await cleanup.execute(
                        text("DELETE FROM users WHERE id = :uid"),
                        {"uid": user_id},
                    )
                    await cleanup.commit()
            finally:
                await engine.dispose()


@pytest.mark.integration
async def test_health_live_and_ready_endpoints(
    live_api_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """`/health/live` and `/health/ready` report healthy live Postgres, Redis, and Ephemeris."""
    client, settings = live_api_client

    live = await client.get("/health/live", headers={"X-Request-ID": "health-live-1"})
    assert live.status_code == 200
    assert live.headers["X-Request-ID"] == "health-live-1"
    assert live.json()["status"] == "ok"

    ready = await client.get("/health/ready")
    assert ready.status_code == 200
    body = ready.json()
    assert body["status"] == "ready"
    assert body["dependencies"]["postgres"]["status"] == "up"
    assert body["dependencies"]["redis"]["status"] == "up"
    assert body["dependencies"]["ephemeris"]["status"] == "up"

    redis = create_redis_client(settings)
    try:
        async for existing_key in redis.scan_iter(match=f"{ARQ_HEARTBEAT_PREFIX}*"):
            await redis.delete(existing_key)

        await redis.set(
            f"{ARQ_HEARTBEAT_PREFIX}worker-a",
            datetime.now(UTC).isoformat(),
            ex=120,
        )
        await redis.set(
            f"{ARQ_HEARTBEAT_PREFIX}worker-b",
            datetime.now(UTC).isoformat(),
            ex=120,
        )
        worker = await client.get("/health/worker")
        assert worker.status_code == 200
        worker_body = worker.json()
        assert worker_body["status"] == "up"
        assert isinstance(worker_body["engine_version"], str)

        await redis.delete(f"{ARQ_HEARTBEAT_PREFIX}worker-a")
        worker_one_stopped = await client.get("/health/worker")
        assert worker_one_stopped.status_code == 200
        assert worker_one_stopped.json()["status"] == "up"

        await redis.delete(f"{ARQ_HEARTBEAT_PREFIX}worker-b")
        await redis.set(
            f"{ARQ_HEARTBEAT_PREFIX}worker-expiring",
            datetime.now(UTC).isoformat(),
            ex=1,
        )
        await asyncio.sleep(1.2)
        worker_down = await client.get("/health/worker")
        assert worker_down.status_code == 503
        assert worker_down.json()["status"] == "down"
    finally:
        await close_redis_client(redis)


@pytest.mark.integration
async def test_profile_lifecycle_dst_immutability_and_user_optimistic_lock(
    live_api_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """Verify DST ambiguity 422, immutable BirthProfile guard, pagination, and user locking."""
    client, settings = live_api_client

    # 1. DST fall-back fold with policy='raise' -> HTTP 422
    dst_resp = await client.post(
        "/api/v1/profiles",
        json={
            "name": "DST Fold Test",
            "birth_date": "2023-11-05",
            "birth_time": "01:30:00",
            "latitude": 40.7128,
            "longitude": -74.0060,
            "iana_timezone": "America/New_York",
            "dst_ambiguity_policy": "raise",
        },
    )
    assert dst_resp.status_code == 422
    assert dst_resp.json()["error"]["code"] == "AMBIGUOUS_LOCAL_TIME"

    # 2. Disambiguated creation -> 201 Created + GET + list pagination
    create_resp = await client.post(
        "/api/v1/profiles",
        json={
            "name": "Alice Immutable",
            "birth_date": "2023-11-05",
            "birth_time": "01:30:00",
            "latitude": 40.7128,
            "longitude": -74.0060,
            "dst_ambiguity_policy": "earlier",
            "place_name": "New York, NY",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    profile_id = UUID(created["id"])
    assert created["iana_timezone"] == "America/New_York"

    get_resp = await client.get(f"/api/v1/profiles/{profile_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == str(profile_id)

    list_resp = await client.get("/api/v1/profiles?limit=10&offset=0")
    assert list_resp.status_code == 200
    assert any(item["id"] == str(profile_id) for item in list_resp.json()["items"])

    # 3. Runtime BirthProfile immutability listener & User optimistic lock
    engine = create_async_db_engine(settings)
    session_factory = create_session_factory(engine)
    created_user_id: UUID | None = None
    try:
        async with session_factory() as session:
            profile = (
                await session.execute(select(BirthProfile).where(BirthProfile.id == profile_id))
            ).scalar_one()
            profile.birth_date = date(1999, 1, 1)
            with pytest.raises(ImmutableRecordError, match="immutable"):
                await session.flush()
            await session.rollback()

        email = f"optlock-{uuid4().hex}@taravya.test"
        async with session_factory() as s1:
            repo1 = UserRepository(s1)
            u1 = await repo1.create(email=email)
            await s1.commit()
            created_user_id = u1.id

        async with session_factory() as s_a, session_factory() as s_b:
            ua = await UserRepository(s_a).get_by_id(created_user_id)
            ub = await UserRepository(s_b).get_by_id(created_user_id)
            assert ua is not None and ub is not None
            await UserRepository(s_a).set_active(ua, is_active=False)
            await s_a.commit()

            with pytest.raises(StaleDataError):
                await UserRepository(s_b).set_active(ub, is_active=False)
                await s_b.commit()
            await s_b.rollback()
    finally:
        async with session_factory() as cleanup:
            await cleanup.execute(
                text("DELETE FROM birth_profiles WHERE id = :pid"),
                {"pid": profile_id},
            )
            if created_user_id is not None:
                await cleanup.execute(
                    text("DELETE FROM users WHERE id = :uid"),
                    {"uid": created_user_id},
                )
            await cleanup.commit()
        await engine.dispose()


@pytest.mark.integration
async def test_concurrent_idempotency_key_race_and_409_mismatch(
    live_api_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """Concurrent POST /profiles with identical Idempotency-Key creates exactly one row."""
    client, settings = live_api_client
    idem_key = f"race-idem-{uuid4().hex}"
    marker_name = f"IdemRace-{uuid4().hex[:8]}"
    payload = {
        "name": marker_name,
        "birth_date": "1992-08-18",
        "birth_time": "14:25:00",
        "latitude": 19.0760,
        "longitude": 72.8777,
        "iana_timezone": "Asia/Kolkata",
    }

    responses = await asyncio.gather(
        *(
            client.post(
                "/api/v1/profiles",
                headers={"Idempotency-Key": idem_key},
                json=payload,
            )
            for _ in range(6)
        )
    )
    assert all(r.status_code == 201 for r in responses)
    returned_ids = {r.json()["id"] for r in responses}
    assert len(returned_ids) == 1
    profile_id = UUID(next(iter(returned_ids)))

    # Sequential replay must mark X-Idempotency-Replayed: true
    replay = await client.post(
        "/api/v1/profiles",
        headers={"Idempotency-Key": idem_key},
        json=payload,
    )
    assert replay.status_code == 201
    assert replay.headers.get("X-Idempotency-Replayed") == "true"
    assert replay.json()["id"] == str(profile_id)

    # Different payload with same Idempotency-Key must reject with 409 Conflict
    conflict = await client.post(
        "/api/v1/profiles",
        headers={"Idempotency-Key": idem_key},
        json={**payload, "name": "Tampered Payload"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_PAYLOAD_MISMATCH"

    engine = create_async_db_engine(settings)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as session:
            count = (
                await session.execute(
                    select(func.count(BirthProfile.id)).where(BirthProfile.name == marker_name)
                )
            ).scalar_one()
            assert count == 1

            await session.execute(
                text("DELETE FROM idempotency_keys WHERE idempotency_key = :k"),
                {"k": idem_key},
            )
            await session.execute(
                text("DELETE FROM birth_profiles WHERE id = :pid"),
                {"pid": profile_id},
            )
            await session.commit()
    finally:
        await engine.dispose()


@pytest.mark.integration
async def test_concurrent_chart_requests_zero_integrity_error_and_cache_tiers(
    live_api_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """Verify concurrent cold chart computation, Redis L1 hit, Postgres L2 hit, and Redis fail-open."""
    client, settings = live_api_client

    prof_resp = await client.post(
        "/api/v1/profiles",
        json={
            "name": "Chart Concurrency User",
            "birth_date": "1991-03-21",
            "birth_time": "06:15:00",
            "latitude": 28.6139,
            "longitude": 77.2090,
            "iana_timezone": "Asia/Kolkata",
        },
    )
    assert prof_resp.status_code == 201
    profile_id = prof_resp.json()["id"]

    # 1. 8 concurrent identical cold Vedic chart requests -> zero IntegrityError, 1 DB row
    concurrent_resps = await asyncio.gather(
        *(client.post("/api/v1/charts/vedic", json={"profile_id": profile_id}) for _ in range(8))
    )
    assert all(r.status_code == 200 for r in concurrent_resps)
    etags = {r.json()["etag"] for r in concurrent_resps}
    snapshot_ids = {r.json()["snapshot_id"] for r in concurrent_resps}
    assert len(etags) == 1
    assert len(snapshot_ids) == 1

    # 2. Tiered cache progression on KP endpoint: cold -> redis_hit -> flush L1 -> postgres_hit -> redis_hit
    kp_cold = await client.post("/api/v1/charts/kp", json={"profile_id": profile_id})
    assert kp_cold.status_code == 200
    assert kp_cold.json()["cache_status"] == "computed"
    assert kp_cold.headers["X-Cache-Status"] == "computed"
    assert kp_cold.headers["ETag"] == kp_cold.json()["etag"]

    kp_l1 = await client.post("/api/v1/charts/kp", json={"profile_id": profile_id})
    assert kp_l1.status_code == 200
    assert kp_l1.json()["cache_status"] == "redis_hit"
    assert kp_l1.json()["snapshot_id"] == kp_cold.json()["snapshot_id"]

    redis_client = create_redis_client(settings)
    try:
        keys = await redis_client.keys(f"taravya:snapshot:v1:kp:{profile_id}:*")
        if keys:
            await redis_client.delete(*keys)
    finally:
        await close_redis_client(redis_client)

    kp_l2 = await client.post("/api/v1/charts/kp", json={"profile_id": profile_id})
    assert kp_l2.status_code == 200
    assert kp_l2.json()["cache_status"] == "postgres_hit"
    assert kp_l2.json()["snapshot_id"] == kp_cold.json()["snapshot_id"]

    kp_l1_rewarmed = await client.post("/api/v1/charts/kp", json={"profile_id": profile_id})
    assert kp_l1_rewarmed.status_code == 200
    assert kp_l1_rewarmed.json()["cache_status"] == "redis_hit"

    # 3. Degraded Redis fail-open fallback cleanly serves from PostgreSQL L2 without 500
    engine = create_async_db_engine(settings)
    session_factory = create_session_factory(engine)
    bad_redis_settings = settings.model_copy(
        update={
            "redis_url": "redis://127.0.0.1:6399/0",
            "redis_connect_timeout_seconds": 0.2,
            "redis_socket_timeout_seconds": 0.2,
        }
    )
    bad_redis = create_redis_client(bad_redis_settings)
    try:
        async with session_factory() as session:
            snap_count = (
                await session.execute(
                    select(func.count(ChartSnapshot.id)).where(
                        ChartSnapshot.birth_profile_id == UUID(profile_id),
                        ChartSnapshot.chart_type == "vedic",
                    )
                )
            ).scalar_one()
            assert snap_count == 1

            degraded_svc = ChartService(
                session=session,
                redis=bad_redis,
                ephemeris=EphemerisEngine(settings.ephe_dir),
                settings=bad_redis_settings,
            )
            res = await degraded_svc.compute_vedic(
                profile_id=UUID(profile_id),
                config=VedicConfig.parashari_reference(),
                vimshottari_max_level=2,
            )
            assert res.cache_status == "postgres_hit"

            await session.execute(
                text("DELETE FROM birth_profiles WHERE id = :pid"),
                {"pid": UUID(profile_id)},
            )
            await session.commit()
    finally:
        await close_redis_client(bad_redis)
        await engine.dispose()


@pytest.mark.integration
async def test_all_v1_chart_panchang_and_matchmaking_endpoints(
    live_api_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """Verify Jaimini, Western, Numerology, Panchang (both modes), Matchmaking, and Polar 422."""
    client, settings = live_api_client

    bride = (
        await client.post(
            "/api/v1/profiles",
            json={
                "name": "Meera Sharma",
                "birth_date": "1994-06-12",
                "birth_time": "09:45:00",
                "latitude": 28.6139,
                "longitude": 77.2090,
                "iana_timezone": "Asia/Kolkata",
            },
        )
    ).json()
    groom = (
        await client.post(
            "/api/v1/profiles",
            json={
                "name": "Arjun Verma",
                "birth_date": "1992-02-04",
                "birth_time": "17:20:00",
                "latitude": 19.0760,
                "longitude": 72.8777,
                "iana_timezone": "Asia/Kolkata",
            },
        )
    ).json()
    polar = (
        await client.post(
            "/api/v1/profiles",
            json={
                "name": "Svalbard Polar",
                "birth_date": "1995-06-21",
                "birth_time": "12:00:00",
                "latitude": 78.2232,
                "longitude": 15.6267,
                "iana_timezone": "Arctic/Longyearbyen",
            },
        )
    ).json()

    # Jaimini
    jai = await client.post("/api/v1/charts/jaimini", json={"profile_id": bride["id"]})
    assert jai.status_code == 200
    assert jai.json()["house_system"] == "none"
    assert "chara_karakas" in jai.json()["payload"]

    # Western
    west = await client.post("/api/v1/charts/western", json={"profile_id": groom["id"]})
    assert west.status_code == 200
    assert west.json()["ayanamsa"] == "tropical"
    assert "aspects" in west.json()["payload"]

    # Numerology (different target_date must produce distinct snapshot_id & personal_year)
    num_2025 = await client.post(
        "/api/v1/charts/numerology",
        json={"profile_id": bride["id"], "target_date": "2025-07-01"},
    )
    num_2026 = await client.post(
        "/api/v1/charts/numerology",
        json={"profile_id": bride["id"], "target_date": "2026-07-01"},
    )
    assert num_2025.status_code == 200 and num_2026.status_code == 200
    assert num_2025.json()["snapshot_id"] != num_2026.json()["snapshot_id"]
    assert (
        num_2025.json()["payload"]["personal_year"] != num_2026.json()["payload"]["personal_year"]
    )

    # Panchang (profile_id & ad-hoc)
    panch_prof = await client.post("/api/v1/panchang", json={"profile_id": bride["id"]})
    panch_adhoc = await client.post(
        "/api/v1/panchang",
        json={
            "local_date": "2025-01-14",
            "local_time": "08:00:00",
            "latitude": 25.3176,
            "longitude": 82.9739,
            "iana_timezone": "Asia/Kolkata",
        },
    )
    assert panch_prof.status_code == 200 and panch_adhoc.status_code == 200
    assert "tithi" in panch_prof.json()["payload"]
    assert "nakshatra" in panch_adhoc.json()["payload"]

    # Matchmaking (cold + Redis hit)
    match_1 = await client.post(
        "/api/v1/matchmaking",
        json={"bride_profile_id": bride["id"], "groom_profile_id": groom["id"]},
    )
    match_2 = await client.post(
        "/api/v1/matchmaking",
        json={"bride_profile_id": bride["id"], "groom_profile_id": groom["id"]},
    )
    assert match_1.status_code == 200 and match_2.status_code == 200
    assert match_1.json()["payload"]["ashtakoota"]["max_points"] == 36.0
    assert match_2.json()["cache_status"] == "redis_hit"

    # High-latitude KP Placidus must fail loudly with HTTP 422 HOUSE_CALCULATION_ERROR
    polar_kp = await client.post("/api/v1/charts/kp", json={"profile_id": polar["id"]})
    assert polar_kp.status_code == 422
    assert polar_kp.json()["error"]["code"] == "HOUSE_CALCULATION_ERROR"

    # Cleanup PostgreSQL & Redis test artifacts
    engine = create_async_db_engine(settings)
    session_factory = create_session_factory(engine)
    redis_client = create_redis_client(settings)
    try:
        async with session_factory() as session:
            for pid in (bride["id"], groom["id"], polar["id"]):
                await session.execute(
                    text("DELETE FROM birth_profiles WHERE id = :pid"),
                    {"pid": UUID(pid)},
                )
            await session.commit()
        for prefix in (
            "taravya:snapshot:v1:*",
            "taravya:panchang:v1:*",
            "taravya:matchmaking:v1:*",
        ):
            ks = await redis_client.keys(prefix)
            if ks:
                await redis_client.delete(*ks)
    finally:
        await close_redis_client(redis_client)
        await engine.dispose()
