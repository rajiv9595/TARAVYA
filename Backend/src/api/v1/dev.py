"""Developer Knowledge Vault, Ingestion & Hybrid RAG routes (``/api/v1/dev/*``)."""

from __future__ import annotations

import json
import logging
from typing import Annotated, cast
from uuid import UUID, uuid4

from arq.connections import ArqRedis
from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import ValidationError
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from src.api.dependencies import (
    get_ai_fact_pack_builder,
    get_app_settings,
    get_arq_pool,
    get_current_developer,
    get_db_session,
    get_dev_case_study_service,
    get_dev_knowledge_service,
    get_hybrid_rag_service,
)
from src.api.rate_limit import enforce_read_rate_limit, enforce_write_rate_limit
from src.api.schemas.dev import (
    AstroDomainLiteral,
    AstrologicalRuleResponse,
    AstroSystemLiteral,
    CaseStudyCaptureRequest,
    CaseStudyCreateRequest,
    CaseStudyListResponse,
    CaseStudyPatchRequest,
    CaseStudyResponse,
    CaseStudyStatusLiteral,
    CaseStudySummaryCounts,
    DevAccessResponse,
    IngestionJobListResponse,
    IngestionJobResponse,
    IngestionStatusLiteral,
    RagSearchHitResponse,
    RagSearchRequest,
    RagSearchResponse,
    RuleBulkActionRequest,
    RuleBulkActionResponse,
    RuleCreateRequest,
    RuleListResponse,
    RulePatchRequest,
    RuleStatusLiteral,
    RuleSummaryCounts,
    TextIngestRequest,
)
from src.core.config import Settings
from src.core.exceptions import (
    CacheConnectionError,
    NotFoundError,
    ValidationDomainError,
)
from src.core.logging import get_correlation_id
from src.models.ai_knowledge import AstrologicalRule, CaseStudy, IngestionJob
from src.models.user import User
from src.repositories.job_repo import JobRepository
from src.repositories.rag_repo import IngestionJobRepository
from src.services.ai_fact_pack import AiFactPackBuilder
from src.services.case_study_service import CaseStudyService
from src.services.ingestion_service import MAX_PDF_UPLOAD_BYTES, DevKnowledgeService
from src.services.rag_service import HybridRAGService

logger = logging.getLogger("taravya.dev")

router = APIRouter(
    prefix="/dev",
    tags=["developer"],
    dependencies=[Depends(get_current_developer)],
)


def _to_rule_response(rule: AstrologicalRule) -> AstrologicalRuleResponse:
    return AstrologicalRuleResponse(
        id=rule.id,
        rule_code=rule.rule_code,
        system=cast(AstroSystemLiteral, rule.system),
        domain=cast(AstroDomainLiteral, rule.domain),
        title=rule.title,
        condition_json=dict(rule.condition_json or {}),
        effect_text=rule.effect_text,
        source_book=rule.source_book,
        source_reference=rule.source_reference,
        confidence=float(rule.confidence),
        status=cast(RuleStatusLiteral, rule.status),
        ingestion_job_id=rule.ingestion_job_id,
        embedding_model=rule.embedding_model,
        has_embedding=rule.embedding is not None,
        approved_by_user_id=rule.approved_by_user_id,
        approved_at=rule.approved_at,
        created_at=rule.created_at,
        updated_at=rule.updated_at,
    )


def _to_ingestion_response(job: IngestionJob) -> IngestionJobResponse:
    return IngestionJobResponse(
        id=job.id,
        background_job_id=job.background_job_id,
        source_type="pdf" if job.source_type == "pdf" else "text",
        source_title=job.source_title,
        source_book=job.source_book,
        system=cast(AstroSystemLiteral, job.system),
        default_domain=cast(AstroDomainLiteral, job.default_domain),
        status=cast(IngestionStatusLiteral, job.status),
        chunk_count=int(job.chunk_count),
        extracted_rules_count=int(job.extracted_rules_count),
        error_message=job.error_message,
        metadata_json=dict(job.metadata_json or {}),
        created_at=job.created_at,
        updated_at=job.updated_at,
        completed_at=job.completed_at,
    )


def _to_case_study_response(row: CaseStudy) -> CaseStudyResponse:
    return CaseStudyResponse(
        id=row.id,
        case_code=row.case_code,
        title=row.title,
        system=cast(AstroSystemLiteral, row.system),
        domain=cast(AstroDomainLiteral, row.domain),
        chart_summary_text=row.chart_summary_text,
        question_text=row.question_text,
        ai_draft_text=row.ai_draft_text,
        expert_correction_text=row.expert_correction_text,
        outcome_notes=row.outcome_notes,
        rating=row.rating,
        signatures_json=dict(row.signatures_json or {}),
        source_reference=row.source_reference,
        status=cast(CaseStudyStatusLiteral, row.status),
        embedding_model=row.embedding_model,
        has_embedding=row.embedding is not None,
        source_session_id=row.source_session_id,
        source_message_id=row.source_message_id,
        approved_by_user_id=row.approved_by_user_id,
        approved_at=row.approved_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get(
    "/access",
    response_model=DevAccessResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify caller developer role / allowlist status for /dev route guard",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def check_dev_access(
    developer: Annotated[User, Depends(get_current_developer)],
) -> DevAccessResponse:
    """Confirm developer access cleanly for frontend UI routing."""
    reason = "developer_role" if developer.role == "developer" else "allowlisted_email"
    return DevAccessResponse(
        authorized=True,
        user_id=developer.id,
        email=developer.email,
        role=developer.role,
        auth_reason=reason,
    )


@router.get(
    "/rules",
    response_model=RuleListResponse,
    status_code=status.HTTP_200_OK,
    summary="List curated and pending-review astrological rules",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def list_rules(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    knowledge_service: Annotated[DevKnowledgeService, Depends(get_dev_knowledge_service)],
    rule_status: Annotated[RuleStatusLiteral | None, Query(alias="status")] = None,
    system: AstroSystemLiteral | None = None,
    domain: AstroDomainLiteral | None = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RuleListResponse:
    """Return paginated knowledge vault rules filtered by moderation status, system, or domain."""
    rows, total, counts = await knowledge_service.list_rules(
        session,
        status=rule_status,
        system=system,
        domain=domain,
        search=search,
        limit=limit,
        offset=offset,
    )
    return RuleListResponse(
        items=[_to_rule_response(item) for item in rows],
        total=total,
        limit=limit,
        offset=offset,
        summary=RuleSummaryCounts(
            total=counts.get("total", 0),
            approved=counts.get("approved", 0),
            pending_review=counts.get("pending_review", 0),
            rejected=counts.get("rejected", 0),
            indexed_approved=counts.get("indexed_approved", 0),
        ),
    )


@router.post(
    "/rules",
    response_model=AstrologicalRuleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Manually insert an atomic astrological rule",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def create_rule(
    payload: RuleCreateRequest,
    developer: Annotated[User, Depends(get_current_developer)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    knowledge_service: Annotated[DevKnowledgeService, Depends(get_dev_knowledge_service)],
) -> AstrologicalRuleResponse:
    """Insert a manual rule, indexing its 768-dim vector immediately when approved."""
    rule = await knowledge_service.create_rule(
        session,
        actor_user_id=developer.id,
        rule_code=payload.rule_code,
        system=payload.system,
        domain=payload.domain,
        title=payload.title,
        condition_json=payload.condition_json,
        effect_text=payload.effect_text,
        source_book=payload.source_book,
        source_reference=payload.source_reference,
        confidence=payload.confidence,
        status=payload.status,
    )
    await session.commit()
    return _to_rule_response(rule)


@router.patch(
    "/rules/{rule_id}",
    response_model=AstrologicalRuleResponse,
    status_code=status.HTTP_200_OK,
    summary="Edit, approve, or reject an astrological rule (auto-indexes embedding on approval)",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def patch_rule(
    rule_id: UUID,
    payload: RulePatchRequest,
    developer: Annotated[User, Depends(get_current_developer)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    knowledge_service: Annotated[DevKnowledgeService, Depends(get_dev_knowledge_service)],
) -> AstrologicalRuleResponse:
    """Update rule fields or moderation status, atomically embedding before commit on approval."""
    rule = await knowledge_service.update_rule(
        session,
        rule_id=rule_id,
        actor_user_id=developer.id,
        status=payload.status,
        system=payload.system,
        domain=payload.domain,
        title=payload.title,
        condition_json=payload.condition_json,
        effect_text=payload.effect_text,
        source_book=payload.source_book,
        source_reference=payload.source_reference,
        confidence=payload.confidence,
    )
    await session.commit()
    return _to_rule_response(rule)


@router.post(
    "/rules/bulk",
    response_model=RuleBulkActionResponse,
    status_code=status.HTTP_200_OK,
    summary="Bulk approve (with vector indexing), reject, or delete Knowledge Vault rules",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def bulk_rules_action(
    payload: RuleBulkActionRequest,
    developer: Annotated[User, Depends(get_current_developer)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    knowledge_service: Annotated[DevKnowledgeService, Depends(get_dev_knowledge_service)],
) -> RuleBulkActionResponse:
    """Apply a single bulk approve, reject, or delete operation across selected or filtered rules."""
    affected, embedded, counts = await knowledge_service.bulk_moderate_or_delete_rules(
        session,
        actor_user_id=developer.id,
        action=payload.action,
        rule_ids=payload.rule_ids,
        apply_to_filter=payload.apply_to_filter,
        status=payload.status,
        system=payload.system,
        domain=payload.domain,
        search=payload.search,
    )
    await session.commit()
    return RuleBulkActionResponse(
        action=payload.action,
        affected_count=affected,
        embedded_count=embedded,
        summary=RuleSummaryCounts(
            total=counts.get("total", 0),
            approved=counts.get("approved", 0),
            pending_review=counts.get("pending_review", 0),
            rejected=counts.get("rejected", 0),
            indexed_approved=counts.get("indexed_approved", 0),
        ),
    )


@router.get(
    "/ingest",
    response_model=IngestionJobListResponse,
    status_code=status.HTTP_200_OK,
    summary="List recent knowledge ingestion jobs",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def list_ingestion_jobs(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> IngestionJobListResponse:
    """List recent asynchronous PDF/text extraction runs."""
    repo = IngestionJobRepository(session)
    rows, total = await repo.list_recent(limit=limit, offset=offset)
    return IngestionJobListResponse(
        items=[_to_ingestion_response(item) for item in rows],
        total=total,
    )


@router.post(
    "/ingest",
    response_model=IngestionJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit classical text JSON or multipart PDF (<= 10 MB, <= 150 pages) for ARQ rule extraction",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def enqueue_ingestion(
    request: Request,
    developer: Annotated[User, Depends(get_current_developer)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    knowledge_service: Annotated[DevKnowledgeService, Depends(get_dev_knowledge_service)],
    arq_pool: Annotated[ArqRedis | None, Depends(get_arq_pool)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    """Validate classical text or PDF upload, persist ledger, and enqueue ARQ extraction task."""
    _ = settings
    cleaned_idem_key = idempotency_key.strip() if idempotency_key is not None else None
    if cleaned_idem_key == "":
        cleaned_idem_key = None
    if cleaned_idem_key is not None and len(cleaned_idem_key) > 128:
        raise ValidationDomainError(
            "Idempotency-Key header must not exceed 128 characters.",
            code="INVALID_IDEMPOTENCY_KEY",
        )

    content_type = request.headers.get("content-type", "").lower()
    source_type: str
    source_title: str
    source_book: str
    system: str
    default_domain: str
    raw_text: str | None = None
    pdf_bytes: bytes | None = None
    filename: str | None = None

    if "application/json" in content_type:
        try:
            raw_json = await request.json()
            parsed = TextIngestRequest.model_validate(raw_json)
        except json.JSONDecodeError as exc:
            raise ValidationDomainError(
                "Invalid JSON body supplied to ingestion endpoint.",
                code="INVALID_JSON_PAYLOAD",
            ) from exc
        except ValidationError as exc:
            raise ValidationDomainError(
                "Invalid ingestion text payload.",
                code="INVALID_INGESTION_PAYLOAD",
                details={"errors": exc.errors()},
            ) from exc
        source_type = "text"
        source_title = parsed.source_title
        source_book = parsed.source_book
        system = parsed.system
        default_domain = parsed.default_domain
        raw_text = parsed.raw_text

    elif "multipart/form-data" in content_type:
        form = await request.form()
        uploaded = form.get("file")
        source_title = str(form.get("source_title") or "").strip()
        source_book = str(form.get("source_book") or "").strip()
        system = str(form.get("system") or "vedic").strip().lower()
        default_domain = str(form.get("default_domain") or "general").strip().lower()

        if isinstance(uploaded, UploadFile):
            try:
                filename = uploaded.filename or "uploaded.pdf"
                chunk = await uploaded.read(MAX_PDF_UPLOAD_BYTES + 1)
                if len(chunk) > MAX_PDF_UPLOAD_BYTES:
                    raise ValidationDomainError(
                        f"PDF exceeds maximum allowed size of {MAX_PDF_UPLOAD_BYTES // (1024 * 1024)} MB.",
                        code="PDF_TOO_LARGE",
                    )
                pdf_bytes = chunk
                source_type = "pdf"
                if not source_title:
                    source_title = filename.rsplit(".", 1)[0][:240]
            finally:
                await uploaded.close()
        else:
            raw_text = str(form.get("raw_text") or "")
            source_type = "text"
    else:
        raise ValidationDomainError(
            "Content-Type must be application/json or multipart/form-data.",
            code="UNSUPPORTED_CONTENT_TYPE",
        )

    if arq_pool is None:
        raise CacheConnectionError(
            "Background worker queue is unavailable for asynchronous ingestion.",
            code="QUEUE_UNAVAILABLE",
        )

    correlation_id = get_correlation_id()
    ingestion_job_id = uuid4()
    effective_idempotency_key = cleaned_idem_key or f"ingest:{ingestion_job_id}"
    bg_job = await JobRepository(session).create(
        job_type="ingest_knowledge_source",
        user_id=developer.id,
        correlation_id=correlation_id,
        idempotency_key=effective_idempotency_key,
    )
    ingestion_job = await knowledge_service.create_text_or_pdf_ingestion(
        session,
        ingestion_job_id=ingestion_job_id,
        created_by_user_id=developer.id,
        source_type=source_type,
        source_title=source_title,
        source_book=source_book,
        system=system,
        default_domain=default_domain,
        raw_text=raw_text,
        pdf_bytes=pdf_bytes,
        filename=filename,
        background_job_id=bg_job.id,
    )
    await session.commit()

    try:
        await arq_pool.enqueue_job(
            "ingest_knowledge_source_task",
            str(bg_job.id),
            str(ingestion_job.id),
            correlation_id,
            _job_id=str(bg_job.id),
        )
    except (RedisError, OSError) as exc:
        err_msg = f"Failed to enqueue ingestion task: {type(exc).__name__}"
        await IngestionJobRepository(session).mark_failed(
            ingestion_job.id,
            error_message=err_msg,
        )
        await JobRepository(session).mark_failed(bg_job.id, error_message=err_msg)
        await session.commit()
        raise CacheConnectionError(
            "Background worker queue is unavailable for asynchronous ingestion.",
            code="QUEUE_UNAVAILABLE",
        ) from exc

    body = _to_ingestion_response(ingestion_job).model_dump(mode="json")
    return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content=body)


@router.get(
    "/ingest/{job_id}",
    response_model=IngestionJobResponse,
    status_code=status.HTTP_200_OK,
    summary="Poll knowledge ingestion job status and extraction counts",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def get_ingestion_job(
    job_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> IngestionJobResponse:
    """Return status and extraction summary for an ingestion job ID."""
    job = await IngestionJobRepository(session).get_by_id(job_id)
    if job is None:
        raise NotFoundError(
            f"Ingestion job {job_id} was not found.",
            code="INGESTION_JOB_NOT_FOUND",
            details={"ingestion_job_id": str(job_id)},
        )
    return _to_ingestion_response(job)


@router.post(
    "/rag/search",
    response_model=RagSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute Hybrid RAG diagnostic query (pgvector HNSW cosine + TSVECTOR + RRF)",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def search_rag(
    payload: RagSearchRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    rag_service: Annotated[HybridRAGService, Depends(get_hybrid_rag_service)],
) -> RagSearchResponse:
    """Run live Hybrid RAG retrieval and expose dense, sparse, and RRF rank diagnostics."""
    result = await rag_service.search_rules(
        session,
        query=payload.query,
        system=payload.system,
        domain=payload.domain,
        limit=payload.limit,
        rrf_k=payload.rrf_k,
    )
    return RagSearchResponse(
        query=result.query,
        system_filter=cast(AstroSystemLiteral | None, result.system_filter),
        domain_filter=cast(AstroDomainLiteral | None, result.domain_filter),
        rrf_k=result.rrf_k,
        embedding_model=result.embedding_model,
        dense_candidate_count=result.dense_candidate_count,
        sparse_candidate_count=result.sparse_candidate_count,
        embed_latency_ms=result.embed_latency_ms,
        dense_latency_ms=result.dense_latency_ms,
        sparse_latency_ms=result.sparse_latency_ms,
        total_latency_ms=result.total_latency_ms,
        hits=[
            RagSearchHitResponse(
                rule=_to_rule_response(hit.rule),
                rrf_score=round(hit.rrf_score, 6),
                dense_rank=hit.dense_rank,
                sparse_rank=hit.sparse_rank,
                dense_similarity=round(hit.dense_similarity, 4)
                if hit.dense_similarity is not None
                else None,
                sparse_bm25_score=round(hit.sparse_bm25_score, 4)
                if hit.sparse_bm25_score is not None
                else None,
            )
            for hit in result.hits
        ],
    )


@router.post(
    "/case-studies/capture",
    response_model=CaseStudyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Capture and PII-strip an owned AI consultation turn into Practice Vault",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def capture_case_study(
    payload: CaseStudyCaptureRequest,
    developer: Annotated[User, Depends(get_current_developer)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    case_service: Annotated[CaseStudyService, Depends(get_dev_case_study_service)],
    fact_pack_builder: Annotated[AiFactPackBuilder, Depends(get_ai_fact_pack_builder)],
) -> JSONResponse:
    """Capture a chat turn into Practice Vault strictly after PII scrubbing (idempotent)."""
    row, created_newly = await case_service.capture_from_chat_message(
        session,
        chat_session_id=payload.session_id,
        assistant_message_id=payload.message_id,
        developer_user_id=developer.id,
        developer_email=developer.email,
        fact_pack_builder=fact_pack_builder,
    )
    if created_newly:
        await session.commit()
    body = _to_case_study_response(row).model_dump(mode="json")
    return JSONResponse(
        status_code=status.HTTP_201_CREATED if created_newly else status.HTTP_200_OK,
        content=body,
    )


@router.post(
    "/case-studies",
    response_model=CaseStudyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Manually insert an anonymized Practice Vault case study",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def create_case_study(
    payload: CaseStudyCreateRequest,
    developer: Annotated[User, Depends(get_current_developer)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    case_service: Annotated[CaseStudyService, Depends(get_dev_case_study_service)],
) -> CaseStudyResponse:
    """Create a manual case study, indexing its 768-dim vector immediately if approved."""
    row = await case_service.create_manual_case_study(
        session,
        actor_user_id=developer.id,
        case_code=payload.case_code,
        title=payload.title,
        system=payload.system,
        domain=payload.domain,
        chart_summary_text=payload.chart_summary_text,
        question_text=payload.question_text,
        ai_draft_text=payload.ai_draft_text,
        expert_correction_text=payload.expert_correction_text,
        outcome_notes=payload.outcome_notes,
        rating=payload.rating,
        signatures_json=payload.signatures_json,
        source_reference=payload.source_reference,
        status=payload.status,
    )
    await session.commit()
    return _to_case_study_response(row)


@router.get(
    "/case-studies",
    response_model=CaseStudyListResponse,
    status_code=status.HTTP_200_OK,
    summary="List anonymized Practice Vault case studies with workflow counters",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def list_case_studies(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    case_service: Annotated[CaseStudyService, Depends(get_dev_case_study_service)],
    case_status: Annotated[CaseStudyStatusLiteral | None, Query(alias="status")] = None,
    system: AstroSystemLiteral | None = None,
    domain: AstroDomainLiteral | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CaseStudyListResponse:
    """List Practice Vault case studies filtered by status, system, or domain."""
    rows, total, counts = await case_service.list_case_studies(
        session,
        status=case_status,
        system=system,
        domain=domain,
        limit=limit,
        offset=offset,
    )
    return CaseStudyListResponse(
        items=[_to_case_study_response(item) for item in rows],
        total=total,
        limit=limit,
        offset=offset,
        summary=CaseStudySummaryCounts(
            total=counts.get("total", 0),
            draft=counts.get("draft", 0),
            approved=counts.get("approved", 0),
            archived=counts.get("archived", 0),
            indexed_approved=counts.get("indexed_approved", 0),
            dpo_ready=counts.get("dpo_ready", 0),
        ),
    )


@router.get(
    "/case-studies/export/dpo",
    status_code=status.HTTP_200_OK,
    summary="Export curated Practice Vault preference pairs as downloadable JSONL",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def export_case_studies_dpo(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    case_service: Annotated[CaseStudyService, Depends(get_dev_case_study_service)],
    case_status: Annotated[CaseStudyStatusLiteral, Query(alias="status")] = "approved",
    domain: AstroDomainLiteral | None = None,
) -> StreamingResponse:
    """Stream curated DPO preference pairs (``prompt``, ``chosen``, ``rejected``, ``metadata``)."""
    lines = await case_service.export_dpo_jsonl(
        session,
        status=case_status,
        domain=domain,
    )
    payload_bytes = ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")
    return StreamingResponse(
        iter([payload_bytes]),
        media_type="application/x-ndjson",
        headers={
            "Content-Disposition": 'attachment; filename="taravya_dpo_dataset.jsonl"',
            "X-DPO-Record-Count": str(len(lines)),
        },
    )


@router.patch(
    "/case-studies/{case_study_id}",
    response_model=CaseStudyResponse,
    status_code=status.HTTP_200_OK,
    summary="Edit expert correction, rating, outcome notes, or approve/archive case study",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def patch_case_study(
    case_study_id: UUID,
    payload: CaseStudyPatchRequest,
    developer: Annotated[User, Depends(get_current_developer)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    case_service: Annotated[CaseStudyService, Depends(get_dev_case_study_service)],
) -> CaseStudyResponse:
    """Update a case study and atomically index or clear its vector embedding."""
    row = await case_service.update_case_study(
        session,
        case_study_id=case_study_id,
        actor_user_id=developer.id,
        status=payload.status,
        system=payload.system,
        domain=payload.domain,
        title=payload.title,
        chart_summary_text=payload.chart_summary_text,
        question_text=payload.question_text,
        ai_draft_text=payload.ai_draft_text,
        expert_correction_text=payload.expert_correction_text,
        outcome_notes=payload.outcome_notes,
        rating=payload.rating,
        source_reference=payload.source_reference,
    )
    await session.commit()
    return _to_case_study_response(row)
