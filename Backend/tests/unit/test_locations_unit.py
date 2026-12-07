"""Unit tests for Geoapify Address Autocomplete, Redis L1 cache, key redaction, & TimezoneFinder."""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from redis.exceptions import RedisError
from src.api.dependencies import (
    get_current_user,
    get_db_session,
    get_location_service,
    get_redis_client,
)
from src.core.config import Settings
from src.main import create_app
from src.models.user import User
from src.services.location_service import (
    GeoapifyLocationService,
    build_geoapify_cache_key,
    normalize_location_query,
)
from timezonefinder import TimezoneFinder

from tests.conftest import TEST_JWT_SECRET


def _unit_settings(
    *,
    geoapify_api_key: str | None = "unit-test-geoapify-key",
    cache_ttl: int = 604800,
) -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/taravya_test",
        redis_url="redis://127.0.0.1:6379/1",
        jwt_secret_key=TEST_JWT_SECRET,
        geoapify_api_key=geoapify_api_key,
        geoapify_timeout_seconds=2.0,
        geoapify_cache_ttl_seconds=cache_ttl,
    )


def _dummy_user() -> User:
    return User(
        id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        email="geoapify-tester@taravya.local",
        role="user",
        is_active=True,
    )


class _FakeRedisCache:
    """In-memory async Redis stub tracking get/set/eval calls and optional failure injection."""

    def __init__(self, *, fail_ops: bool = False) -> None:
        self.store: dict[str, str] = {}
        self.set_calls: list[tuple[str, int | None]] = []
        self.fail_ops = fail_ops

    async def get(self, key: str) -> str | None:
        if self.fail_ops:
            raise RedisError("simulated redis get failure")
        return self.store.get(key)

    async def set(self, key: str, value: str, *, ex: int | None = None) -> bool:
        if self.fail_ops:
            raise RedisError("simulated redis set failure")
        self.store[key] = value
        self.set_calls.append((key, ex))
        return True

    def register_script(self, _lua: str) -> Any:
        # Allow rate limiter Lua script execution in unit tests using FakeRedis.
        async def _run(*_args: Any, **_kwargs: Any) -> list[int]:
            return [1, 119, 9999999999, 0]

        return _run


class _OceanMissingTimezoneFinder(TimezoneFinder):
    """Stub TimezoneFinder returning None for all lookups to test UTC fallback."""

    def __init__(self) -> None:
        pass

    def timezone_at_land(self, *, lng: float, lat: float) -> str | None:
        _ = (lng, lat)
        return None

    def timezone_at(self, *, lng: float, lat: float) -> str | None:
        _ = (lng, lat)
        return None


def _build_test_app(
    *,
    settings: Settings,
    mock_handler: Any,
    redis_client: Any = None,
    timezone_finder: TimezoneFinder | None = None,
) -> Any:
    app = create_app(settings)
    user = _dummy_user()
    tf = timezone_finder or TimezoneFinder(in_memory=True)
    http_client = httpx.AsyncClient(
        transport=httpx.MockTransport(mock_handler),
        follow_redirects=False,
    )
    service = GeoapifyLocationService(
        settings=settings,
        http_client=http_client,
        redis_client=redis_client,
        timezone_finder=tf,
        timezone_lock=threading.Lock(),
    )
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_redis_client] = lambda: None
    app.dependency_overrides[get_location_service] = lambda: service
    return app


def test_normalize_query_and_cache_key_determinism() -> None:
    assert normalize_location_query("  Anaparthy   Andhra Pradesh  ") == "anaparthy andhra pradesh"
    k1 = build_geoapify_cache_key(
        query="  Anaparthy   India ",
        limit=8,
        language_code="EN",
        country_code="IN",
    )
    k2 = build_geoapify_cache_key(
        query="anaparthy india",
        limit=8,
        language_code="en",
        country_code="in",
    )
    k3 = build_geoapify_cache_key(
        query="anaparthy india",
        limit=5,
        language_code="en",
        country_code="in",
    )
    assert k1 == k2
    assert k1.startswith("taravya:loc:geoapify:v1:")
    assert k1 != k3


@pytest.mark.asyncio
async def test_location_endpoints_require_auth_and_resolve_route_removed() -> None:
    settings = _unit_settings()
    app = create_app(settings)

    async def _fake_db_session() -> AsyncIterator[None]:
        yield None

    app.dependency_overrides[get_db_session] = _fake_db_session
    app.dependency_overrides[get_redis_client] = lambda: None
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        unauth_resp = await client.post(
            "/api/v1/locations/autocomplete",
            json={"query": "Anaparthy"},
        )
        removed_resolve = await client.post(
            "/api/v1/locations/resolve",
            json={"place_id": "legacy"},
        )

    assert unauth_resp.status_code == 401
    assert removed_resolve.status_code == 404


@pytest.mark.asyncio
async def test_geoapify_autocomplete_live_miss_and_redis_hit_cycle() -> None:
    upstream_calls: list[dict[str, str]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        upstream_calls.append(dict(request.url.params.items()))
        text_param = request.url.params.get("text", "")
        if text_param == "NowherePlace":
            return httpx.Response(200, json={"results": []})
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "place_id": "geo_anaparthy_1",
                        "address_line1": "Anaparthy",
                        "address_line2": "East Godavari, Andhra Pradesh, India",
                        "city": "Anaparthy",
                        "state": "Andhra Pradesh",
                        "country": "India",
                        "formatted": "Anaparthy, Andhra Pradesh, India",
                        "lat": 16.9341234,
                        "lon": 81.9552876,
                        "result_type": "city",
                        "timezone": {"name": "Asia/Kolkata"},
                    }
                ]
            },
        )

    fake_redis = _FakeRedisCache()
    settings = _unit_settings(cache_ttl=604800)
    app = _build_test_app(settings=settings, mock_handler=_handler, redis_client=fake_redis)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        miss_resp = await client.post(
            "/api/v1/locations/autocomplete",
            json={"query": "Anaparthy", "limit": 8, "language_code": "en", "country_code": "in"},
        )
        # Normalized equivalent query hits Redis without contacting Geoapify again.
        hit_resp = await client.post(
            "/api/v1/locations/autocomplete",
            json={
                "query": "  anaparthy  ",
                "limit": 8,
                "language_code": "EN",
                "country_code": "IN",
            },
        )
        # Empty result list must not be cached in Redis.
        empty_resp = await client.post(
            "/api/v1/locations/autocomplete",
            json={"query": "NowherePlace"},
        )

    assert miss_resp.status_code == 200
    assert miss_resp.headers["X-Cache-Status"] == "computed"
    assert miss_resp.json()["cache_status"] == "computed"
    assert len(upstream_calls) == 2
    assert upstream_calls[0] == {
        "text": "Anaparthy",
        "type": "locality",
        "limit": "8",
        "lang": "en",
        "format": "json",
        "filter": "countrycode:in",
        "apiKey": "unit-test-geoapify-key",
    }

    assert hit_resp.status_code == 200
    assert hit_resp.headers["X-Cache-Status"] == "redis_hit"
    assert hit_resp.json()["cache_status"] == "redis_hit"
    assert hit_resp.json()["suggestions"] == miss_resp.json()["suggestions"]
    assert len(fake_redis.set_calls) == 1
    assert fake_redis.set_calls[0][1] == 604800

    assert empty_resp.status_code == 200
    assert empty_resp.json() == {"suggestions": [], "cache_status": "computed"}
    assert len(fake_redis.set_calls) == 1


@pytest.mark.asyncio
async def test_geoapify_dedup_coord_rounding_and_timezonefinder_fallback() -> None:
    def _handler(request: httpx.Request) -> httpx.Response:
        _ = request
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "place_id": "hyd_1",
                        "address_line1": "Hyderabad",
                        "address_line2": "Telangana, India",
                        "city": "Hyderabad",
                        "state": "Telangana",
                        "country": "India",
                        "formatted": "Hyderabad, Telangana, India",
                        "lat": 17.3850449,
                        "lon": 78.4866711,
                        "result_type": "city",
                        # Missing timezone forces offline TimezoneFinder resolution.
                    },
                    {
                        "place_id": "hyd_dup",
                        "address_line1": "Hyderabad",
                        "address_line2": "Telangana, India",
                        "city": "Hyderabad",
                        "state": "Telangana",
                        "country": "India",
                        "lat": 17.3850449,
                        "lon": 78.4866711,
                    },
                    {
                        # Missing place_id + invalid timezone tests UTC fallback on ocean stub.
                        "address_line1": "Mid-Atlantic Test",
                        "formatted": "Mid-Atlantic Test Point",
                        "lat": 0.0,
                        "lon": 0.0,
                        "timezone": {"name": "Invalid/Zone"},
                    },
                ]
            },
        )

    settings = _unit_settings()
    real_tf_app = _build_test_app(settings=settings, mock_handler=_handler)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=real_tf_app), base_url="http://testserver"
    ) as client:
        resp = await client.post(
            "/api/v1/locations/autocomplete",
            json={"query": "Hyderabad"},
        )
    assert resp.status_code == 200
    items = resp.json()["suggestions"]
    assert len(items) == 2
    assert items[0]["latitude"] == pytest.approx(17.385045)
    assert items[0]["longitude"] == pytest.approx(78.486671)
    assert items[0]["iana_timezone"] == "Asia/Kolkata"
    assert items[0]["timezone_fallback_warning"] is False
    assert items[1]["iana_timezone"] == "Etc/GMT"
    assert items[1]["timezone_fallback_warning"] is False
    assert len(items[1]["place_id"]) == 32

    stub_tf_app = _build_test_app(
        settings=settings,
        mock_handler=_handler,
        timezone_finder=_OceanMissingTimezoneFinder(),
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=stub_tf_app), base_url="http://testserver"
    ) as client:
        utc_resp = await client.post(
            "/api/v1/locations/autocomplete",
            json={"query": "Hyderabad"},
        )
    assert utc_resp.status_code == 200
    assert utc_resp.json()["suggestions"][1]["iana_timezone"] == "UTC"
    assert utc_resp.json()["suggestions"][1]["timezone_fallback_warning"] is True


@pytest.mark.asyncio
async def test_redis_outage_bypasses_cache_without_breaking_search() -> None:
    def _handler(request: httpx.Request) -> httpx.Response:
        _ = request
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "place_id": "vizag_1",
                        "address_line1": "Visakhapatnam",
                        "address_line2": "Andhra Pradesh, India",
                        "city": "Visakhapatnam",
                        "state": "Andhra Pradesh",
                        "country": "India",
                        "lat": 17.6868,
                        "lon": 83.2185,
                        "timezone": {"name": "Asia/Kolkata"},
                    }
                ]
            },
        )

    broken_redis = _FakeRedisCache(fail_ops=True)
    app = _build_test_app(
        settings=_unit_settings(),
        mock_handler=_handler,
        redis_client=broken_redis,
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        resp = await client.post(
            "/api/v1/locations/autocomplete",
            json={"query": "Visakhapatnam"},
        )

    assert resp.status_code == 200
    assert resp.headers["X-Cache-Status"] == "computed"
    assert resp.json()["suggestions"][0]["place_name"] == "Visakhapatnam, Andhra Pradesh, India"


@pytest.mark.asyncio
async def test_missing_api_key_returns_503_and_invalid_payload_returns_422() -> None:
    def _never_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected upstream call to {request.url}")

    unconfigured_app = _build_test_app(
        settings=_unit_settings(geoapify_api_key=None),
        mock_handler=_never_called,
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=unconfigured_app), base_url="http://testserver"
    ) as client:
        resp_503 = await client.post(
            "/api/v1/locations/autocomplete",
            json={"query": "Hyderabad"},
        )
        resp_422_short = await client.post(
            "/api/v1/locations/autocomplete",
            json={"query": "H"},
        )
        resp_422_country = await client.post(
            "/api/v1/locations/autocomplete",
            json={"query": "Hyderabad", "country_code": "IND"},
        )

    assert resp_503.status_code == 503
    assert resp_503.json()["error"]["code"] == "LOCATION_SEARCH_NOT_CONFIGURED"
    assert resp_422_short.status_code == 422
    assert resp_422_country.status_code == 422


@pytest.mark.asyncio
async def test_upstream_errors_and_apikey_redaction_in_responses_and_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_key = "geoapify-super-secret-unit-key-888"
    settings = _unit_settings(geoapify_api_key=secret_key)

    def _transport_err_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"Connection failed for {request.url}", request=request)

    def _timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(f"Timeout calling {request.url}", request=request)

    def _forbidden_handler(request: httpx.Request) -> httpx.Response:
        _ = request
        return httpx.Response(403, json={"message": f"Invalid key {secret_key}"})

    def _rate_limit_handler(request: httpx.Request) -> httpx.Response:
        _ = request
        return httpx.Response(429, json={"message": "Rate limit exceeded"})

    with caplog.at_level(logging.DEBUG):
        transport_app = _build_test_app(settings=settings, mock_handler=_transport_err_handler)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=transport_app), base_url="http://testserver"
        ) as client:
            resp_conn = await client.post(
                "/api/v1/locations/autocomplete",
                json={"query": "Hyderabad"},
            )
        assert resp_conn.status_code == 502
        assert resp_conn.json()["error"]["code"] == "LOCATION_UPSTREAM_ERROR"
        assert secret_key not in resp_conn.text

        timeout_app = _build_test_app(settings=settings, mock_handler=_timeout_handler)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=timeout_app), base_url="http://testserver"
        ) as client:
            resp_504 = await client.post(
                "/api/v1/locations/autocomplete",
                json={"query": "Hyderabad"},
            )
        assert resp_504.status_code == 504
        assert resp_504.json()["error"]["code"] == "LOCATION_UPSTREAM_TIMEOUT"
        assert secret_key not in resp_504.text

        forbidden_app = _build_test_app(settings=settings, mock_handler=_forbidden_handler)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=forbidden_app), base_url="http://testserver"
        ) as client:
            resp_403 = await client.post(
                "/api/v1/locations/autocomplete",
                json={"query": "Hyderabad"},
            )
        assert resp_403.status_code == 502
        assert resp_403.json()["error"]["code"] == "LOCATION_UPSTREAM_PERMISSION_DENIED"
        assert secret_key not in resp_403.text

        rl_app = _build_test_app(settings=settings, mock_handler=_rate_limit_handler)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=rl_app), base_url="http://testserver"
        ) as client:
            resp_429 = await client.post(
                "/api/v1/locations/autocomplete",
                json={"query": "Hyderabad"},
            )
        assert resp_429.status_code == 429
        assert resp_429.json()["error"]["code"] == "LOCATION_UPSTREAM_RATE_LIMIT"
        assert secret_key not in resp_429.text

    assert logging.getLogger("httpx").level >= logging.WARNING
    assert logging.getLogger("httpcore").level >= logging.WARNING
    assert secret_key not in caplog.text


@pytest.mark.asyncio
async def test_real_get_location_service_dependency_wires_geoapify_client_and_redis() -> None:
    def _handler(request: httpx.Request) -> httpx.Response:
        _ = request
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "place_id": "geo_real_di",
                        "address_line1": "Varanasi",
                        "address_line2": "Uttar Pradesh, India",
                        "city": "Varanasi",
                        "state": "Uttar Pradesh",
                        "country": "India",
                        "lat": 25.3176,
                        "lon": 82.9739,
                        "timezone": {"name": "Asia/Kolkata"},
                    }
                ]
            },
        )

    settings = _unit_settings()
    app = create_app(settings)
    user = _dummy_user()
    fake_redis = _FakeRedisCache()
    app.state.geoapify_http_client = httpx.AsyncClient(
        transport=httpx.MockTransport(_handler),
        follow_redirects=False,
    )
    app.state.timezone_finder = TimezoneFinder(in_memory=True)
    app.state.timezone_finder_lock = threading.Lock()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_redis_client] = lambda: fake_redis

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        first = await client.post(
            "/api/v1/locations/autocomplete",
            json={"query": "Varanasi"},
        )
        second = await client.post(
            "/api/v1/locations/autocomplete",
            json={"query": "varanasi"},
        )

    assert first.status_code == 200
    assert first.headers["X-Cache-Status"] == "computed"
    assert first.json()["suggestions"][0]["place_id"] == "geo_real_di"
    assert second.status_code == 200
    assert second.headers["X-Cache-Status"] == "redis_hit"
