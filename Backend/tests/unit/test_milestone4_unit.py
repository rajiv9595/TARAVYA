"""Comprehensive unit tests for Milestone 4 components without live Docker."""

from __future__ import annotations

import hashlib
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, datetime, time
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from arq import Retry
from pypdf import PdfReader
from sqlalchemy.ext.asyncio import AsyncSession
from src.api.schemas.charts import VedicChartRequest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.types import GeoLocation
from src.astro_engine.vedic.chart import compute_vedic_chart
from src.core.config import Settings
from src.core.exceptions import (
    ArtifactNotFoundError,
    CircuitBreakerOpenError,
    ExternalServiceError,
    ValidationDomainError,
    WebhookAuthError,
)
from src.core.security import compute_hmac_sha256_hex
from src.integrations.circuit_breaker import AsyncCircuitBreaker, CircuitState
from src.integrations.hmac_verify import verify_meta_signature
from src.integrations.whatsapp_client import WhatsAppClient
from src.main import create_app
from src.models.birth_profile import BirthProfile
from src.models.webhook_event import WebhookEvent
from src.services.pdf_service import VedicKundliPdfGenerator
from src.services.serializers import serialize_astro_payload
from src.services.storage import LocalArtifactStorage
from src.workers import tasks as worker_tasks

from tests.conftest import TEST_JWT_SECRET


@pytest.mark.unit
def test_verify_meta_signature_states() -> None:
    """Verify constant-time Meta X-Hub-Signature-256 checks and status codes."""
    secret = "super-secret-meta-key"
    raw_body = b'{"object":"whatsapp_business_account","entry":[]}'
    digest = compute_hmac_sha256_hex(secret.encode("utf-8"), raw_body)

    # Valid lowercase and uppercase hex signatures succeed
    verify_meta_signature(
        raw_body=raw_body,
        signature_header=f"sha256={digest}",
        app_secret=secret,
    )
    verify_meta_signature(
        raw_body=raw_body,
        signature_header=f"sha256={digest.upper()}",
        app_secret=secret,
    )

    # Unconfigured app secret -> 503
    with pytest.raises(WebhookAuthError) as exc_unconf:
        verify_meta_signature(
            raw_body=raw_body,
            signature_header=f"sha256={digest}",
            app_secret=None,
        )
    assert exc_unconf.value.status_code == 503

    # Missing header -> 401
    with pytest.raises(WebhookAuthError) as exc_missing:
        verify_meta_signature(raw_body=raw_body, signature_header=None, app_secret=secret)
    assert exc_missing.value.status_code == 401

    # Malformed header -> 401
    with pytest.raises(WebhookAuthError) as exc_bad_fmt:
        verify_meta_signature(raw_body=raw_body, signature_header="md5=abc", app_secret=secret)
    assert exc_bad_fmt.value.status_code == 401

    # Tampered body / digest mismatch -> 403
    with pytest.raises(WebhookAuthError) as exc_tampered:
        verify_meta_signature(
            raw_body=b'{"object":"tampered"}',
            signature_header=f"sha256={digest}",
            app_secret=secret,
        )
    assert exc_tampered.value.status_code == 403


@pytest.mark.unit
async def test_circuit_breaker_state_transitions_and_non_transient_isolation() -> None:
    """Verify CLOSED -> OPEN -> HALF_OPEN -> CLOSED and 4xx non-transient isolation."""
    now = 100.0
    breaker = AsyncCircuitBreaker(
        name="test_meta",
        failure_threshold=2,
        recovery_timeout_seconds=10.0,
        clock=lambda: now,
    )
    assert breaker.state == CircuitState.CLOSED

    async def _raise_4xx() -> None:
        raise ExternalServiceError("Bad recipient", status_code=502, is_transient=False)

    async def _raise_5xx() -> None:
        raise ExternalServiceError("Upstream 503", status_code=502, is_transient=True)

    async def _succeed() -> str:
        return "ok"

    # Non-transient 4xx must NOT increment failure count or open circuit
    for _ in range(5):
        with pytest.raises(ExternalServiceError):
            await breaker.call(_raise_4xx)
    assert breaker.state == CircuitState.CLOSED
    assert breaker.failure_count == 0

    # Two consecutive transient errors open the circuit
    with pytest.raises(ExternalServiceError):
        await breaker.call(_raise_5xx)
    assert breaker.state == CircuitState.CLOSED

    with pytest.raises(ExternalServiceError):
        await breaker.call(_raise_5xx)
    assert breaker.state.value == CircuitState.OPEN.value

    # Open circuit fails fast with 503 CircuitBreakerOpenError
    with pytest.raises(CircuitBreakerOpenError) as exc_open:
        await breaker.call(_succeed)
    assert exc_open.value.status_code == 503

    # Advancing clock transitions to HALF_OPEN; failed probe re-opens circuit
    now += 11.0
    assert breaker.state.value == CircuitState.HALF_OPEN.value
    with pytest.raises(ExternalServiceError):
        await breaker.call(_raise_5xx)
    assert breaker.state.value == CircuitState.OPEN.value

    # Advancing clock again; successful probe closes circuit and resets failures
    now += 11.0
    assert breaker.state.value == CircuitState.HALF_OPEN.value
    assert await breaker.call(_succeed) == "ok"
    assert breaker.state.value == CircuitState.CLOSED.value
    assert breaker.failure_count == 0


@pytest.mark.unit
async def test_whatsapp_client_retries_backoff_and_circuit_breaker_short_circuit() -> None:
    """Verify 429/503 retries, 4xx non-retry, and fast CircuitBreakerOpenError after threshold."""
    attempts = 0
    sleep_delays: list[float] = []

    async def _fake_sleep(seconds: float) -> None:
        sleep_delays.append(seconds)

    def _handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        assert request.url.path.endswith("/v21.0/123456/messages")
        assert request.headers["Authorization"] == "Bearer test-token"
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "0.5"}, json={"error": "rate"})
        if attempts == 2:
            return httpx.Response(503, json={"error": "unavailable"})
        return httpx.Response(200, json={"messages": [{"id": "wamid.unit.001"}]})

    settings = Settings(
        env="test",
        database_url="postgresql+asyncpg://taravya:pass@localhost:5434/taravya",
        redis_url="redis://localhost:6379/0",
        jwt_secret_key=TEST_JWT_SECRET,
        meta_access_token="test-token",
        meta_phone_number_id="123456",
        meta_retry_max_attempts=3,
        meta_circuit_failure_threshold=2,
        meta_circuit_recovery_timeout_seconds=30.0,
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as http_client:
        client = WhatsAppClient(
            settings=settings,
            http_client=http_client,
            sleep_fn=_fake_sleep,
        )
        res = await client.send_template_message(
            to_phone="+919999999999",
            template_name="kundli_ready",
            language_code="en",
        )
        assert res.message_id == "wamid.unit.001"
        assert attempts == 3
        assert sleep_delays == [0.5, 0.5]

        # Test persistent 503 trips circuit breaker after 2 outer failures without hammering HTTP
        failing_calls = 0

        def _always_503(_request: httpx.Request) -> httpx.Response:
            nonlocal failing_calls
            failing_calls += 1
            return httpx.Response(503, json={"error": "down"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(_always_503)) as fail_http:
            failing_client = WhatsAppClient(
                settings=settings,
                http_client=fail_http,
                sleep_fn=_fake_sleep,
            )
            for _ in range(2):
                with pytest.raises(ExternalServiceError):
                    await failing_client.send_template_message(
                        to_phone="+919999999999",
                        template_name="kundli_ready",
                    )
            calls_before_open = failing_calls
            assert failing_client.circuit_breaker.state == CircuitState.OPEN

            with pytest.raises(CircuitBreakerOpenError):
                await failing_client.send_template_message(
                    to_phone="+919999999999",
                    template_name="kundli_ready",
                )
            assert failing_calls == calls_before_open


@pytest.mark.unit
async def test_local_artifact_storage_and_traversal_guard(tmp_path: Path) -> None:
    """Verify atomic storage writes, SHA-256 metadata, missing 404, and traversal rejection."""
    storage = LocalArtifactStorage(tmp_path)
    payload = b"%PDF-1.7\nhello taravya\n%%EOF"
    stored = await storage.save_bytes(key="kundli/sample/report.pdf", data=payload)
    assert stored.size_bytes == len(payload)
    assert stored.sha256_hex == hashlib.sha256(payload).hexdigest()
    assert await storage.exists(key="kundli/sample/report.pdf") is True
    assert await storage.read_bytes(key="kundli/sample/report.pdf") == payload

    assert await storage.delete(key="kundli/sample/report.pdf") is True
    assert await storage.exists(key="kundli/sample/report.pdf") is False

    with pytest.raises(ArtifactNotFoundError):
        await storage.read_bytes(key="kundli/sample/report.pdf")

    for bad_key in ("../escape.pdf", "a/../../escape.pdf", ""):
        with pytest.raises(ValidationDomainError):
            await storage.save_bytes(key=bad_key, data=payload)


@pytest.mark.unit
def test_vedic_kundli_pdf_generator_renders_valid_pdf_with_unicode_safety(
    ephemeris_engine: EphemerisEngine,
) -> None:
    """Render a real Vedic chart into non-empty %PDF- bytes including Unicode sanitization."""
    profile_id = uuid4()
    config = VedicChartRequest(profile_id=profile_id, vimshottari_max_level=3).to_vedic_config()
    ctx = compute_vedic_chart(
        local_date=date(2005, 8, 17),
        local_time=time(0, 2, 0),
        location=GeoLocation(latitude=16.9341, longitude=81.9552),
        config=config,
        engine=ephemeris_engine,
        iana_timezone="Asia/Kolkata",
        vimshottari_max_level=3,
    )
    chart_payload = serialize_astro_payload(ctx)
    profile = BirthProfile(
        id=profile_id,
        user_id=None,
        name="Rajiv \u2014 Test \u2032\u015ar\u012b\u2032",
        birth_date=date(2005, 8, 17),
        birth_time=time(0, 2, 0),
        latitude=16.9341,
        longitude=81.9552,
        iana_timezone="Asia/Kolkata",
        dst_ambiguity_policy="raise",
        place_name="M\u00fcnchen \u2014 Bavaria\u2032s",
    )

    pdf_bytes = VedicKundliPdfGenerator().render(
        profile=profile,
        chart_payload=chart_payload,
        ayanamsa=ctx.config.ayanamsa.value,
        house_system=ctx.config.house_system.value,
        node_type=ctx.config.node_type.value,
        engine_version=ctx.engine_version,
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1500
    assert b"%%EOF" in pdf_bytes[-128:]
    reader = PdfReader(BytesIO(pdf_bytes))
    assert len(reader.pages) >= 50
    pages = [page.extract_text() for page in reader.pages]
    report_text = " ".join(" ".join(pages).split())
    assert profile.name in report_text
    for division in (1, 2, 3, 4, 7, 9, 10, 12, 16, 20, 24, 27, 30, 40, 45, 60):
        chart_page = next(p for p in pages if f"D{division} - divisional chart" in p)
        assert all(point in chart_page for point in ("Asc", "Sun", "Moon"[:3], "Ket"))
        assert "Same as D1" in chart_page
    for maha in chart_payload["vimshottari"]["mahadashas"]:
        for antara in maha["sub_periods"]:
            for pratyantara in antara["sub_periods"]:
                chain = "/".join(p["lord"][:3].title() for p in (maha, antara, pratyantara))
                times = [
                    datetime.fromisoformat(pratyantara[k]).strftime("%Y-%m-%d %H:%M:%S")
                    for k in ("start_utc", "end_utc")
                ]
                assert f"{chain} {' '.join(times)}" in report_text
    assert len(reader.outline) >= 50


@pytest.mark.unit
async def test_arq_dlq_routing_unit_retry_then_dead_letter(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify _run_with_dlq raises Retry(defer=...) < max_attempts and routes to DLQ at max."""
    events: list[tuple[str, dict[str, Any]]] = []

    class _FakeSession:
        async def commit(self) -> None:
            events.append(("commit", {}))

        async def rollback(self) -> None:
            events.append(("rollback", {}))

    @asynccontextmanager
    async def _fake_session_factory() -> AsyncIterator[_FakeSession]:
        yield _FakeSession()

    class _FakeJobRow:
        def __init__(self, max_attempts: int) -> None:
            self.max_attempts = max_attempts

    class _FakeJobRepository:
        def __init__(self, _session: AsyncSession) -> None:
            pass

        async def get_by_id(self, _job_id: Any) -> _FakeJobRow:
            return _FakeJobRow(max_attempts=3)

        async def mark_running(self, job_id: Any, *, attempts: int) -> None:
            events.append(("running", {"job_id": job_id, "attempts": attempts}))

        async def mark_failed(self, job_id: Any, *, error_message: str) -> None:
            events.append(("failed", {"job_id": job_id, "error_message": error_message}))

        async def mark_dead_lettered(
            self,
            *,
            job_id: Any,
            job_type: str,
            payload: dict[str, Any],
            error_type: str,
            error_message: str,
            tb_text: str,
        ) -> None:
            events.append(
                (
                    "dead_lettered",
                    {
                        "job_id": job_id,
                        "job_type": job_type,
                        "payload": payload,
                        "error_type": error_type,
                        "error_message": error_message,
                        "has_tb": "RuntimeError" in tb_text,
                    },
                )
            )

    monkeypatch.setattr(worker_tasks, "JobRepository", _FakeJobRepository)

    job_id = uuid4()
    settings = Settings(
        env="test",
        database_url="postgresql+asyncpg://taravya:pass@localhost:5434/taravya",
        redis_url="redis://localhost:6379/0",
        jwt_secret_key=TEST_JWT_SECRET,
        arq_max_tries=3,
        arq_retry_base_seconds=2.0,
    )

    async def _always_boom(_session: AsyncSession) -> dict[str, Any]:
        raise RuntimeError("transient compute boom")

    # Attempt 1 (< max_attempts=3): raises Retry with 2s backoff
    ctx_try1: dict[str, Any] = {
        "session_factory": _fake_session_factory,
        "settings": settings,
        "job_try": 1,
    }
    with pytest.raises(Retry) as retry_exc:
        await worker_tasks._run_with_dlq(
            ctx_try1,
            job_id=job_id,
            job_type="generate_kundli_pdf",
            payload={"sample": 1},
            correlation_id="corr-unit-1",
            work_fn=_always_boom,
        )
    assert retry_exc.value.defer_score is not None
    assert any(kind == "failed" for kind, _ in events)
    assert not any(kind == "dead_lettered" for kind, _ in events)

    # Attempt 3 (== max_attempts=3): transitions atomically to dead_lettered and re-raises
    events.clear()
    ctx_try3: dict[str, Any] = {
        "session_factory": _fake_session_factory,
        "settings": settings,
        "job_try": 3,
    }
    with pytest.raises(RuntimeError, match="transient compute boom"):
        await worker_tasks._run_with_dlq(
            ctx_try3,
            job_id=job_id,
            job_type="generate_kundli_pdf",
            payload={"sample": 1},
            correlation_id="corr-unit-3",
            work_fn=_always_boom,
        )
    dlq_events = [data for kind, data in events if kind == "dead_lettered"]
    assert len(dlq_events) == 1
    assert dlq_events[0]["error_type"] == "RuntimeError"
    assert dlq_events[0]["has_tb"] is True


@pytest.mark.unit
async def test_meta_webhook_endpoints_unit_with_fake_dependencies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Meta webhook GET handshake, POST HMAC checks, wamid and sha256 deduplication."""
    app_secret = "meta-unit-secret"
    verify_token = "verify-me-123"
    settings = Settings(
        env="test",
        database_url="postgresql+asyncpg://taravya:pass@localhost:5434/taravya",
        redis_url="redis://localhost:6379/0",
        jwt_secret_key=TEST_JWT_SECRET,
        meta_app_secret=app_secret,
        meta_verify_token=verify_token,
    )
    app = create_app(settings)
    app.state.settings = settings

    seen_events: dict[str, WebhookEvent] = {}
    enqueued_jobs: list[tuple[str, tuple[Any, ...]]] = []

    class _FakeDbSession:
        async def commit(self) -> None:
            return None

    class _FakeWebhookRepo:
        def __init__(self, _session: AsyncSession) -> None:
            pass

        async def record_if_new(
            self,
            *,
            provider: str,
            external_event_id: str,
            payload_hash: str,
            payload: dict[str, Any],
        ) -> tuple[WebhookEvent, bool]:
            key = f"{provider}:{external_event_id}"
            if key in seen_events:
                return seen_events[key], False
            row = WebhookEvent(
                id=uuid4(),
                provider=provider,
                external_event_id=external_event_id,
                payload_hash=payload_hash,
                status="received",
                payload=payload,
            )
            seen_events[key] = row
            return row, True

    class _FakeArqPool:
        async def enqueue_job(self, name: str, *args: Any, **_kwargs: Any) -> None:
            enqueued_jobs.append((name, args))

    from src.api import dependencies as api_deps
    from src.api.v1 import webhooks as webhooks_mod

    async def _fake_session_dep() -> AsyncIterator[_FakeDbSession]:
        yield _FakeDbSession()

    monkeypatch.setattr(webhooks_mod, "WebhookEventRepository", _FakeWebhookRepo)
    app.dependency_overrides[api_deps.get_db_session] = _fake_session_dep
    app.state.arq_pool = _FakeArqPool()

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        # 1. Verification handshake
        good_get = await client.get(
            "/api/v1/webhooks/meta",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": verify_token,
                "hub.challenge": "987654321",
            },
        )
        assert good_get.status_code == 200
        assert good_get.text == "987654321"

        bad_get = await client.get(
            "/api/v1/webhooks/meta",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "wrong",
                "hub.challenge": "987654321",
            },
        )
        assert bad_get.status_code == 403

        # 2. Missing and invalid HMAC signatures
        msg_payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "waba-1",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {"messages": [{"id": "wamid.unit.dup.1"}]},
                        }
                    ],
                }
            ],
        }
        raw_msg = json.dumps(msg_payload).encode("utf-8")
        no_sig = await client.post("/api/v1/webhooks/meta", content=raw_msg)
        assert no_sig.status_code == 401

        bad_sig = await client.post(
            "/api/v1/webhooks/meta",
            content=raw_msg,
            headers={"X-Hub-Signature-256": f"sha256={'0' * 64}"},
        )
        assert bad_sig.status_code == 403

        # 3. Signed delivery + duplicate replay with wamid extraction
        valid_sig = f"sha256={compute_hmac_sha256_hex(app_secret.encode('utf-8'), raw_msg)}"
        ok1 = await client.post(
            "/api/v1/webhooks/meta",
            content=raw_msg,
            headers={"X-Hub-Signature-256": valid_sig},
        )
        assert ok1.status_code == 200
        body1 = ok1.json()
        assert body1["received_count"] == 1
        assert body1["duplicate_count"] == 0
        assert body1["enqueued_count"] == 1
        assert body1["event_ids"] == ["wamid.unit.dup.1"]

        ok2 = await client.post(
            "/api/v1/webhooks/meta",
            content=raw_msg,
            headers={"X-Hub-Signature-256": valid_sig},
        )
        assert ok2.status_code == 200
        body2 = ok2.json()
        assert body2["duplicate_count"] == 1
        assert body2["enqueued_count"] == 0

        # 4. Signed account-level webhook without wamid falls back to sha256:<hash>
        acct_raw = b'{"object":"whatsapp_business_account","entry":[{"id":"acct-only"}]}'
        acct_sig = f"sha256={compute_hmac_sha256_hex(app_secret.encode('utf-8'), acct_raw)}"
        acct_ok = await client.post(
            "/api/v1/webhooks/meta",
            content=acct_raw,
            headers={"X-Hub-Signature-256": acct_sig},
        )
        assert acct_ok.status_code == 200
        expected_fallback = f"sha256:{hashlib.sha256(acct_raw).hexdigest()}"
        assert acct_ok.json()["event_ids"] == [expected_fallback]
        assert len(enqueued_jobs) == 2
        assert enqueued_jobs[0][0] == "process_meta_webhook_task"
