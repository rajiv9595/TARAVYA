"""Unit coverage for ARQ Redis/TLS and worker registration settings."""

from __future__ import annotations

import pytest
from src.workers.settings import (
    ARQ_HEARTBEAT_KEY,
    ARQ_HEARTBEAT_PREFIX,
    ARQ_HEARTBEAT_TTL_SECONDS,
    ARQ_QUEUE_NAME,
    default_worker_redis_settings,
)
from src.workers.worker import WorkerSettings


@pytest.mark.unit
def test_standard_render_redis_url_builds_tls_arq_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TARAVYA_REDIS_URL", raising=False)
    monkeypatch.setenv(
        "REDIS_URL",
        "rediss://worker-user:worker-pass@redis.example:6380/4",
    )

    settings = default_worker_redis_settings()

    assert settings.host == "redis.example"
    assert settings.port == 6380
    assert settings.database == 4
    assert settings.ssl is True


@pytest.mark.unit
def test_arq_worker_registers_all_tasks_cron_jobs_and_queue_name() -> None:
    function_names = {
        getattr(function, "name", getattr(function, "__name__", None))
        for function in WorkerSettings.functions
    }

    assert WorkerSettings.queue_name == ARQ_QUEUE_NAME == "arq:queue"
    assert {
        "generate_kundli_pdf_task",
        "ingest_knowledge_source_task",
        "process_meta_webhook_task",
    }.issubset(function_names)
    assert len(WorkerSettings.cron_jobs) == 3


@pytest.mark.unit
def test_worker_heartbeat_is_per_instance_120s_and_refreshes_at_30s() -> None:
    assert ARQ_HEARTBEAT_TTL_SECONDS == 120
    assert ARQ_HEARTBEAT_KEY.startswith(ARQ_HEARTBEAT_PREFIX)

    heartbeat_cron = next(
        cron_job
        for cron_job in WorkerSettings.cron_jobs
        if "worker_heartbeat_cron" in cron_job.name
    )
    assert heartbeat_cron.run_at_startup is True
    assert heartbeat_cron.second == {0, 30}
    assert heartbeat_cron.unique is False
