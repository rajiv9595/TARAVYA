"""Unit tests for AI Phase 1 embeddings, Hybrid RAG RRF scoring, PDF extraction & ingestion."""

from __future__ import annotations

import io
import json
import logging
import math
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fpdf import FPDF
from pypdf import PdfWriter
from scripts.seed_astro_rules import STARTER_ASTRO_RULES
from src.core.config import Settings
from src.core.exceptions import ExternalServiceError, ValidationDomainError
from src.integrations.gemini_client import (
    DeterministicRuleExtractor,
    DeterministicStubEmbeddingProvider,
    GeminiEmbeddingProvider,
    GeminiRuleExtractor,
    build_embedding_provider,
    build_gemini_endpoint_url,
    build_rule_extractor,
    l2_normalize_vector,
    normalize_gemini_model_id,
)
from src.models.ai_knowledge import (
    ASTRO_DOMAINS,
    ASTRO_SYSTEMS,
    AstrologicalRule,
    CaseStudy,
    IngestionJob,
)
from src.repositories.case_study_repo import (
    CaseStudyRepository,
    SimilarCaseStudyCandidate,
)
from src.repositories.rag_repo import (
    AstrologicalRuleRepository,
    DenseRuleCandidate,
    IngestionJobRepository,
    SparseRuleCandidate,
)
from src.services.ingestion_service import (
    MAX_PDF_UPLOAD_BYTES,
    DevKnowledgeService,
    chunk_source_text,
    extract_text_from_pdf_bytes,
    sanitize_extracted_text,
)
from src.services.rag_service import HybridRAGService, compute_rrf_scores

from tests.conftest import TEST_JWT_SECRET


def _make_settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "_env_file": None,
        "env": "test",
        "database_url": "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/taravya_test",
        "redis_url": "redis://127.0.0.1:6379/1",
        "jwt_secret_key": TEST_JWT_SECRET,
        "rate_limit_enabled": False,
    }
    base.update(overrides)
    return Settings(**base)


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _build_fpdf_bytes(pages_text: list[str]) -> bytes:
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    for text in pages_text:
        pdf.add_page()
        pdf.multi_cell(w=0, h=8, text=text)
    raw = pdf.output()
    return bytes(raw)


class _DummySession:
    def __init__(self) -> None:
        self.flushes = 0

    async def flush(self) -> None:
        self.flushes += 1


@pytest.mark.unit
def test_l2_normalize_vector_and_errors() -> None:
    """Normalization returns exact unit vectors and rejects empty/zero inputs."""
    unit = l2_normalize_vector([3.0, 4.0])
    assert unit == pytest.approx([0.6, 0.8], rel=1e-9)
    assert math.sqrt(sum(v * v for v in unit)) == pytest.approx(1.0, rel=1e-9)

    with pytest.raises(ValidationDomainError):
        l2_normalize_vector([])
    with pytest.raises(ValidationDomainError):
        l2_normalize_vector([0.0, 0.0, 0.0])


@pytest.mark.unit
@pytest.mark.asyncio
async def test_deterministic_stub_embedding_provider() -> None:
    """Stub embeddings are deterministic, 768-dim unit vectors with token similarity signal."""
    provider = DeterministicStubEmbeddingProvider()
    v1 = await provider.embed_text("Gaja Kesari Yoga Jupiter in Kendra from Moon")
    v1_repeat = await provider.embed_text("Gaja Kesari Yoga Jupiter in Kendra from Moon")
    v_close = await provider.embed_text(
        "Jupiter in Kendra from natal Moon confers Gaja Kesari Yoga"
    )
    v_unrelated = await provider.embed_text("Software container registry bandwidth metrics")

    assert len(v1) == 768
    assert math.sqrt(sum(x * x for x in v1)) == pytest.approx(1.0, rel=1e-6)
    assert v1 == v1_repeat
    assert _cosine(v1, v_close) > _cosine(v1, v_unrelated)

    with pytest.raises(ValidationDomainError):
        await provider.embed_text("   ")


@pytest.mark.unit
def test_provider_factories_enforce_prod_secret_and_dev_fallback() -> None:
    """Production rejects missing Gemini key with 503; development/test uses deterministic stub."""
    dev_settings = _make_settings(env="development", gemini_api_key=None)
    assert isinstance(build_embedding_provider(dev_settings), DeterministicStubEmbeddingProvider)
    assert isinstance(build_rule_extractor(dev_settings), DeterministicRuleExtractor)

    prod_no_key = _make_settings(env="production", gemini_api_key="   ")
    with pytest.raises(ExternalServiceError) as emb_exc:
        build_embedding_provider(prod_no_key)
    assert emb_exc.value.status_code == 503
    assert emb_exc.value.code == "GEMINI_API_KEY_MISSING"

    with pytest.raises(ExternalServiceError) as ext_exc:
        build_rule_extractor(prod_no_key)
    assert ext_exc.value.status_code == 503
    assert ext_exc.value.code == "GEMINI_API_KEY_MISSING"

    prod_with_key = _make_settings(env="production", gemini_api_key="secret-gemini-token")
    assert isinstance(build_embedding_provider(prod_with_key), GeminiEmbeddingProvider)
    assert isinstance(build_rule_extractor(prod_with_key), GeminiRuleExtractor)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_gemini_embedding_provider_uses_header_and_normalizes() -> None:
    """GeminiEmbeddingProvider sends x-goog-api-key header, never URL params, and L2-normalizes."""
    captured_urls: list[str] = []
    captured_headers: list[dict[str, str]] = []
    captured_payloads: list[dict[str, Any]] = []
    api_secret = "super-secret-gemini-key-xyz"

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        captured_headers.append(dict(request.headers))
        captured_payloads.append(json.loads(request.content.decode()))
        if "fail-429" in str(request.content):
            return httpx.Response(status_code=429, json={"error": {"message": "rate limited"}})
        if "bad-dim" in str(request.content):
            return httpx.Response(status_code=200, json={"embedding": {"values": [1.0, 2.0]}})
        raw_vals = [2.0 if i == 0 else 0.0 for i in range(768)]
        return httpx.Response(status_code=200, json={"embedding": {"values": raw_vals}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as client:
        provider = GeminiEmbeddingProvider(
            api_key=api_secret,
            model_name="gemini-embedding-001",
            dimension=768,
            http_client=client,
        )
        vec = await provider.embed_text("Dharma Karmadhipati Yoga", task_type="RETRIEVAL_QUERY")

        assert len(vec) == 768
        assert math.sqrt(sum(v * v for v in vec)) == pytest.approx(1.0, rel=1e-9)
        assert vec[0] == pytest.approx(1.0, rel=1e-9)
        assert api_secret not in captured_urls[0]
        assert "key=" not in captured_urls[0]
        assert captured_headers[0].get("x-goog-api-key") == api_secret
        assert captured_payloads[0]["outputDimensionality"] == 768
        assert captured_payloads[0]["taskType"] == "RETRIEVAL_QUERY"

        with pytest.raises(ExternalServiceError) as dim_err:
            await provider.embed_text("bad-dim")
        assert dim_err.value.code == "GEMINI_DIMENSION_MISMATCH"
        assert api_secret not in str(dim_err.value)

        with pytest.raises(ExternalServiceError) as rate_err:
            await provider.embed_text("fail-429")
        assert rate_err.value.status_code == 503
        assert rate_err.value.is_transient is True
        assert api_secret not in str(rate_err.value)


@pytest.mark.unit
def test_gemini_model_id_normalization_and_url_builder() -> None:
    """Model IDs strip redundant models/ prefixes and Settings use tiered Flash defaults."""
    defaults = _make_settings()
    assert defaults.gemini_extraction_model == "gemini-3.5-flash-lite"
    assert defaults.gemini_router_model == "gemini-3.5-flash-lite"
    assert defaults.gemini_council_model == "gemini-3.8-flash"
    assert defaults.gemini_chat_model == "gemini-3.8-flash"
    assert defaults.gemini_embedding_model == "gemini-embedding-001"
    assert defaults.gemini_fallback_models == [
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-3.5-flash",
        "gemini-3.5-flash-lite",
    ]
    legacy_alias = _make_settings(gemini_chat_model="gemini-3.7-flash")
    assert legacy_alias.gemini_council_model == "gemini-3.7-flash"

    assert normalize_gemini_model_id("models/gemini-3.8-flash") == "gemini-3.8-flash"
    assert (
        normalize_gemini_model_id("models/models/gemini-3.5-flash-lite") == "gemini-3.5-flash-lite"
    )
    assert normalize_gemini_model_id(' "/models/gemini-embedding-001" ') == "gemini-embedding-001"

    assert (
        build_gemini_endpoint_url("models/gemini-3.8-flash", "generateContent")
        == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"
    )
    assert (
        build_gemini_endpoint_url("models/models/gemini-embedding-001", "embedContent")
        == "https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:embedContent"
    )

    with pytest.raises(ValidationDomainError) as bad_model:
        normalize_gemini_model_id("models/foo/bar")
    assert bad_model.value.code == "INVALID_GEMINI_MODEL"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_gemini_rule_extractor_normalizes_model_and_logs_diagnostics(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """GeminiRuleExtractor avoids models/models/ URLs and logs sanitized upstream 404 details."""
    api_secret = "extractor-secret-token-987"
    captured_urls: list[str] = []
    captured_headers: list[dict[str, str]] = []
    return_404 = False

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        captured_headers.append(dict(request.headers))
        if return_404:
            return httpx.Response(
                status_code=404,
                json={
                    "error": {
                        "code": 404,
                        "message": (
                            f"Model not found for key={api_secret}: "
                            "try another active Gemini model."
                        ),
                        "status": "NOT_FOUND",
                    }
                },
            )
        rules_json = json.dumps(
            [
                {
                    "title": "Hamsa Yoga in Kendra",
                    "system": "vedic",
                    "domain": "general",
                    "condition_json": {"planet": "Jupiter", "kendra": True},
                    "effect_text": "Jupiter in own or exaltation sign in a Kendra bestows wisdom.",
                    "source_reference": "BPHS Ch. 75",
                    "confidence": 0.91,
                }
            ]
        )
        return httpx.Response(
            status_code=200,
            json={"candidates": [{"content": {"parts": [{"text": rules_json}]}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as client:
        extractor = GeminiRuleExtractor(
            api_key=api_secret,
            model_name="models/gemini-3.8-flash",
            http_client=client,
        )
        assert extractor.extractor_name == "gemini:gemini-3.8-flash"

        extracted = await extractor.extract_rules(
            text="Jupiter in Kendra in Pisces forms Hamsa Mahapurusha Yoga.",
            system="vedic",
            default_domain="general",
            source_book="BPHS",
            source_title="Pancha Mahapurusha",
        )
        assert len(extracted) == 1
        assert extracted[0].title == "Hamsa Yoga in Kendra"
        assert (
            captured_urls[0]
            == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"
        )
        assert "models/models/" not in captured_urls[0]
        assert captured_headers[0].get("x-goog-api-key") == api_secret

        return_404 = True
        with (
            caplog.at_level(logging.WARNING, logger="taravya.ai.gemini"),
            pytest.raises(ExternalServiceError) as err_404,
        ):
            await extractor.extract_rules(
                text="Another excerpt triggering 404.",
                system="kp",
                default_domain="general",
                source_book="KP Reader",
                source_title="House Groupings",
            )

        assert err_404.value.status_code == 503
        assert err_404.value.code == "GEMINI_EXTRACTION_ERROR"
        assert err_404.value.is_transient is False
        assert err_404.value.details["upstream_status"] == 404
        assert err_404.value.details["model"] == "gemini-3.8-flash"
        assert err_404.value.details["upstream_error_status"] == "NOT_FOUND"
        assert api_secret not in str(err_404.value)
        assert api_secret not in json.dumps(err_404.value.details)

        warning_text = "\n".join(r.getMessage() for r in caplog.records)
        assert "404" in warning_text
        assert "gemini-3.8-flash" in warning_text
        assert "NOT_FOUND" in warning_text
        assert api_secret not in warning_text


@pytest.mark.unit
@pytest.mark.asyncio
async def test_gemini_rule_extractor_falls_back_and_retries_on_503() -> None:
    """Extractor fails over to fallback models on 503 spikes and retries transient rounds cleanly."""
    seen_urls: list[str] = []
    mode = "failover_once"

    def _handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        seen_urls.append(url)
        if mode == "failover_once":
            if "gemini-3.5-flash-lite" in url:
                return httpx.Response(
                    status_code=503,
                    json={
                        "error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}
                    },
                )
        elif mode == "retry_round":
            if len(seen_urls) <= 2:
                return httpx.Response(
                    status_code=503,
                    json={
                        "error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}
                    },
                )
        elif mode == "bad_request":
            return httpx.Response(
                status_code=400,
                json={
                    "error": {"code": 400, "message": "bad payload", "status": "INVALID_ARGUMENT"}
                },
            )

        rules_json = json.dumps(
            [
                {
                    "title": "KP 10th Cusp Career Grouping",
                    "system": "kp",
                    "domain": "career",
                    "condition_json": {"houses": [2, 6, 10, 11]},
                    "effect_text": "Signification of 2, 6, 10, 11 promotes career rise.",
                    "source_reference": "KP House Groupings",
                    "confidence": 0.9,
                }
            ]
        )
        return httpx.Response(
            status_code=200,
            json={"candidates": [{"content": {"parts": [{"text": rules_json}]}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as client:
        extractor = GeminiRuleExtractor(
            api_key="test-key",
            model_name="gemini-3.5-flash-lite",
            fallback_models=["gemini-3-flash-preview"],
            max_transient_retries=1,
            retry_delay_seconds=0.0,
            http_client=client,
        )

        # 1) Primary hits 503 -> immediate failover to gemini-3-flash-preview
        res1 = await extractor.extract_rules(
            text="KP Houses 2, 6, 10, 11.",
            system="kp",
            default_domain="career",
            source_book="KP",
            source_title="Groups",
        )
        assert len(res1) == 1
        assert len(seen_urls) == 2
        assert "gemini-3.5-flash-lite:generateContent" in seen_urls[0]
        assert "gemini-3-flash-preview:generateContent" in seen_urls[1]

        # 2) Both models hit 503 in round 1 -> retries round 2 and succeeds on primary recovery
        seen_urls.clear()
        mode = "retry_round"
        res2 = await extractor.extract_rules(
            text="KP Houses recovery.",
            system="kp",
            default_domain="career",
            source_book="KP",
            source_title="Groups",
        )
        assert len(res2) == 1
        assert len(seen_urls) == 3
        assert "gemini-3.5-flash-lite:generateContent" in seen_urls[2]

        # 3) Non-transient 400 fails fast without failover or retries
        seen_urls.clear()
        mode = "bad_request"
        with pytest.raises(ExternalServiceError) as err_400:
            await extractor.extract_rules(
                text="Invalid prompt test.",
                system="kp",
                default_domain="career",
                source_book="KP",
                source_title="Groups",
            )
        assert err_400.value.is_transient is False
        assert len(seen_urls) == 1


@pytest.mark.unit
def test_compute_rrf_scores_exact_formula_and_tiebreak() -> None:
    """RRF favors rules ranking well across both dense & sparse legs with k=60."""
    r1 = uuid.UUID("00000000-0000-0000-0000-000000000001")
    r2 = uuid.UUID("00000000-0000-0000-0000-000000000002")
    r3 = uuid.UUID("00000000-0000-0000-0000-000000000003")

    # r2 ranks 2nd in dense and 2nd in sparse -> 1/62 + 1/62 = 0.032258 > r1 rank 1st dense only (1/61 = 0.016393)
    fused = compute_rrf_scores(
        dense_ids=[r1, r2],
        sparse_ids=[r3, r2],
        k=60,
        dense_similarities={r1: 0.91, r2: 0.85},
        sparse_bm25_scores={r3: 0.72, r2: 0.65},
    )

    assert [entry.rule_id for entry in fused] == [r2, r1, r3]
    assert fused[0].rrf_score == pytest.approx((1.0 / 62.0) + (1.0 / 62.0), rel=1e-9)
    assert fused[0].dense_rank == 2
    assert fused[0].sparse_rank == 2
    assert fused[0].dense_similarity == pytest.approx(0.85)
    assert fused[0].sparse_bm25_score == pytest.approx(0.65)
    assert fused[1].sparse_rank is None
    assert fused[2].dense_rank is None

    with pytest.raises(ValueError):
        compute_rrf_scores([r1], [r1], k=0)


@pytest.mark.unit
def test_pdf_extraction_sanitization_bounds_and_chunking() -> None:
    """PDF extraction strips null bytes, enforces 10MB/150-page bounds, and chunks cleanly."""
    assert sanitize_extracted_text("Hello\x00\r\n\r\n\r\nWorld\x00") == "Hello\n\nWorld"

    valid_pdf = _build_fpdf_bytes(
        [
            "Jupiter in Kendra from the Moon creates Gaja Kesari Yoga.",
            "Saturn transiting 12th, 1st, 2nd from Moon forms Sade Sati.",
        ]
    )
    text, page_count = extract_text_from_pdf_bytes(valid_pdf)
    assert page_count == 2
    assert "[Page 1]" in text
    assert "[Page 2]" in text
    assert "Gaja Kesari Yoga" in text

    # Build 151-page PDF to verify strict <= 150 page limit
    writer = PdfWriter()
    for _ in range(151):
        writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    with pytest.raises(ValidationDomainError) as page_exc:
        extract_text_from_pdf_bytes(buf.getvalue())
    assert page_exc.value.code == "PDF_PAGE_LIMIT_EXCEEDED"

    # Verify 10 MB upload byte bound
    oversized = b"%PDF-1.4" + (b"0" * MAX_PDF_UPLOAD_BYTES)
    with pytest.raises(ValidationDomainError) as size_exc:
        extract_text_from_pdf_bytes(oversized)
    assert size_exc.value.code == "PDF_TOO_LARGE"

    with pytest.raises(ValidationDomainError) as corrupt_exc:
        extract_text_from_pdf_bytes(b"not-a-pdf-document")
    assert corrupt_exc.value.code == "INVALID_PDF_FILE"

    long_prose = "\n\n".join(
        [f"Paragraph {i}: classical Vedic rule interpretation." for i in range(120)]
    )
    chunks = chunk_source_text(long_prose, chunk_size=600, overlap=80)
    assert len(chunks) > 2
    assert all(chunk.strip() for chunk in chunks)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_dev_knowledge_service_atomic_approval_and_ingestion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Approving a rule computes 768-dim embedding before save; ingestion stages pending_review."""
    rules_store: dict[uuid.UUID, AstrologicalRule] = {}
    jobs_store: dict[uuid.UUID, IngestionJob] = {}

    async def _get_by_id(_self: Any, rule_id: uuid.UUID) -> AstrologicalRule | None:
        return rules_store.get(rule_id)

    async def _get_by_code(_self: Any, rule_code: str) -> AstrologicalRule | None:
        return next((r for r in rules_store.values() if r.rule_code == rule_code), None)

    async def _create_rule(_self: Any, **kwargs: Any) -> AstrologicalRule:
        now = datetime.now(UTC)
        rule = AstrologicalRule(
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
        rules_store[rule.id] = rule
        return rule

    async def _save_rule(_self: Any, rule: AstrologicalRule) -> AstrologicalRule:
        rule.updated_at = datetime.now(UTC)
        rules_store[rule.id] = rule
        return rule

    async def _get_job(_self: Any, job_id: uuid.UUID) -> IngestionJob | None:
        return jobs_store.get(job_id)

    async def _mark_running(_self: Any, job_id: uuid.UUID) -> None:
        jobs_store[job_id].status = "running"

    async def _mark_completed(
        _self: Any,
        job_id: uuid.UUID,
        *,
        chunk_count: int,
        extracted_rules_count: int,
        metadata_patch: dict[str, Any] | None = None,
    ) -> None:
        job = jobs_store[job_id]
        job.status = "completed"
        job.chunk_count = chunk_count
        job.extracted_rules_count = extracted_rules_count
        if metadata_patch:
            job.metadata_json = {**(job.metadata_json or {}), **metadata_patch}

    monkeypatch.setattr(AstrologicalRuleRepository, "get_by_id", _get_by_id)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_by_rule_code", _get_by_code)
    monkeypatch.setattr(AstrologicalRuleRepository, "create", _create_rule)
    monkeypatch.setattr(AstrologicalRuleRepository, "save", _save_rule)
    monkeypatch.setattr(IngestionJobRepository, "get_by_id", _get_job)
    monkeypatch.setattr(IngestionJobRepository, "mark_running", _mark_running)
    monkeypatch.setattr(IngestionJobRepository, "mark_completed", _mark_completed)

    session = _DummySession()
    stub_embedder = DeterministicStubEmbeddingProvider()
    extractor = DeterministicRuleExtractor()
    service = DevKnowledgeService(embedding_provider=stub_embedder, rule_extractor=extractor)
    actor_id = uuid.uuid4()

    pending = await service.create_rule(
        session,  # type: ignore[arg-type]
        actor_user_id=actor_id,
        rule_code="test_rule_pending",
        system="vedic",
        domain="career",
        title="10th Lord in Kendra",
        condition_json={"house_lord": 10, "placed_in": [1, 4, 7, 10]},
        effect_text="Career lord in Kendra sustains occupational authority and public respect.",
        source_book="BPHS",
        status="pending_review",
    )
    assert pending.embedding is None

    approved = await service.update_rule(
        session,  # type: ignore[arg-type]
        rule_id=pending.id,
        actor_user_id=actor_id,
        status="approved",
    )
    assert approved.status == "approved"
    assert approved.embedding is not None
    assert len(approved.embedding) == 768
    assert approved.embedding_model == stub_embedder.model_name
    assert approved.approved_by_user_id == actor_id
    first_vec = list(approved.embedding)

    edited = await service.update_rule(
        session,  # type: ignore[arg-type]
        rule_id=pending.id,
        actor_user_id=actor_id,
        effect_text="Updated career authority interpretation for 10th lord in Kendra.",
    )
    assert edited.embedding is not None
    assert edited.embedding != first_vec

    rejected = await service.update_rule(
        session,  # type: ignore[arg-type]
        rule_id=pending.id,
        actor_user_id=actor_id,
        status="rejected",
    )
    assert rejected.embedding is None
    assert rejected.embedding_model is None

    # Test ingestion flow -> extracts pending_review rules without embeddings
    job_id = uuid.uuid4()
    now = datetime.now(UTC)
    jobs_store[job_id] = IngestionJob(
        id=job_id,
        source_type="text",
        source_title="Phaladeepika Excerpt",
        source_book="Phaladeepika",
        system="vedic",
        default_domain="career",
        status="queued",
        raw_text=(
            "1. Ruchaka Yoga: Mars in exaltation or own sign in a Kendra confers military or executive leadership.\n\n"
            "2. Bhadra Yoga: Mercury in Gemini or Virgo in a Kendra confers eloquence and scholarship."
        ),
        chunk_count=0,
        extracted_rules_count=0,
        metadata_json={},
        created_at=now,
        updated_at=now,
    )

    completed_job = await service.process_ingestion_job(
        session,  # type: ignore[arg-type]
        ingestion_job_id=job_id,
    )
    assert completed_job.status == "completed"
    assert completed_job.chunk_count >= 1
    assert completed_job.extracted_rules_count >= 2
    staged_rules = [r for r in rules_store.values() if r.ingestion_job_id == job_id]
    assert len(staged_rules) == completed_job.extracted_rules_count
    assert all(r.status == "pending_review" and r.embedding is None for r in staged_rules)


@pytest.mark.unit
def test_starter_seed_catalog_integrity() -> None:
    """Starter seed contains >= 35 authentic, valid, deduplicated astrological rules."""
    assert len(STARTER_ASTRO_RULES) >= 35
    codes = [spec.rule_code for spec in STARTER_ASTRO_RULES]
    assert len(codes) == len(set(codes))
    for spec in STARTER_ASTRO_RULES:
        assert spec.system in ASTRO_SYSTEMS
        assert spec.domain in ASTRO_DOMAINS
        assert 0.0 <= spec.confidence <= 1.0
        assert len(spec.title.strip()) >= 4
        assert len(spec.effect_text.strip()) >= 20


@pytest.mark.unit
def test_arq_ingestion_task_timeout_and_chunk_target_sizing() -> None:
    """Book PDF ingestion gets dedicated >= 900s ARQ timeout without altering short job default."""
    from src.workers.worker import WorkerSettings

    assert WorkerSettings.job_timeout == 120
    ingest_fn = next(
        (
            fn
            for fn in WorkerSettings.functions
            if getattr(fn, "name", None) == "ingest_knowledge_source_task"
        ),
        None,
    )
    assert ingest_fn is not None
    assert ingest_fn.timeout_s is not None and ingest_fn.timeout_s >= 900
    assert _make_settings().arq_ingestion_timeout_seconds == 900


@pytest.mark.unit
@pytest.mark.asyncio
async def test_search_analog_case_studies_two_tier_and_embedding_cache_hit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two-tier fallback broadens domain=None and reuses _embed_query_cached without extra calls."""
    now = datetime.now(UTC)
    case_low_sim = CaseStudy(
        id=uuid.UUID("00000000-0000-0000-0000-000000000101"),
        case_code="cs_low",
        title="Below Threshold",
        system="vedic",
        domain="relationships",
        chart_summary_text="Lagna: Aries",
        expert_correction_text="Ignore low similarity noise.",
        status="approved",
        created_at=now,
        updated_at=now,
    )
    case_high = CaseStudy(
        id=uuid.UUID("00000000-0000-0000-0000-000000000102"),
        case_code="cs_high",
        title="Broad Fallback Match",
        system="kp",
        domain="relationships",
        chart_summary_text="Lagna: Taurus | Moon: Sagittarius | Active Dasha: Venus-Jupiter",
        expert_correction_text="Ground relationship-vs-work tension in 10th & 7th sublords.",
        outcome_notes="Validated trajectory.",
        status="approved",
        created_at=now,
        updated_at=now,
    )

    domain_queries: list[str | None] = []

    async def _search_similar(
        _self: Any,
        *,
        query_embedding: list[float],
        domain: str | None = None,
        limit: int = 3,
    ) -> list[SimilarCaseStudyCandidate]:
        _ = (query_embedding, limit)
        domain_queries.append(domain)
        if domain == "career":
            return []
        return [
            SimilarCaseStudyCandidate(
                case_study=case_low_sim, cosine_distance=0.80, cosine_similarity=0.20
            ),
            SimilarCaseStudyCandidate(
                case_study=case_high, cosine_distance=0.18, cosine_similarity=0.82
            ),
        ]

    async def _no_dense(_self: Any, **_kwargs: Any) -> list[DenseRuleCandidate]:
        return []

    async def _no_sparse(_self: Any, **_kwargs: Any) -> list[SparseRuleCandidate]:
        return []

    async def _no_many(_self: Any, _ids: list[uuid.UUID]) -> dict[uuid.UUID, AstrologicalRule]:
        return {}

    monkeypatch.setattr(CaseStudyRepository, "search_similar_approved", _search_similar)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_dense_candidates", _no_dense)
    monkeypatch.setattr(AstrologicalRuleRepository, "fetch_sparse_candidates", _no_sparse)
    monkeypatch.setattr(AstrologicalRuleRepository, "get_many_by_ids", _no_many)

    base_embedder = DeterministicStubEmbeddingProvider()
    embed_calls: list[str] = []
    orig_embed_text = base_embedder.embed_text

    async def _tracked_embed(text: str, *, task_type: str = "RETRIEVAL_DOCUMENT") -> list[float]:
        embed_calls.append(text)
        return await orig_embed_text(text, task_type=task_type)

    monkeypatch.setattr(base_embedder, "embed_text", _tracked_embed)

    class _LocalDummySession:
        pass

    rag_svc = HybridRAGService(embedding_provider=base_embedder)
    session = _LocalDummySession()

    shared_query = "How does my Venus-Jupiter period shape career growth? career Venus Jupiter"
    await rag_svc.search_rules(
        session,  # type: ignore[arg-type]
        query=shared_query,
        system="vedic",
        domain="career",
    )
    analog_hits = await rag_svc.search_analog_case_studies(
        session,  # type: ignore[arg-type]
        query=shared_query,
        domain="career",
        limit=2,
        min_similarity=0.35,
    )

    assert len(embed_calls) == 1
    assert domain_queries == ["career", None]
    assert [hit.case_study.id for hit in analog_hits] == [case_high.id]
    assert analog_hits[0].cosine_similarity == pytest.approx(0.82)

    with pytest.raises(ValidationDomainError) as dom_exc:
        await rag_svc.search_analog_case_studies(
            session,  # type: ignore[arg-type]
            query="Career outlook",
            domain="bogus",
        )
    assert dom_exc.value.code == "INVALID_DOMAIN_FILTER"
