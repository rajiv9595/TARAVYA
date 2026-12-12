"""Live Docker PostgreSQL 16 + Redis 7 integration tests for Milestone 4."""

from __future__ import annotations

import asyncio
import hashlib
import json
import signal
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from arq import Retry, create_pool
from arq.worker import create_worker
from sqlalchemy import delete, func, select, text
from src.core.config import Settings
from src.core.database import create_async_db_engine, create_session_factory
from src.core.redis import close_redis_client, create_redis_client
from src.core.security import compute_hmac_sha256_hex
from src.main import create_app
from src.models.background_job import BackgroundJob
from src.models.birth_profile import BirthProfile
from src.models.dead_letter_job import DeadLetterJob
from src.models.idempotency import IdempotencyKey
from src.models.webhook_event import WebhookEvent
from src.repositories.job_repo import JobRepository
from src.services.storage import LocalArtifactStorage
from src.workers.settings import (
    ARQ_HEARTBEAT_KEY,
    ARQ_HEARTBEAT_PREFIX,
    ARQ_QUEUE_NAME,
    build_arq_redis_settings,
)
from src.workers.tasks import (
    _run_with_dlq,
    generate_kundli_pdf_task,
    process_meta_webhook_task,
    purge_expired_idempotency_keys_cron,
)
from src.workers.worker import WorkerSettings
from src.workers.worker import shutdown as worker_shutdown
from src.workers.worker import startup as worker_startup

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _upgrade_to_head(database_url: str) -> None:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")


@pytest.fixture
async def live_m4_client(
    integration_settings: Settings,
    ephe_dir: Path,
    tmp_path: Path,
) -> AsyncIterator[tuple[httpx.AsyncClient, Settings]]:
    """Provide ASGI client with Milestone 4 storage + Meta webhook secrets against live Docker."""
    await asyncio.to_thread(_upgrade_to_head, integration_settings.database_url)
    runtime_settings = integration_settings.model_copy(
        update={
            "ephe_dir": ephe_dir,
            "artifacts_dir": tmp_path / "artifacts",
            "meta_app_secret": "taravya-intg-meta-secret",
            "meta_verify_token": "taravya-intg-verify-token",
            "rate_limit_enabled": False,
            "log_json": False,
        }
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
                "email": f"m4-{uuid4().hex}@taravya.test",
                "password": "TaravyaM4Password1!",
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
async def test_kundli_report_idempotency_worker_and_pdf_download_e2e(
    live_m4_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """E2E: POST /reports/kundli -> replay/409 -> ARQ task -> GET job -> PDF stream download."""
    client, settings = live_m4_client
    idem_key = f"m4-kundli-{uuid4().hex}"
    profile_id: UUID | None = None
    job_id: UUID | None = None

    try:
        prof_resp = await client.post(
            "/api/v1/profiles",
            json={
                "name": "M4 Integration Kundli",
                "birth_date": "2005-08-17",
                "birth_time": "00:02:00",
                "latitude": 16.9341,
                "longitude": 81.9552,
                "iana_timezone": "Asia/Kolkata",
                "dst_ambiguity_policy": "raise",
                "place_name": "Anaparthy, Andhra Pradesh",
            },
        )
        assert prof_resp.status_code == 201
        profile_id = UUID(prof_resp.json()["id"])

        report_payload = {
            "profile_id": str(profile_id),
            "vimshottari_max_level": 2,
        }
        enqueue1 = await client.post(
            "/api/v1/reports/kundli",
            json=report_payload,
            headers={"Idempotency-Key": idem_key, "X-Request-ID": "m4-corr-1"},
        )
        assert enqueue1.status_code == 202
        enqueue1_body = enqueue1.json()
        assert enqueue1_body["status"] == "queued"
        assert enqueue1_body["job_type"] == "generate_kundli_pdf"
        job_id = UUID(enqueue1_body["id"])

        # Same Idempotency-Key + same payload -> 202 replay with identical job id
        enqueue2 = await client.post(
            "/api/v1/reports/kundli",
            json=report_payload,
            headers={"Idempotency-Key": idem_key},
        )
        assert enqueue2.status_code == 202
        assert enqueue2.headers.get("X-Idempotency-Replayed") == "true"
        assert enqueue2.json()["id"] == str(job_id)

        # Same Idempotency-Key + mutated payload -> 409 Conflict
        conflict = await client.post(
            "/api/v1/reports/kundli",
            json={**report_payload, "vimshottari_max_level": 3},
            headers={"Idempotency-Key": idem_key},
        )
        assert conflict.status_code == 409

        # Downloading before worker executes -> 409 Conflict
        early_dl = await client.get(f"/api/v1/reports/{job_id}/download")
        assert early_dl.status_code == 409

        saved_authorization = client.headers.pop("Authorization", None)
        missing_token = await client.get(f"/api/v1/reports/{job_id}/download")
        assert missing_token.status_code == 401
        client.headers["Authorization"] = "Bearer invalid-token"
        invalid_token = await client.get(f"/api/v1/reports/{job_id}/download")
        assert invalid_token.status_code == 401
        if saved_authorization is not None:
            client.headers["Authorization"] = saved_authorization

        # Execute real ARQ worker task against live Postgres + Redis + Swiss Ephemeris + artifacts
        ctx: dict[str, Any] = {"job_try": 1}
        await worker_startup(ctx, settings=settings)
        try:
            task_meta = await generate_kundli_pdf_task(
                ctx,
                str(job_id),
                str(profile_id),
                {"vimshottari_max_level": 2},
                "m4-corr-1",
            )
        finally:
            await worker_shutdown(ctx)

        assert task_meta["content_type"] == "application/pdf"
        assert task_meta["size_bytes"] > 1500

        # Poll job status -> completed
        status_resp = await client.get(f"/api/v1/jobs/{job_id}")
        assert status_resp.status_code == 200
        status_body = status_resp.json()
        assert status_body["status"] == "completed"
        assert status_body["download_url"] == f"/api/v1/reports/{job_id}/download"
        assert status_body["result_metadata"]["sha256_hex"] == task_meta["sha256_hex"]

        # Stream finished Kundli PDF
        dl_resp = await client.get(f"/api/v1/reports/{job_id}/download")
        assert dl_resp.status_code == 200
        assert dl_resp.headers["content-type"] == "application/pdf"
        assert f"taravya-kundli-{job_id}.pdf" in dl_resp.headers["content-disposition"]
        assert dl_resp.content.startswith(b"%PDF-")
        assert dl_resp.headers["x-artifact-sha256"] == task_meta["sha256_hex"]

        missing_engine = create_async_db_engine(settings)
        missing_factory = create_session_factory(missing_engine)
        try:
            async with missing_factory() as missing_session:
                missing_job = await missing_session.get(BackgroundJob, job_id)
                assert missing_job is not None
                missing_job.result_metadata = {
                    **(missing_job.result_metadata or {}),
                    "storage_key": "kundli/missing/missing.pdf",
                }
                await missing_session.commit()
            missing_dl = await client.get(f"/api/v1/reports/{job_id}/download")
            assert missing_dl.status_code == 404
            assert missing_dl.json()["error"]["code"] == "ARTIFACT_NOT_FOUND"
            async with missing_factory() as restore_session:
                restore_job = await restore_session.get(BackgroundJob, job_id)
                assert restore_job is not None
                restore_job.result_metadata = task_meta
                await restore_session.commit()
        finally:
            await missing_engine.dispose()

        # Verify persisted local filesystem artifact matches downloaded payload
        storage = LocalArtifactStorage(settings.artifacts_dir)
        disk_bytes = await storage.read_bytes(key=task_meta["storage_key"])
        assert disk_bytes == dl_resp.content
    finally:
        engine = create_async_db_engine(settings)
        session_factory = create_session_factory(engine)
        redis = create_redis_client(settings)
        try:
            async with session_factory() as cleanup:
                if job_id is not None:
                    await cleanup.execute(delete(BackgroundJob).where(BackgroundJob.id == job_id))
                if profile_id is not None:
                    await cleanup.execute(delete(BirthProfile).where(BirthProfile.id == profile_id))
                await cleanup.execute(
                    delete(IdempotencyKey).where(IdempotencyKey.idempotency_key == idem_key)
                )
                await cleanup.commit()
            if job_id is not None:
                await redis.delete(f"arq:job:{job_id}")
        finally:
            await close_redis_client(redis)
            await engine.dispose()


@pytest.mark.integration
async def test_dlq_routing_after_max_attempts_against_real_postgres(
    integration_settings: Settings,
    ephe_dir: Path,
    tmp_path: Path,
) -> None:
    """Verify transactional failure tracking -> Retry -> DeadLetterJob persistence in Postgres."""
    await asyncio.to_thread(_upgrade_to_head, integration_settings.database_url)
    runtime_settings = integration_settings.model_copy(
        update={
            "ephe_dir": ephe_dir,
            "artifacts_dir": tmp_path / "dlq_artifacts",
            "arq_max_tries": 2,
            "arq_retry_base_seconds": 1.0,
            "log_json": False,
        }
    )

    engine = create_async_db_engine(runtime_settings)
    session_factory = create_session_factory(engine)
    job_id = uuid4()

    try:
        async with session_factory() as setup_session:
            repo = JobRepository(setup_session)
            await repo.create(
                job_id=job_id,
                job_type="generate_kundli_pdf",
                profile_id=None,
                correlation_id="m4-dlq-corr",
                max_attempts=2,
            )
            await setup_session.commit()

        ctx: dict[str, Any] = {}
        await worker_startup(ctx, settings=runtime_settings)
        try:

            async def _explode(_session: Any) -> dict[str, Any]:
                raise RuntimeError("synthetic worker failure")

            ctx["job_try"] = 1
            with pytest.raises(Retry):
                await _run_with_dlq(
                    ctx,
                    job_id=job_id,
                    job_type="generate_kundli_pdf",
                    payload={"profile_id": "missing"},
                    correlation_id="m4-dlq-corr",
                    work_fn=_explode,
                )

            async with session_factory() as check1:
                job_after_try1 = await JobRepository(check1).get_by_id(job_id)
                assert job_after_try1 is not None
                assert job_after_try1.status == "failed"
                assert job_after_try1.attempts == 1

            ctx["job_try"] = 2
            with pytest.raises(RuntimeError, match="synthetic worker failure"):
                await _run_with_dlq(
                    ctx,
                    job_id=job_id,
                    job_type="generate_kundli_pdf",
                    payload={"profile_id": "missing"},
                    correlation_id="m4-dlq-corr",
                    work_fn=_explode,
                )

            async with session_factory() as check2:
                job_repo = JobRepository(check2)
                final_job = await job_repo.get_by_id(job_id, include_dead_letter=True)
                assert final_job is not None
                assert final_job.status == "dead_lettered"
                assert final_job.attempts == 2
                assert final_job.dead_letter_entry is not None
                assert final_job.dead_letter_entry.error_type == "RuntimeError"
                assert "synthetic worker failure" in final_job.dead_letter_entry.error_message
                assert "RuntimeError" in final_job.dead_letter_entry.traceback
        finally:
            await worker_shutdown(ctx)
    finally:
        async with session_factory() as cleanup:
            await cleanup.execute(delete(DeadLetterJob).where(DeadLetterJob.job_id == job_id))
            await cleanup.execute(delete(BackgroundJob).where(BackgroundJob.id == job_id))
            await cleanup.commit()
        await engine.dispose()


@pytest.mark.integration
async def test_real_arq_worker_consumes_enqueued_webhook_job(
    integration_settings: Settings,
    ephe_dir: Path,
    tmp_path: Path,
) -> None:
    """Enqueue through Redis and prove a real ARQ WorkerSettings worker consumes and completes it."""
    await asyncio.to_thread(_upgrade_to_head, integration_settings.database_url)
    runtime_settings = integration_settings.model_copy(
        update={
            "ephe_dir": ephe_dir,
            "artifacts_dir": tmp_path / "worker_e2e",
            "log_json": False,
        }
    )

    engine = create_async_db_engine(runtime_settings)
    session_factory = create_session_factory(engine)
    event_id = uuid4()

    try:
        async with session_factory() as session:
            session.add(
                WebhookEvent(
                    id=event_id,
                    provider="meta",
                    external_event_id=f"worker-e2e-{uuid4().hex}",
                    payload_hash="a" * 64,
                    status="received",
                    payload={"object": "page"},
                )
            )
            await session.commit()

        pool = await create_pool(
            build_arq_redis_settings(runtime_settings.redis_url),
            default_queue_name=ARQ_QUEUE_NAME,
        )
        worker = create_worker(
            cast(Any, WorkerSettings),
            redis_pool=pool,
            burst=True,
            handle_signals=False,
            max_jobs=1,
            ctx={"settings": runtime_settings},
        )

        try:
            job = await pool.enqueue_job(
                "process_meta_webhook_task",
                [str(event_id)],
                "worker-e2e-correlation",
            )
            assert job is not None
            await worker.async_run()
            result = await job.result(timeout=10)
            assert result == {"processed_count": 1}
            await pool.set(
                f"{ARQ_HEARTBEAT_PREFIX}worker-other",
                "healthy",
                ex=120,
            )
        finally:
            if not hasattr(signal, "SIGUSR1"):
                signal_name = "SIGUSR1"
                setattr(signal, signal_name, signal.SIGTERM)
            await worker.close()
            await pool.aclose()

        heartbeat_redis = create_redis_client(runtime_settings)
        try:
            assert await heartbeat_redis.get(ARQ_HEARTBEAT_KEY) is None
            assert await heartbeat_redis.get(f"{ARQ_HEARTBEAT_PREFIX}worker-other") == "healthy"
        finally:
            await heartbeat_redis.delete(f"{ARQ_HEARTBEAT_PREFIX}worker-other")
            await close_redis_client(heartbeat_redis)

        async with session_factory() as verify_session:
            row = await verify_session.get(WebhookEvent, event_id)
            assert row is not None
            assert row.status == "processed"
            assert row.processed_at is not None
    finally:
        async with session_factory() as cleanup:
            await cleanup.execute(delete(WebhookEvent).where(WebhookEvent.id == event_id))
            await cleanup.commit()
        await engine.dispose()


@pytest.mark.integration
async def test_meta_webhook_challenge_hmac_deduplication_and_worker_e2e(
    live_m4_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """E2E: Meta GET handshake, HMAC verify, wamid & SHA-256 deduplication, and ARQ processing."""
    client, settings = live_m4_client
    secret = settings.meta_app_secret or ""
    wamid = f"wamid.m4intg.{uuid4().hex}"
    acct_nonce = uuid4().hex

    msg_body = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "waba-intg",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {"messages": [{"id": wamid}]},
                        }
                    ],
                }
            ],
        }
    ).encode("utf-8")
    acct_body = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [{"id": f"acct-{acct_nonce}", "changes": [{"field": "account_alerts"}]}],
        }
    ).encode("utf-8")
    acct_ext_id = f"sha256:{hashlib.sha256(acct_body).hexdigest()}"

    try:
        handshake = await client.get(
            "/api/v1/webhooks/meta",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": settings.meta_verify_token,
                "hub.challenge": "424242",
            },
        )
        assert handshake.status_code == 200
        assert handshake.text == "424242"

        bad_sig = await client.post(
            "/api/v1/webhooks/meta",
            content=msg_body,
            headers={"X-Hub-Signature-256": f"sha256={'a' * 64}"},
        )
        assert bad_sig.status_code == 403

        sig_msg = f"sha256={compute_hmac_sha256_hex(secret.encode('utf-8'), msg_body)}"
        first_post = await client.post(
            "/api/v1/webhooks/meta",
            content=msg_body,
            headers={"X-Hub-Signature-256": sig_msg},
        )
        assert first_post.status_code == 200
        assert first_post.json()["duplicate_count"] == 0
        assert first_post.json()["enqueued_count"] == 1
        assert first_post.json()["event_ids"] == [wamid]

        # Duplicate webhook replay must NOT create another DB row or enqueue duplicate task
        second_post = await client.post(
            "/api/v1/webhooks/meta",
            content=msg_body,
            headers={"X-Hub-Signature-256": sig_msg},
        )
        assert second_post.status_code == 200
        assert second_post.json()["duplicate_count"] == 1
        assert second_post.json()["enqueued_count"] == 0

        # Non-message account webhook uses deterministic sha256 fallback and deduplicates cleanly
        sig_acct = f"sha256={compute_hmac_sha256_hex(secret.encode('utf-8'), acct_body)}"
        acct_post1 = await client.post(
            "/api/v1/webhooks/meta",
            content=acct_body,
            headers={"X-Hub-Signature-256": sig_acct},
        )
        assert acct_post1.status_code == 200
        assert acct_post1.json()["event_ids"] == [acct_ext_id]

        acct_post2 = await client.post(
            "/api/v1/webhooks/meta",
            content=acct_body,
            headers={"X-Hub-Signature-256": sig_acct},
        )
        assert acct_post2.status_code == 200
        assert acct_post2.json()["duplicate_count"] == 1

        # Verify single DB row for wamid and process it through process_meta_webhook_task
        engine = create_async_db_engine(settings)
        session_factory = create_session_factory(engine)
        try:
            async with session_factory() as check_session:
                count_res = await check_session.execute(
                    select(func.count(WebhookEvent.id)).where(
                        WebhookEvent.external_event_id == wamid
                    )
                )
                assert int(count_res.scalar_one()) == 1

                row_res = await check_session.execute(
                    select(WebhookEvent).where(WebhookEvent.external_event_id == wamid)
                )
                event_row = row_res.scalar_one()

            ctx: dict[str, Any] = {}
            await worker_startup(ctx, settings=settings)
            try:
                proc_res = await process_meta_webhook_task(
                    ctx,
                    [str(event_row.id)],
                    "m4-webhook-corr",
                )
                assert proc_res["processed_count"] == 1
            finally:
                await worker_shutdown(ctx)

            async with session_factory() as after_session:
                done_res = await after_session.execute(
                    select(WebhookEvent).where(WebhookEvent.id == event_row.id)
                )
                done_row = done_res.scalar_one()
                assert done_row.status == "processed"
                assert done_row.processed_at is not None
        finally:
            await engine.dispose()
    finally:
        engine = create_async_db_engine(settings)
        session_factory = create_session_factory(engine)
        try:
            async with session_factory() as cleanup:
                await cleanup.execute(
                    delete(WebhookEvent).where(
                        WebhookEvent.external_event_id.in_([wamid, acct_ext_id])
                    )
                )
                await cleanup.commit()
        finally:
            await engine.dispose()


@pytest.mark.integration
async def test_purge_expired_idempotency_keys_cron_integration(
    integration_settings: Settings,
    ephe_dir: Path,
    tmp_path: Path,
) -> None:
    """Verify scheduled cron task purges expired idempotency_keys without deleting live keys."""
    await asyncio.to_thread(_upgrade_to_head, integration_settings.database_url)
    runtime_settings = integration_settings.model_copy(
        update={
            "ephe_dir": ephe_dir,
            "artifacts_dir": tmp_path / "cron_artifacts",
            "idempotency_cleanup_batch_size": 100,
            "log_json": False,
        }
    )

    engine = create_async_db_engine(runtime_settings)
    session_factory = create_session_factory(engine)
    expired_key = f"expired-{uuid4().hex}"
    active_key = f"active-{uuid4().hex}"
    now = datetime.now(UTC)

    try:
        async with session_factory() as session:
            session.add_all(
                [
                    IdempotencyKey(
                        idempotency_key=expired_key,
                        endpoint="POST:/api/v1/reports/kundli",
                        request_hash="a" * 64,
                        status="completed",
                        response_status_code=202,
                        response_body={"ok": True},
                        expires_at=now - timedelta(hours=1),
                    ),
                    IdempotencyKey(
                        idempotency_key=active_key,
                        endpoint="POST:/api/v1/reports/kundli",
                        request_hash="b" * 64,
                        status="completed",
                        response_status_code=202,
                        response_body={"ok": True},
                        expires_at=now + timedelta(hours=24),
                    ),
                ]
            )
            await session.commit()

        ctx: dict[str, Any] = {}
        await worker_startup(ctx, settings=runtime_settings)
        try:
            cron_res = await purge_expired_idempotency_keys_cron(ctx)
            assert cron_res["deleted_count"] >= 1
        finally:
            await worker_shutdown(ctx)

        async with session_factory() as verify_session:
            rem_exp = await verify_session.execute(
                select(IdempotencyKey).where(IdempotencyKey.idempotency_key == expired_key)
            )
            assert rem_exp.scalar_one_or_none() is None

            rem_act = await verify_session.execute(
                select(IdempotencyKey).where(IdempotencyKey.idempotency_key == active_key)
            )
            assert rem_act.scalar_one_or_none() is not None
    finally:
        async with session_factory() as cleanup:
            await cleanup.execute(
                delete(IdempotencyKey).where(
                    IdempotencyKey.idempotency_key.in_([expired_key, active_key])
                )
            )
            await cleanup.commit()
        await engine.dispose()
