"""Unit tests for AI Phase 1 embeddings, Hybrid RAG RRF scoring, PDF extraction & ingestion."""

from __future__ import annotations

import io
import json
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
    build_rule_extractor,
    l2_normalize_vector,
)
from src.models.ai_knowledge import ASTRO_DOMAINS, ASTRO_SYSTEMS, AstrologicalRule, IngestionJob
from src.repositories.rag_repo import AstrologicalRuleRepository, IngestionJobRepository
from src.services.ingestion_service import (
    MAX_PDF_UPLOAD_BYTES,
    DevKnowledgeService,
    chunk_source_text,
    extract_text_from_pdf_bytes,
    sanitize_extracted_text,
)
from src.services.rag_service import compute_rrf_scores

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
