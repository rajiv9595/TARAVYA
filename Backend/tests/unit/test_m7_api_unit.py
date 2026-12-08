"""Unit tests for Backend Milestone 7 FastAPI endpoints (Varshaphal, Prashna, Doshas/Remedies)."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import date, time
from pathlib import Path
from typing import Any

import httpx
import pytest
from redis.exceptions import RedisError
from src.api.dependencies import (
    get_ai_analysis_service,
    get_compute_semaphore,
    get_current_user,
    get_db_session,
    get_ephemeris_engine,
    get_redis_client,
)
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.core.config import Settings
from src.main import create_app
from src.models.birth_profile import BirthProfile
from src.models.user import User
from src.services.ai_analysis_service import AIAnalysisService

from tests.conftest import TEST_JWT_SECRET

EPHE_DIR = Path(__file__).resolve().parents[2] / "ephe"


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
        email="m7-api@taravya.local",
        role="user",
        is_active=True,
    )


class _FakeRedis:
    """Async Redis stub supporting failure injection for fail-open verification."""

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
    """Minimal AsyncSession placeholder paired with mocked BirthProfileRepository."""


def _sample_profile(owner_id: uuid.UUID) -> BirthProfile:
    return BirthProfile(
        id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
        user_id=owner_id,
        name="Anaparthy Native",
        birth_date=date(2005, 8, 17),
        birth_time=time(0, 2, 0),
        latitude=16.9341,
        longitude=81.9552,
        iana_timezone="Asia/Kolkata",
        place_name="Anaparthy",
        dst_ambiguity_policy="raise",
    )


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
    app.dependency_overrides[get_ai_analysis_service] = lambda: AIAnalysisService(
        session=_FakeRepoSession(),  # type: ignore[arg-type]
        redis=fake_redis,
        ephemeris=ephemeris_engine,
        settings=settings,
        compute_semaphore=sem,
    )
    return app


@pytest.mark.unit
@pytest.mark.asyncio
async def test_m7_endpoints_auth_idor_and_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unauthenticated requests yield 401; foreign profile yields 404; invalid inputs yield 422."""
    eng = EphemerisEngine(EPHE_DIR)
    user = _dummy_user()
    profile = _sample_profile(user.id)
    fake_redis = _FakeRedis()
    app = _build_api_app(eng, monkeypatch, fake_redis=fake_redis, owned_profile=profile)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        foreign_id = "99999999-9999-9999-9999-999999999999"

        # IDOR -> 404 on Varshaphal and Doshas+Remedies
        r_var_idor = await client.post(
            "/api/v1/charts/varshaphal",
            json={"profile_id": foreign_id, "varsha_year": 2026},
        )
        assert r_var_idor.status_code == 404
        assert r_var_idor.json()["error"]["code"] == "PROFILE_NOT_FOUND"

        r_dosha_idor = await client.post(
            "/api/v1/charts/analysis/doshas-and-remedies",
            json={"profile_id": foreign_id},
        )
        assert r_dosha_idor.status_code == 404
        assert r_dosha_idor.json()["error"]["code"] == "PROFILE_NOT_FOUND"

        # Invalid KP horary number (250) -> 422 validation
        r_bad_kp = await client.post(
            "/api/v1/charts/prashna",
            json={
                "local_date": "2026-04-08",
                "local_time": "10:30:00",
                "latitude": 16.9341,
                "longitude": 81.9552,
                "kp_horary_number": 250,
            },
        )
        assert r_bad_kp.status_code == 422

        # Removing get_current_user override enforces 401
        app.dependency_overrides.pop(get_current_user, None)
        r_unauth = await client.post(
            "/api/v1/charts/varshaphal",
            json={"profile_id": str(profile.id), "varsha_year": 2026},
        )
        assert r_unauth.status_code == 401


@pytest.mark.unit
@pytest.mark.asyncio
async def test_m7_varshaphal_prashna_and_doshas_cache_and_fail_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Varshaphal, Prashna (KP-249 & moment), Doshas/Remedies & Redis caching/fail-open."""
    eng = EphemerisEngine(EPHE_DIR)
    user = _dummy_user()
    profile = _sample_profile(user.id)
    fake_redis = _FakeRedis()
    app = _build_api_app(eng, monkeypatch, fake_redis=fake_redis, owned_profile=profile)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Varshaphal computed -> redis_hit
        req_var = {"profile_id": str(profile.id), "varsha_year": 2026}
        r_v1 = await client.post("/api/v1/charts/varshaphal", json=req_var)
        assert r_v1.status_code == 200
        assert r_v1.headers["X-Cache-Status"] == "computed"
        body_v1 = r_v1.json()
        assert body_v1["engine_version"] == ENGINE_VERSION
        assert body_v1["chart_type"] == "varshaphal"
        assert body_v1["payload"]["muntha_rashi"] == 11
        assert body_v1["payload"]["panchadhikari"]["varsheshwar"] in {
            "sun",
            "moon",
            "mars",
            "mercury",
            "jupiter",
            "venus",
            "saturn",
        }
        assert len(body_v1["payload"]["sahams"]) == 6

        r_v2 = await client.post("/api/v1/charts/varshaphal", json=req_var)
        assert r_v2.status_code == 200
        assert r_v2.headers["X-Cache-Status"] == "redis_hit"

        # 2. Prashna with KP Horary 108 -> exact division match
        r_pr = await client.post(
            "/api/v1/charts/prashna",
            json={
                "local_date": "2026-04-08",
                "local_time": "10:30:00",
                "latitude": 16.9341,
                "longitude": 81.9552,
                "iana_timezone": "Asia/Kolkata",
                "ayanamsa": "krishnamurti",
                "kp_horary_number": 108,
            },
        )
        assert r_pr.status_code == 200
        body_pr = r_pr.json()
        assert body_pr["chart_type"] == "prashna"
        assert body_pr["payload"]["kp_horary"]["horary_number"] == 108
        assert body_pr["payload"]["kp_horary"]["cusps"][0]["lords"]["division_249_number"] == 108
        assert body_pr["payload"]["panchang"]["almanac"] is not None

        # 3. Prashna live moment (local_date omitted) without kp_horary_number
        r_pr_live = await client.post(
            "/api/v1/charts/prashna",
            json={"latitude": 16.9341, "longitude": 81.9552},
        )
        assert r_pr_live.status_code == 200
        assert r_pr_live.json()["payload"]["kp_horary"] is None
        assert r_pr_live.json()["payload"]["kp_moment"] is not None

        # 4. Doshas & Remedies
        r_dr = await client.post(
            "/api/v1/charts/analysis/doshas-and-remedies",
            json={"profile_id": str(profile.id)},
        )
        assert r_dr.status_code == 200
        body_dr = r_dr.json()
        assert body_dr["chart_type"] == "doshas_and_remedies"
        assert body_dr["payload"]["lagna_rashi"] == 2
        assert body_dr["payload"]["moon_rashi"] == 9
        assert "kaal_sarp" in body_dr["payload"]["doshas_and_vulnerabilities"]
        assert len(body_dr["payload"]["functional_and_remedies"]["trikona_gemstones"]) == 3

        # 5. Redis outage fail-open check
        fake_redis.fail_ops = True
        r_degraded = await client.post("/api/v1/charts/varshaphal", json=req_var)
        assert r_degraded.status_code == 200
        assert r_degraded.headers["X-Cache-Status"] == "computed"
