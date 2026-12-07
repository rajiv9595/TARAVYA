"""Unit tests for upgraded Panchang Almanac and Gochar Transits FastAPI endpoints."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import date, time
from typing import Any

import httpx
import pytest
from redis.exceptions import RedisError
from src.api.dependencies import (
    get_chart_service,
    get_compute_semaphore,
    get_current_user,
    get_db_session,
    get_ephemeris_engine,
    get_redis_client,
    get_transit_service,
)
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.core.config import Settings
from src.main import create_app
from src.models.birth_profile import BirthProfile
from src.models.user import User
from src.services.chart_service import ChartService
from src.services.transit_service import TransitService

from tests.conftest import TEST_JWT_SECRET


def _unit_settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/taravya_test",
        redis_url="redis://127.0.0.1:6379/1",
        jwt_secret_key=TEST_JWT_SECRET,
        rate_limit_enabled=False,
    )


def _dummy_user() -> User:
    return User(
        id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        email="transit-api@taravya.local",
        role="user",
        is_active=True,
    )


class _FakeRedis:
    """In-memory async Redis stub with failure injection and Lua script mock."""

    def __init__(self, *, fail_ops: bool = False) -> None:
        self.store: dict[str, str] = {}
        self.fail_ops = fail_ops

    async def get(self, key: str) -> str | None:
        if self.fail_ops:
            raise RedisError("redis get unavailable")
        return self.store.get(key)

    async def set(self, key: str, value: str, *, ex: int | None = None) -> bool:
        _ = ex
        if self.fail_ops:
            raise RedisError("redis set unavailable")
        self.store[key] = value
        return True

    def register_script(self, _lua: str) -> Any:
        async def _run(*_args: Any, **_kwargs: Any) -> list[int]:
            return [1, 29, 9999999999, 0]

        return _run


class _FakeRepoSession:
    """Minimal session stub paired with patched BirthProfileRepository ownership check."""


def _build_api_app(
    ephemeris_engine: EphemerisEngine,
    monkeypatch: pytest.MonkeyPatch,
    *,
    fake_redis: Any,
    owned_profile: BirthProfile,
) -> Any:
    settings = _unit_settings()
    app = create_app(settings)
    user = _dummy_user()

    async def _get_by_id(
        _self: Any,
        profile_id: uuid.UUID,
        *,
        owner_user_id: uuid.UUID | None = None,
    ) -> BirthProfile | None:
        if profile_id == owned_profile.id and (
            owner_user_id is None or owner_user_id == owned_profile.user_id
        ):
            return owned_profile
        return None

    from src.repositories.profile_repo import BirthProfileRepository

    monkeypatch.setattr(BirthProfileRepository, "get_by_id", _get_by_id)

    async def _fake_db() -> AsyncIterator[Any]:
        yield _FakeRepoSession()

    sem = asyncio.Semaphore(4)
    app.dependency_overrides[get_db_session] = _fake_db
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_redis_client] = lambda: fake_redis
    app.dependency_overrides[get_ephemeris_engine] = lambda: ephemeris_engine
    app.dependency_overrides[get_compute_semaphore] = lambda: sem
    app.dependency_overrides[get_chart_service] = lambda: ChartService(
        session=_FakeRepoSession(),  # type: ignore[arg-type]
        redis=fake_redis,
        ephemeris=ephemeris_engine,
        settings=settings,
        compute_semaphore=sem,
    )
    app.dependency_overrides[get_transit_service] = lambda: TransitService(
        session=_FakeRepoSession(),  # type: ignore[arg-type]
        redis=fake_redis,
        ephemeris=ephemeris_engine,
        settings=settings,
        compute_semaphore=sem,
    )
    return app


def _sample_profile(owner_id: uuid.UUID) -> BirthProfile:
    return BirthProfile(
        id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
        user_id=owner_id,
        name="Chart One",
        birth_date=date(2005, 8, 17),
        birth_time=time(0, 2, 0),
        latitude=16.9341,
        longitude=81.9552,
        iana_timezone="Asia/Kolkata",
        dst_ambiguity_policy="raise",
        place_name="Anaparthy, Andhra Pradesh, India",
    )


@pytest.mark.asyncio
async def test_panchang_endpoint_returns_almanac_and_respects_toggle(
    ephemeris_engine: EphemerisEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_redis = _FakeRedis()
    owner = _dummy_user()
    app = _build_api_app(
        ephemeris_engine,
        monkeypatch,
        fake_redis=fake_redis,
        owned_profile=_sample_profile(owner.id),
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        full_resp = await client.post(
            "/api/v1/panchang",
            json={
                "local_date": "2026-04-07",
                "local_time": "12:00:00",
                "latitude": 28.6139,
                "longitude": 77.2090,
                "iana_timezone": "Asia/Kolkata",
            },
        )
        hit_resp = await client.post(
            "/api/v1/panchang",
            json={
                "local_date": "2026-04-07",
                "local_time": "12:00:00",
                "latitude": 28.6139,
                "longitude": 77.2090,
                "iana_timezone": "Asia/Kolkata",
            },
        )
        lean_resp = await client.post(
            "/api/v1/panchang",
            json={
                "local_date": "2026-04-07",
                "local_time": "12:00:00",
                "latitude": 28.6139,
                "longitude": 77.2090,
                "iana_timezone": "Asia/Kolkata",
                "include_almanac": False,
            },
        )

    assert full_resp.status_code == 200
    assert full_resp.headers["X-Cache-Status"] == "computed"
    full_body = full_resp.json()
    assert full_body["engine_version"] == ENGINE_VERSION
    alm = full_body["payload"]["almanac"]
    assert alm is not None
    assert len(alm["choghadiyas"]) == 16
    assert len(alm["horas"]) == 24
    assert alm["lunar_calendar"]["shaka_samvat"] == 1948
    assert alm["lunar_calendar"]["samvatsara"] == "Parabhava"

    assert hit_resp.status_code == 200
    assert hit_resp.headers["X-Cache-Status"] == "redis_hit"

    assert lean_resp.status_code == 200
    assert lean_resp.json()["payload"]["almanac"] is None


@pytest.mark.asyncio
async def test_transit_snapshot_and_events_endpoints_idor_cache_and_auth(
    ephemeris_engine: EphemerisEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Verify authentication enforced cleanly when no override present.
    unauth_app = create_app(_unit_settings())

    async def _empty_db() -> AsyncIterator[None]:
        yield None

    unauth_app.dependency_overrides[get_db_session] = _empty_db
    unauth_app.dependency_overrides[get_redis_client] = lambda: None
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=unauth_app), base_url="http://testserver"
    ) as client:
        r1 = await client.post(
            "/api/v1/transits/snapshot",
            json={"profile_id": "33333333-3333-3333-3333-333333333333"},
        )
        r2 = await client.post(
            "/api/v1/transits/events",
            json={"start_date": "2025-10-01", "end_date": "2026-07-01"},
        )
    assert r1.status_code == 401
    assert r2.status_code == 401

    # 2. Authenticated requests with Redis hit/miss and IDOR checks.
    owner = _dummy_user()
    profile = _sample_profile(owner.id)
    fake_redis = _FakeRedis()
    app = _build_api_app(
        ephemeris_engine,
        monkeypatch,
        fake_redis=fake_redis,
        owned_profile=profile,
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # Missing/non-owned profile ID -> 404 PROFILE_NOT_FOUND
        idor_resp = await client.post(
            "/api/v1/transits/snapshot",
            json={"profile_id": "99999999-9999-9999-9999-999999999999"},
        )
        assert idor_resp.status_code == 404
        assert idor_resp.json()["error"]["code"] == "PROFILE_NOT_FOUND"

        # Owned snapshot miss -> computed -> redis_hit
        snap_payload = {
            "profile_id": str(profile.id),
            "transit_date": "2026-10-01",
            "transit_time": "17:30:00",
            "iana_timezone": "Asia/Kolkata",
        }
        s1 = await client.post("/api/v1/transits/snapshot", json=snap_payload)
        s2 = await client.post("/api/v1/transits/snapshot", json=snap_payload)

        assert s1.status_code == 200
        assert s1.headers["X-Cache-Status"] == "computed"
        assert s2.status_code == 200
        assert s2.headers["X-Cache-Status"] == "redis_hit"
        s1_data = s1.json()
        assert s1_data["engine_version"] == ENGINE_VERSION
        assert s1_data["chart_type"] == "transit_snapshot"
        assert s1_data["payload"]["sade_sati"]["is_active"] is False
        assert s1_data["payload"]["dhaiya"]["dhaiya_type"] == "kantaka_4th"

        # Live default moment (omitting transit_date/time/coords) succeeds cleanly.
        live_snap = await client.post(
            "/api/v1/transits/snapshot",
            json={"profile_id": str(profile.id)},
        )
        assert live_snap.status_code == 200

        # Events endpoint: Redis miss -> computed -> hit, plus > 730d validation 422.
        events_req = {
            "start_date": "2025-10-01",
            "end_date": "2026-07-01",
            "bodies": ["jupiter"],
        }
        e1 = await client.post("/api/v1/transits/events", json=events_req)
        e2 = await client.post("/api/v1/transits/events", json=events_req)
        assert e1.status_code == 200
        assert e1.headers["X-Cache-Status"] == "computed"
        assert e2.status_code == 200
        assert e2.headers["X-Cache-Status"] == "redis_hit"
        rashi_events = [
            ev for ev in e1.json()["payload"]["events"] if ev["event_type"] == "rashi_ingress"
        ]
        assert len(rashi_events) == 3

        bad_span = await client.post(
            "/api/v1/transits/events",
            json={"start_date": "2024-01-01", "end_date": "2026-01-05"},
        )
        assert bad_span.status_code == 422


@pytest.mark.asyncio
async def test_transit_service_degrades_gracefully_when_redis_fails(
    ephemeris_engine: EphemerisEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = _dummy_user()
    profile = _sample_profile(owner.id)
    broken_redis = _FakeRedis(fail_ops=True)
    app = _build_api_app(
        ephemeris_engine,
        monkeypatch,
        fake_redis=broken_redis,
        owned_profile=profile,
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        resp = await client.post(
            "/api/v1/transits/events",
            json={"start_date": "2026-03-01", "end_date": "2026-03-10", "bodies": ["mars"]},
        )
    assert resp.status_code == 200
    assert resp.headers["X-Cache-Status"] == "computed"
