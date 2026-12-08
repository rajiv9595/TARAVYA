"""Unit tests for ``/api/v1/dev/*`` RBAC, endpoints, ingestion queueing, and CORS PATCH."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fpdf import FPDF
from pypdf import PdfWriter
from src.api.dependencies import (
    get_app_settings,
    get_arq_pool,
    get_current_user,
    get_db_session,
)
from src.core.config import Settings
from src.main import create_app
from src.models.ai_knowledge import AstrologicalRule, IngestionJob
from src.models.background_job import BackgroundJob
from src.models.user import User
from src.repositories.job_repo import JobRepository
from src.repositories.rag_repo import (
    AstrologicalRuleRepository,
    DenseRuleCandidate,
    IngestionJobRepository,
    SparseRuleCandidate,
)

from tests.conftest import TEST_JWT_SECRET


def _dev_settings(*, dev_emails: list[str] | None = None) -> Settings:
    return Settings(
        _env_file=None,
        env="test",
        database_url="postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/taravya_test",
        redis_url="redis://127.0.0.1:6379/1",
        jwt_secret_key=TEST_JWT_SECRET,
        rate_limit_enabled=False,
        dev_emails=dev_emails or [],
    )


def _make_user(*, role: str, email: str) -> User:
    return User(
        id=uuid.UUID("44444444-4444-4444-4444-444444444444"),
        email=email,
        role=role,
        is_active=True,
    )


def _sample_pdf_bytes() -> bytes:
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    pdf.multi_cell(
        w=0,
        h=8,
        text="1. Dharma Karmadhipati Yoga arises from 9th and 10th lords joining.\n",
    )
    return bytes(pdf.output())


class _FakeSession:
    def __init__(self) -> None:
        self.commits = 0

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        self.commits += 1


class _FakeArqPool:
    def __init__(self) -> None:
        self.enqueued: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    async def enqueue_job(self, function: str, *args: Any, **kwargs: Any) -> Any:
        self.enqueued.append((function, args, kwargs))
        return object()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_dev_rbac_enforcement_roles_and_allowlist() -> None:
    """Only developer role or allowlisted email may enter /api/v1/dev/* (403 otherwise)."""
    settings = _dev_settings(dev_emails=["Curator@Taravya.Local"])
    app = create_app(settings)

    async def _fake_db() -> AsyncIterator[Any]:
        yield _FakeSession()

    app.dependency_overrides[get_app_settings] = lambda: settings
    app.dependency_overrides[get_db_session] = _fake_db

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Unauthenticated fails with 401
        unauth = await client.get("/api/v1/dev/access")
        assert unauth.status_code == 401

        # Regular user -> 403 FORBIDDEN across all /dev endpoints
        app.dependency_overrides[get_current_user] = lambda: _make_user(
            role="user", email="regular@taravya.local"
        )
        for method, path, body in (
            ("GET", "/api/v1/dev/access", None),
            ("GET", "/api/v1/dev/rules", None),
            ("POST", "/api/v1/dev/rag/search", {"query": "Gaja Kesari"}),
        ):
            res = await client.request(method, path, json=body)
            assert res.status_code == 403
            assert res.json()["error"]["code"] == "FORBIDDEN"

        # Non-allowlisted admin -> 403 FORBIDDEN (strict developer isolation)
        app.dependency_overrides[get_current_user] = lambda: _make_user(
            role="admin", email="ops-admin@taravya.local"
        )
        admin_res = await client.get("/api/v1/dev/access")
        assert admin_res.status_code == 403

        # User with role="developer" -> 200 developer_role
        app.dependency_overrides[get_current_user] = lambda: _make_user(
            role="developer", email="dev@taravya.local"
        )
        dev_res = await client.get("/api/v1/dev/access")
        assert dev_res.status_code == 200
        assert dev_res.json()["authorized"] is True
        assert dev_res.json()["auth_reason"] == "developer_role"

        # Case-insensitive email allowlist -> 200 allowlisted_email
        app.dependency_overrides[get_current_user] = lambda: _make_user(
            role="user", email="curator@taravya.local"
        )
        allow_res = await client.get("/api/v1/dev/access")
        assert allow_res.status_code == 200
        assert allow_res.json()["authorized"] is True
        assert allow_res.json()["auth_reason"] == "allowlisted_email"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_dev_gateway_rules_ingestion_and_rag_endpoints(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise rules CRUD, approval vector indexing, text/PDF ingestion, and Hybrid RAG search."""
    settings = _dev_settings(dev_emails=["dev@taravya.local"])
    app = create_app(settings)
    fake_db = _FakeSession()
    fake_arq = _FakeArqPool()

    rules_store: dict[uuid.UUID, AstrologicalRule] = {}
    jobs_store: dict[uuid.UUID, IngestionJob] = {}
    bg_store: dict[uuid.UUID, BackgroundJob] = {}

    async def _create_bg_job(_self: Any, **kwargs: Any) -> BackgroundJob:
        job = BackgroundJob(
            id=kwargs.get("job_id") or uuid.uuid4(),
            job_type=kwargs["job_type"],
            status="queued",
            user_id=kwargs.get("user_id"),
            correlation_id=kwargs.get("correlation_id"),
            idempotency_key=kwargs.get("idempotency_key"),
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        bg_store[job.id] = job
        return job

    async def _get_rule(_self: Any, rule_id: uuid.UUID) -> AstrologicalRule | None:
        return rules_store.get(rule_id)

    async def _get_rule_by_code(_self: Any, rule_code: str) -> AstrologicalRule | None:
        return next((r for r in rules_store.values() if r.rule_code == rule_code), None)

    async def _get_many_rules(
        _self: Any, ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, AstrologicalRule]:
        return {rid: rules_store[rid] for rid in ids if rid in rules_store}

    async def _create_rule(_self: Any, **kwargs: Any) -> AstrologicalRule:
        now = datetime.now(UTC)
        row = AstrologicalRule(
            id=uuid.uuid4(),
            rule_code=kwargs["rule_code"],
            system=kwargs["system"],
            domain=kwargs["domain"],
            title=kwargs["title"],
            condition_json=kwargs["condition_json"],
            effect_text=kwargs["effect_text"],
            source_book=kwargs["source_book"],
            source_reference=kwargs["source_reference"],
            confidence=kwargs["confidence"],
            status=kwargs["status"],
            ingestion_job_id=kwargs.get("ingestion_job_id"),
            embedding=kwargs.get("embedding"),
            embedding_model=kwargs.get("embedding_model"),
            approved_by_user_id=kwargs.get("approved_by_user_id"),
            approved_at=kwargs.get("approved_at"),
            created_at=now,
            updated_at=now,
        )
        rules_store[row.id] = row
        return row

    async def _save_rule(_self: Any, rule: AstrologicalRule) -> AstrologicalRule:
        rule.updated_at = datetime.now(UTC)
        rules_store[rule.id] = rule
        return rule

    async def _list_rules(_self: Any, **kwargs: Any) -> tuple[list[AstrologicalRule], int]:
        items = list(rules_store.values())
        if kwargs.get("status"):
            items = [r for r in items if r.status == kwargs["status"]]
        return items, len(items)

    async def _count_stats(_self: Any) -> dict[str, int]:
        all_rows = list(rules_store.values())
        return {
            "total": len(all_rows),
            "approved": sum(1 for r in all_rows if r.status == "approved"),
            "pending_review": sum(1 for r in all_rows if r.status == "pending_review"),
            "rejected": sum(1 for r in all_rows if r.status == "rejected"),
            "indexed_approved": sum(
                1 for r in all_rows if r.status == "approved" and r.embedding is not None
            ),
        }

    async def _fetch_dense(_self: Any, **_kwargs: Any) -> list[DenseRuleCandidate]:
        approved = [
            r for r in rules_store.values() if r.status == "approved" and r.embedding is not None
        ]
        return [
            DenseRuleCandidate(rule_id=r.id, cosine_distance=0.12, cosine_similarity=0.88)
            for r in approved
        ]

    async def _fetch_sparse(_self: Any, **_kwargs: Any) -> list[SparseRuleCandidate]:
        approved = [r for r in rules_store.values() if r.status == "approved"]
        return [SparseRuleCandidate(rule_id=r.id, bm25_score=0.45) for r in approved]

    async def _create_inj(_self: Any, **kwargs: Any) -> IngestionJob:
        now = datetime.now(UTC)
        job = IngestionJob(
            id=kwargs.get("job_id") or uuid.uuid4(),
            background_job_id=kwargs.get("background_job_id"),
            created_by_user_id=kwargs.get("created_by_user_id"),
            source_type=kwargs["source_type"],
            source_title=kwargs["source_title"],
            source_book=kwargs["source_book"],
            system=kwargs["system"],
            default_domain=kwargs["default_domain"],
            status="queued",
            raw_text=kwargs["raw_text"],
            chunk_count=0,
            extracted_rules_count=0,
            metadata_json=kwargs.get("metadata_json") or {},
            created_at=now,
            updated_at=now,
        )
        jobs_store[job.id] = job
        return job

    async def _get_inj(_self: Any, job_id: uuid.UUID) -> IngestionJob | None:
        return jobs_store.get(job_id)

    async def _list_inj(_self: Any, **_kwargs: Any) -> tuple[list[IngestionJob], int]:
        items = list(jobs_store.values())
        return items, len(items)

    monkeypatch.setattr(JobRepository, "create", _create_bg_job)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_by_id", _get_rule)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_by_rule_code", _get_rule_by_code)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_many_by_ids", _get_many_rules)
    monkeypatch.setattr(AstrologicalRuleRepository, "create", _create_rule)
    monkeypatch.setattr(AstrologicalRuleRepository, "save", _save_rule)
    monkeypatch.setattr(AstrologicalRuleRepository, "list_rules", _list_rules)
    monkeypatch.setattr(AstrologicalRuleRepository, "count_status_breakdown", _count_stats)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_dense_candidates", _fetch_dense)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_sparse_candidates", _fetch_sparse)
    monkeypatch.setattr(IngestionJobRepository, "create", _create_inj)
    monkeypatch.setattr(IngestionJobRepository, "get_by_id", _get_inj)
    monkeypatch.setattr(IngestionJobRepository, "list_recent", _list_inj)

    async def _db_override() -> AsyncIterator[Any]:
        yield fake_db

    app.dependency_overrides[get_app_settings] = lambda: settings
    app.dependency_overrides[get_db_session] = _db_override
    app.dependency_overrides[get_current_user] = lambda: _make_user(
        role="developer", email="dev@taravya.local"
    )
    app.dependency_overrides[get_arq_pool] = lambda: fake_arq

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create pending_review rule -> no vector yet
        create_res = await client.post(
            "/api/v1/dev/rules",
            json={
                "rule_code": "api_test_gaja_kesari",
                "system": "vedic",
                "domain": "career",
                "title": "Gaja Kesari Kendra Rule",
                "condition_json": {"planets": ["Jupiter", "Moon"]},
                "effect_text": "Jupiter in Kendra from Moon confers Gaja Kesari prosperity.",
                "source_book": "BPHS",
                "status": "pending_review",
            },
        )
        assert create_res.status_code == 201
        created = create_res.json()
        assert created["has_embedding"] is False
        rule_id = created["id"]

        # 2. Approve via PATCH -> embedding automatically indexed
        patch_res = await client.patch(
            f"/api/v1/dev/rules/{rule_id}",
            json={"status": "approved"},
        )
        assert patch_res.status_code == 200
        patched = patch_res.json()
        assert patched["status"] == "approved"
        assert patched["has_embedding"] is True
        assert patched["embedding_model"] == "stub-deterministic-hash-768"

        # 3. List rules includes summary telemetry
        list_res = await client.get("/api/v1/dev/rules?status=approved")
        assert list_res.status_code == 200
        assert list_res.json()["summary"]["indexed_approved"] == 1

        # 4. Hybrid RAG Search returns fused hit + timing telemetry without raw float[768] vector
        rag_res = await client.post(
            "/api/v1/dev/rag/search",
            json={"query": "Jupiter Kendra Moon Gaja Kesari", "system": "vedic", "limit": 5},
        )
        assert rag_res.status_code == 200
        rag_body = rag_res.json()
        assert len(rag_body["hits"]) == 1
        assert rag_body["hits"][0]["rrf_score"] > 0.0
        assert rag_body["hits"][0]["dense_rank"] == 1
        assert rag_body["hits"][0]["sparse_rank"] == 1
        assert "embedding" not in rag_body["hits"][0]["rule"]

        # 5. JSON text ingestion -> 202 + enqueued ARQ task
        text_ingest = await client.post(
            "/api/v1/dev/ingest",
            json={
                "source_title": "Saravali Excerpt",
                "source_book": "Saravali",
                "system": "vedic",
                "default_domain": "career",
                "raw_text": "Sun and Mercury together\x00 bestow Budhaditya intellect.",
            },
        )
        assert text_ingest.status_code == 202
        ing_job_id = text_ingest.json()["id"]
        assert len(fake_arq.enqueued) == 1
        assert fake_arq.enqueued[0][0] == "ingest_knowledge_source_task"

        # 6. Multipart PDF ingestion -> 202 + page_count metadata
        pdf_res = await client.post(
            "/api/v1/dev/ingest",
            data={
                "source_title": "Uploaded Classical PDF",
                "source_book": "Phaladeepika",
                "system": "vedic",
                "default_domain": "timing",
            },
            files={"file": ("phaladeepika.pdf", _sample_pdf_bytes(), "application/pdf")},
        )
        assert pdf_res.status_code == 202
        assert pdf_res.json()["source_type"] == "pdf"
        assert pdf_res.json()["metadata_json"]["page_count"] == 1
        assert len(fake_arq.enqueued) == 2

        # 7. Reject > 150-page PDF upload cleanly with 422
        writer = PdfWriter()
        for _ in range(151):
            writer.add_blank_page(width=200, height=200)
        import io as _io

        buf = _io.BytesIO()
        writer.write(buf)
        bad_pdf_res = await client.post(
            "/api/v1/dev/ingest",
            data={
                "source_title": "Oversized Pages",
                "source_book": "Test",
                "system": "vedic",
                "default_domain": "general",
            },
            files={"file": ("oversized.pdf", buf.getvalue(), "application/pdf")},
        )
        assert bad_pdf_res.status_code == 422
        assert bad_pdf_res.json()["error"]["code"] == "PDF_PAGE_LIMIT_EXCEEDED"

        # 8. List & get ingestion job + missing 404
        list_jobs = await client.get("/api/v1/dev/ingest")
        assert list_jobs.status_code == 200
        assert list_jobs.json()["total"] == 2
        get_job = await client.get(f"/api/v1/dev/ingest/{ing_job_id}")
        assert get_job.status_code == 200
        miss_job = await client.get(f"/api/v1/dev/ingest/{uuid.uuid4()}")
        assert miss_job.status_code == 404


@pytest.mark.unit
@pytest.mark.asyncio
async def test_cors_allows_patch_method_for_dev_gateway() -> None:
    """CORS preflight explicitly permits PATCH for /api/v1/dev/rules/{id}."""
    app = create_app(_dev_settings())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.options(
            f"/api/v1/dev/rules/{uuid.uuid4()}",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "PATCH",
                "Access-Control-Request-Headers": "Authorization,Content-Type",
            },
        )
    assert res.status_code == 200
    allowed = res.headers.get("access-control-allow-methods", "")
    assert "PATCH" in allowed


@pytest.mark.unit
@pytest.mark.asyncio
async def test_enqueue_ingestion_assigns_unique_non_null_idempotency_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Consecutive /dev/ingest calls by the same developer pass distinct non-null idempotency keys."""
    settings = _dev_settings(dev_emails=["dev@taravya.local"])
    app = create_app(settings)
    fake_db = _FakeSession()
    fake_arq = _FakeArqPool()
    developer = _make_user(role="developer", email="dev@taravya.local")

    seen_constraints: set[tuple[uuid.UUID | None, str | None]] = set()
    recorded_bg_calls: list[dict[str, Any]] = []

    async def _strict_create_bg_job(_self: Any, **kwargs: Any) -> BackgroundJob:
        user_id = kwargs.get("user_id")
        idem_key = kwargs.get("idempotency_key")
        constraint_pair = (user_id, idem_key)
        # Simulate Postgres UNIQUE NULLS NOT DISTINCT constraint uq_background_jobs_user_idempotency_key
        assert constraint_pair not in seen_constraints, (
            f"Duplicate (user_id, idempotency_key)={constraint_pair!r} would violate unique constraint"
        )
        seen_constraints.add(constraint_pair)
        recorded_bg_calls.append(kwargs)
        now = datetime.now(UTC)
        return BackgroundJob(
            id=kwargs.get("job_id") or uuid.uuid4(),
            job_type=kwargs["job_type"],
            status="queued",
            user_id=user_id,
            correlation_id=kwargs.get("correlation_id"),
            idempotency_key=idem_key,
            created_at=now,
            updated_at=now,
        )

    async def _fake_create_inj(_self: Any, **kwargs: Any) -> IngestionJob:
        now = datetime.now(UTC)
        return IngestionJob(
            id=kwargs.get("job_id") or uuid.uuid4(),
            background_job_id=kwargs.get("background_job_id"),
            created_by_user_id=kwargs.get("created_by_user_id"),
            source_type=kwargs["source_type"],
            source_title=kwargs["source_title"],
            source_book=kwargs["source_book"],
            system=kwargs["system"],
            default_domain=kwargs["default_domain"],
            status="queued",
            raw_text=kwargs["raw_text"],
            chunk_count=0,
            extracted_rules_count=0,
            metadata_json=kwargs.get("metadata_json") or {},
            created_at=now,
            updated_at=now,
        )

    monkeypatch.setattr(JobRepository, "create", _strict_create_bg_job)
    monkeypatch.setattr(IngestionJobRepository, "create", _fake_create_inj)

    async def _db_override() -> AsyncIterator[Any]:
        yield fake_db

    app.dependency_overrides[get_app_settings] = lambda: settings
    app.dependency_overrides[get_db_session] = _db_override
    app.dependency_overrides[get_current_user] = lambda: developer
    app.dependency_overrides[get_arq_pool] = lambda: fake_arq

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1st upload (PDF without Idempotency-Key)
        r1 = await client.post(
            "/api/v1/dev/ingest",
            data={
                "source_title": "KP Reader Vol 1",
                "source_book": "KP Reader",
                "system": "kp",
                "default_domain": "general",
            },
            files={"file": ("kp_vol1.pdf", _sample_pdf_bytes(), "application/pdf")},
        )
        # 2nd upload (PDF without Idempotency-Key by same developer)
        r2 = await client.post(
            "/api/v1/dev/ingest",
            data={
                "source_title": "KP Reader Vol 2",
                "source_book": "KP Reader",
                "system": "kp",
                "default_domain": "general",
            },
            files={"file": ("kp_vol2.pdf", _sample_pdf_bytes(), "application/pdf")},
        )
        # 3rd upload (whitespace-only Idempotency-Key falls back cleanly to ingest:<id>)
        r3 = await client.post(
            "/api/v1/dev/ingest",
            headers={"Idempotency-Key": "   "},
            json={
                "source_title": "BPHS Excerpt",
                "source_book": "BPHS",
                "system": "vedic",
                "default_domain": "career",
                "raw_text": "Sun in the 10th house grants authority.",
            },
        )
        # 4th upload (explicit Idempotency-Key header preserved)
        r4 = await client.post(
            "/api/v1/dev/ingest",
            headers={"Idempotency-Key": "dev-custom-ingest-42"},
            json={
                "source_title": "BPHS Excerpt 2",
                "source_book": "BPHS",
                "system": "vedic",
                "default_domain": "general",
                "raw_text": "Jupiter in Kendra protects the native.",
            },
        )

    assert r1.status_code == 202
    assert r2.status_code == 202
    assert r3.status_code == 202
    assert r4.status_code == 202
    assert len(recorded_bg_calls) == 4

    keys = [call["idempotency_key"] for call in recorded_bg_calls]
    assert all(isinstance(k, str) and len(k) > 0 for k in keys)
    assert len(set(keys)) == 4
    assert keys[0] == f"ingest:{r1.json()['id']}"
    assert keys[1] == f"ingest:{r2.json()['id']}"
    assert keys[2] == f"ingest:{r3.json()['id']}"
    assert keys[3] == "dev-custom-ingest-42"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_job_repository_create_generates_unique_fallback_key_when_none() -> None:
    """JobRepository.create supplies a unique fallback idempotency_key when callers omit it."""
    added_rows: list[BackgroundJob] = []

    class _CaptureSession:
        def add(self, obj: BackgroundJob) -> None:
            added_rows.append(obj)

        async def flush(self) -> None:
            return None

    repo = JobRepository(_CaptureSession())  # type: ignore[arg-type]
    same_user = uuid.uuid4()
    job1 = await repo.create(job_type="ingest_knowledge_source", user_id=same_user)
    job2 = await repo.create(
        job_type="ingest_knowledge_source",
        user_id=same_user,
        idempotency_key="   ",
    )

    assert len(added_rows) == 2
    assert job1.idempotency_key == f"ingest_knowledge_source:{job1.id}"
    assert job2.idempotency_key == f"ingest_knowledge_source:{job2.id}"
    assert job1.idempotency_key != job2.idempotency_key


@pytest.mark.unit
@pytest.mark.asyncio
async def test_dev_gateway_bulk_approve_reject_and_delete_rules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bulk endpoint supports approve+embed, reject, delete by IDs or active filters with RBAC."""
    dev_user = _make_user(role="developer", email="bulk-dev@taravya.local")
    plain_user = _make_user(role="user", email="plain@taravya.local")
    active_user = dev_user

    fake_db = _FakeSession()
    rules_store: dict[uuid.UUID, AstrologicalRule] = {}
    now = datetime.now(UTC)

    for idx in range(3):
        rid = uuid.uuid4()
        rules_store[rid] = AstrologicalRule(
            id=rid,
            rule_code=f"bulk_rule_{idx}",
            system="vedic",
            domain="career" if idx < 2 else "wealth",
            title=f"Bulk Rule {idx}",
            condition_json={"idx": idx},
            effect_text=f"Classical effect {idx} for bulk moderation.",
            source_book="BPHS",
            source_reference=f"Ch. {idx + 1}",
            confidence=0.9,
            status="pending_review",
            created_at=now,
            updated_at=now,
        )

    async def _list_bulk(
        _self: Any,
        *,
        rule_ids: Any = None,
        status: str | None = None,
        system: str | None = None,
        domain: str | None = None,
        search: str | None = None,
        limit: int = 1000,
    ) -> list[AstrologicalRule]:
        _ = (search, limit)
        rows = list(rules_store.values())
        if rule_ids:
            id_set = set(rule_ids)
            return [r for r in rows if r.id in id_set]
        if status:
            rows = [r for r in rows if r.status == status]
        if system:
            rows = [r for r in rows if r.system == system]
        if domain:
            rows = [r for r in rows if r.domain == domain]
        return rows

    async def _delete_ids(_self: Any, rule_ids: Any) -> int:
        removed = 0
        for rid in rule_ids:
            if rid in rules_store:
                del rules_store[rid]
                removed += 1
        return removed

    async def _count_stats(_self: Any) -> dict[str, int]:
        rows = list(rules_store.values())
        return {
            "total": len(rows),
            "approved": sum(1 for r in rows if r.status == "approved"),
            "pending_review": sum(1 for r in rows if r.status == "pending_review"),
            "rejected": sum(1 for r in rows if r.status == "rejected"),
            "indexed_approved": sum(
                1 for r in rows if r.status == "approved" and r.embedding is not None
            ),
        }

    monkeypatch.setattr(AstrologicalRuleRepository, "list_rules_for_bulk", _list_bulk)
    monkeypatch.setattr(AstrologicalRuleRepository, "delete_rules_by_ids", _delete_ids)
    monkeypatch.setattr(AstrologicalRuleRepository, "count_status_breakdown", _count_stats)

    app = create_app(_dev_settings())

    async def _db_override() -> AsyncIterator[Any]:
        yield fake_db

    app.dependency_overrides[get_db_session] = _db_override
    app.dependency_overrides[get_current_user] = lambda: active_user

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Non-developer receives 403
        active_user = plain_user
        r_forb = await client.post(
            "/api/v1/dev/rules/bulk",
            json={"action": "approve", "apply_to_filter": True},
        )
        assert r_forb.status_code == 403

        active_user = dev_user
        # 2. Empty target rejected with 422
        r_bad = await client.post("/api/v1/dev/rules/bulk", json={"action": "approve"})
        assert r_bad.status_code == 422

        # 3. Bulk approve 2 selected IDs -> embeds both
        two_ids = [str(rid) for rid in list(rules_store.keys())[:2]]
        r_app = await client.post(
            "/api/v1/dev/rules/bulk",
            json={"action": "approve", "rule_ids": two_ids},
        )
        assert r_app.status_code == 200
        app_body = r_app.json()
        assert app_body["action"] == "approve"
        assert app_body["affected_count"] == 2
        assert app_body["embedded_count"] == 2
        assert app_body["summary"]["approved"] == 2
        assert app_body["summary"]["indexed_approved"] == 2
        assert app_body["summary"]["pending_review"] == 1

        # 4. Bulk approve remaining pending rules by status filter
        r_app_rest = await client.post(
            "/api/v1/dev/rules/bulk",
            json={"action": "approve", "apply_to_filter": True, "status": "pending_review"},
        )
        assert r_app_rest.status_code == 200
        assert r_app_rest.json()["affected_count"] == 1
        assert r_app_rest.json()["summary"]["approved"] == 3
        assert r_app_rest.json()["summary"]["pending_review"] == 0

        # 5. Bulk reject by domain filter
        r_rej = await client.post(
            "/api/v1/dev/rules/bulk",
            json={"action": "reject", "apply_to_filter": True, "domain": "wealth"},
        )
        assert r_rej.status_code == 200
        assert r_rej.json()["affected_count"] == 1
        assert r_rej.json()["summary"]["rejected"] == 1

        # 6. Bulk delete all rules to reset Knowledge Vault
        r_del = await client.post(
            "/api/v1/dev/rules/bulk",
            json={"action": "delete", "apply_to_filter": True},
        )
        assert r_del.status_code == 200
        del_body = r_del.json()
        assert del_body["affected_count"] == 3
        assert del_body["summary"]["total"] == 0
