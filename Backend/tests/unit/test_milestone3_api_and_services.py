"""Unit tests for Jaimini chart orchestrator, schemas, exceptions, and API handlers."""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import ValidationError
from redis.exceptions import RedisError
from sqlalchemy.exc import OperationalError
from src.api.dependencies import (
    get_current_user,
    get_db_engine,
    get_ephemeris_engine,
    get_idempotency_service,
    get_profile_service,
    get_redis_client,
)
from src.api.exception_handlers import (
    handle_astro_engine_error,
    handle_taravya_error,
    handle_unexpected_error,
)
from src.api.schemas.charts import PanchangRequest, VedicChartRequest
from src.api.schemas.profiles import ProfileCreateRequest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import (
    AmbiguousLocalTimeError,
    CircumpolarSunError,
    EphemerisFileError,
    EphemerisRangeError,
    HouseCalculationError,
    NonExistentLocalTimeError,
    TimezoneResolutionError,
)
from src.astro_engine.core.timezone import DstAmbiguityPolicy
from src.astro_engine.core.types import Ayanamsa, GeoLocation, NodeType, PlanetBody
from src.astro_engine.jaimini import JaiminiConfig, compute_jaimini_chart
from src.astro_engine.vedic.constants import Rashi
from src.core.config import Settings
from src.core.exceptions import (
    IdempotencyConflictError,
    IdempotencyInProgressError,
    ImmutableRecordError,
    NotFoundError,
)
from src.main import create_app
from src.models.birth_profile import BirthProfile
from src.models.user import User
from src.services.serializers import serialize_astro_payload

from tests.conftest import TEST_JWT_SECRET


def _dummy_settings(ephe_dir: Path) -> Settings:
    return Settings(
        env="test",
        database_url="postgresql+asyncpg://taravya:pass@localhost:5434/taravya",
        redis_url="redis://localhost:6379/0",
        jwt_secret_key=TEST_JWT_SECRET,
        ephe_dir=ephe_dir,
        log_json=False,
    )


@pytest.mark.unit
def test_compute_jaimini_chart_and_serializer(ephemeris_engine: EphemerisEngine) -> None:
    """Single-pass Jaimini orchestrator computes complete context and serializes to JSON."""
    ctx = compute_jaimini_chart(
        local_date=date(1990, 5, 15),
        local_time=time(10, 30, 0),
        location=GeoLocation(latitude=28.6139, longitude=77.2090),
        config=JaiminiConfig.kn_rao_reference(ayanamsa=Ayanamsa.LAHIRI, node_type=NodeType.MEAN),
        engine=ephemeris_engine,
        iana_timezone="Asia/Kolkata",
    )

    assert len(ctx.planet_longitudes) == 9
    assert isinstance(ctx.lagna_rashi, Rashi)
    assert ctx.chara_karakas.atmakaraka in PlanetBody
    assert ctx.arudha_padas.arudha_lagna.house_number == 1
    assert len(ctx.chara_dasha.mahadashas) == 12
    assert len(ctx.rashi_drishti) == 12
    assert len(ctx.argala_from_lagna) == 4
    assert len(ctx.argala_from_karakamsha) == 4

    serialized = serialize_astro_payload(ctx)
    encoded = json.dumps(serialized)
    assert isinstance(encoded, str)
    assert serialized["engine_version"] == ctx.engine_version
    assert "sun" in serialized["planet_longitudes"]


@pytest.mark.unit
def test_request_schema_validations() -> None:
    """Pydantic request schemas reject timezone-aware times and ambiguous Panchang inputs."""
    with pytest.raises(ValidationError):
        ProfileCreateRequest(
            name="  ",
            birth_date=date(1990, 1, 1),
            birth_time=time(12, 0, 0),
            latitude=28.6,
            longitude=77.2,
        )

    with pytest.raises(ValidationError):
        ProfileCreateRequest(
            name="Aware Time",
            birth_date=date(1990, 1, 1),
            birth_time=time(12, 0, 0, tzinfo=UTC),
            latitude=28.6,
            longitude=77.2,
        )

    # Panchang XOR checks
    with pytest.raises(ValidationError):
        PanchangRequest()

    with pytest.raises(ValidationError):
        PanchangRequest(
            profile_id=uuid.uuid4(),
            local_date=date(2024, 1, 1),
            local_time=time(12, 0, 0),
            latitude=28.6,
            longitude=77.2,
        )

    # VedicChartRequest default & explicit vimshottari_max_level
    pid = uuid.uuid4()
    assert VedicChartRequest(profile_id=pid).vimshottari_max_level == 2
    assert VedicChartRequest(profile_id=pid, vimshottari_max_level=3).vimshottari_max_level == 3
    assert VedicChartRequest(profile_id=pid, vimshottari_max_level=4).vimshottari_max_level == 4


@pytest.mark.unit
async def test_exception_handlers_map_domain_errors_cleanly() -> None:
    """All AstroEngineError & TaravyaError subclasses map cleanly without stack leaks."""
    from starlette.requests import Request

    dummy_request = Request({"type": "http", "method": "GET", "path": "/", "headers": []})

    cases: list[tuple[Exception, int, str]] = [
        (AmbiguousLocalTimeError("ambiguous fold"), 422, "AMBIGUOUS_LOCAL_TIME"),
        (NonExistentLocalTimeError("dst gap"), 422, "NON_EXISTENT_LOCAL_TIME"),
        (TimezoneResolutionError("ocean"), 422, "TIMEZONE_RESOLUTION_FAILED"),
        (HouseCalculationError("polar"), 422, "HOUSE_CALCULATION_ERROR"),
        (CircumpolarSunError("polar sun"), 422, "CIRCUMPOLAR_SUN_ERROR"),
        (EphemerisRangeError("outside 1800-2399"), 422, "EPHEMERIS_RANGE_ERROR"),
        (EphemerisFileError("missing se1"), 503, "EPHEMERIS_UNAVAILABLE"),
    ]
    for exc, expected_status, expected_code in cases:
        resp = await handle_astro_engine_error(dummy_request, exc)
        assert resp.status_code == expected_status
        body = json.loads(bytes(resp.body))
        assert body["error"]["code"] == expected_code

    taravya_cases: list[tuple[Exception, int, str]] = [
        (NotFoundError("missing", code="PROFILE_NOT_FOUND"), 404, "PROFILE_NOT_FOUND"),
        (
            ImmutableRecordError("immutable", code="BIRTH_PROFILE_IMMUTABLE"),
            409,
            "BIRTH_PROFILE_IMMUTABLE",
        ),
        (
            IdempotencyConflictError("mismatch", code="IDEMPOTENCY_KEY_PAYLOAD_MISMATCH"),
            409,
            "IDEMPOTENCY_KEY_PAYLOAD_MISMATCH",
        ),
        (
            IdempotencyInProgressError("busy", code="IDEMPOTENCY_REQUEST_IN_PROGRESS"),
            409,
            "IDEMPOTENCY_REQUEST_IN_PROGRESS",
        ),
    ]
    for exc, expected_status, expected_code in taravya_cases:
        resp = await handle_taravya_error(dummy_request, exc)
        assert resp.status_code == expected_status
        body = json.loads(bytes(resp.body))
        assert body["error"]["code"] == expected_code
        if isinstance(exc, IdempotencyInProgressError):
            assert resp.headers.get("Retry-After") == "1"

    unhandled = await handle_unexpected_error(dummy_request, RuntimeError("secret db detail"))
    assert unhandled.status_code == 500
    unhandled_body = json.loads(bytes(unhandled.body))
    assert unhandled_body["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert "secret db detail" not in unhandled_body["error"]["message"]


@pytest.mark.unit
async def test_api_dst_422_and_idempotency_replay_and_409_unit(ephe_dir: Path) -> None:
    """FastAPI endpoints propagate X-Request-ID, return 422 on DST fold, and replay/409 idempotency."""
    app = create_app(_dummy_settings(ephe_dir))

    class _FakeProfileService:
        async def create_profile(self, **kwargs: Any) -> BirthProfile:
            if (
                kwargs["birth_date"] == date(2023, 11, 5)
                and kwargs["birth_time"] == time(1, 30, 0)
                and kwargs["dst_ambiguity_policy"] == DstAmbiguityPolicy.RAISE
            ):
                raise AmbiguousLocalTimeError("Ambiguous local timestamp during DST fall-back")
            return BirthProfile(
                id=uuid.uuid4(),
                user_id=None,
                name=kwargs["name"],
                birth_date=kwargs["birth_date"],
                birth_time=kwargs["birth_time"],
                latitude=kwargs["latitude"],
                longitude=kwargs["longitude"],
                iana_timezone=kwargs["iana_timezone"] or "Asia/Kolkata",
                dst_ambiguity_policy=kwargs["dst_ambiguity_policy"].value,
                place_name=kwargs["place_name"],
                created_at=datetime.now(UTC),
            )

    class _FakeIdempotencyService:
        def __init__(self) -> None:
            self.store: dict[str, tuple[str, int, dict[str, Any]]] = {}

        async def execute_idempotent(
            self,
            *,
            idempotency_key: str,
            endpoint: str,
            request_payload: Mapping[str, Any],
            action: Any,
            actor_scope: str = "anon",
        ) -> tuple[int, dict[str, Any], bool]:
            sig = json.dumps(
                {"ep": endpoint, "s": actor_scope, "p": dict(request_payload)},
                sort_keys=True,
                default=str,
            )
            if idempotency_key in self.store:
                prev_sig, status_code, body = self.store[idempotency_key]
                if prev_sig != sig:
                    raise IdempotencyConflictError(
                        "Idempotency-Key reused with different payload",
                        code="IDEMPOTENCY_KEY_PAYLOAD_MISMATCH",
                    )
                return status_code, body, True
            status_code, body = await action()
            self.store[idempotency_key] = (sig, status_code, body)
            return status_code, body, False

    fake_profile = _FakeProfileService()
    fake_idem = _FakeIdempotencyService()
    fake_user = User(
        id=uuid.uuid4(),
        email="unit@taravya.test",
        role="user",
        is_active=True,
        created_at=datetime.now(UTC),
    )
    app.dependency_overrides[get_current_user] = lambda: fake_user
    app.dependency_overrides[get_profile_service] = lambda: fake_profile
    app.dependency_overrides[get_idempotency_service] = lambda: fake_idem

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        # 1. DST ambiguity -> 422 + X-Request-ID echo
        dst_resp = await client.post(
            "/api/v1/profiles",
            headers={"X-Request-ID": "req-dst-422"},
            json={
                "name": "DST Case",
                "birth_date": "2023-11-05",
                "birth_time": "01:30:00",
                "latitude": 40.7128,
                "longitude": -74.0060,
                "iana_timezone": "America/New_York",
                "dst_ambiguity_policy": "raise",
            },
        )
        assert dst_resp.status_code == 422
        assert dst_resp.headers["X-Request-ID"] == "req-dst-422"
        assert dst_resp.json()["error"]["code"] == "AMBIGUOUS_LOCAL_TIME"

        # 2. Idempotency create -> replay -> 409 conflict
        base_payload = {
            "name": "Ravi",
            "birth_date": "1990-05-15",
            "birth_time": "10:30:00",
            "latitude": 28.6139,
            "longitude": 77.2090,
            "iana_timezone": "Asia/Kolkata",
        }
        r1 = await client.post(
            "/api/v1/profiles",
            headers={"Idempotency-Key": "idem-unit-1"},
            json=base_payload,
        )
        assert r1.status_code == 201
        assert "X-Idempotency-Replayed" not in r1.headers

        r2 = await client.post(
            "/api/v1/profiles",
            headers={"Idempotency-Key": "idem-unit-1"},
            json=base_payload,
        )
        assert r2.status_code == 201
        assert r2.headers.get("X-Idempotency-Replayed") == "true"
        assert r2.json()["id"] == r1.json()["id"]

        r3 = await client.post(
            "/api/v1/profiles",
            headers={"Idempotency-Key": "idem-unit-1"},
            json={**base_payload, "name": "Different Name"},
        )
        assert r3.status_code == 409
        assert r3.json()["error"]["code"] == "IDEMPOTENCY_KEY_PAYLOAD_MISMATCH"

        # 3. Pydantic validator ValueError (timezone-aware birth_time) -> 422 with correlation_id
        val_resp = await client.post(
            "/api/v1/profiles",
            headers={"X-Request-ID": "req-val-422"},
            json={
                **base_payload,
                "birth_time": "10:28:10.589Z",
            },
        )
        assert val_resp.status_code == 422
        assert val_resp.headers["X-Request-ID"] == "req-val-422"
        val_body = val_resp.json()
        assert val_body["error"]["code"] == "REQUEST_VALIDATION_ERROR"
        assert val_body["error"]["correlation_id"] == "req-val-422"
        errors = val_body["error"]["details"]["errors"]
        assert len(errors) == 1
        assert errors[0]["loc"] == ["body", "birth_time"]
        assert "timezone-naive" in str(errors[0]["ctx"]["error"])


@pytest.mark.unit
async def test_health_ready_returns_503_when_dependencies_down(ephe_dir: Path) -> None:
    """Readiness probe reports 503 degraded when Redis or PostgreSQL fails."""
    app = create_app(_dummy_settings(ephe_dir))

    class _DownRedis:
        async def ping(self) -> bool:
            raise RedisError("connection refused")

    class _DownEngine:
        def connect(self) -> Any:
            raise OperationalError("SELECT 1", {}, Exception("postgres unreachable"))

    app.dependency_overrides[get_redis_client] = lambda: _DownRedis()
    app.dependency_overrides[get_ephemeris_engine] = lambda: EphemerisEngine(ephe_dir)
    app.dependency_overrides[get_db_engine] = lambda: _DownEngine()

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        live = await client.get("/health/live")
        assert live.status_code == 200
        assert live.json()["status"] == "ok"

        ready = await client.get("/health/ready")
        assert ready.status_code == 503
        assert ready.json()["status"] == "degraded"
        assert ready.json()["dependencies"]["postgres"]["status"] == "down"
        assert ready.json()["dependencies"]["redis"]["status"] == "down"
        assert ready.json()["dependencies"]["ephemeris"]["status"] == "up"


@pytest.mark.unit
async def test_lifespan_fails_fast_when_ephemeris_missing(tmp_path: Path) -> None:
    """Application startup immediately raises EphemerisFileError if .se1 dir is missing."""
    app = create_app(_dummy_settings(tmp_path / "missing_ephe"))
    with pytest.raises(EphemerisFileError):
        async with app.router.lifespan_context(app):
            pass
