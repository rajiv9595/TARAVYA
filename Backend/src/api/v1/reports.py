"""Versioned asynchronous Kundli PDF report & background job endpoints (``/api/v1/``)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, status
from fastapi.responses import JSONResponse, StreamingResponse

from src.api.dependencies import (
    get_current_user,
    get_idempotency_service,
    get_job_service,
)
from src.api.rate_limit import enforce_read_rate_limit, enforce_write_rate_limit
from src.api.schemas.reports import (
    JobAcceptedResponse,
    JobStatusResponse,
    KundliReportRequest,
)
from src.core.logging import get_correlation_id
from src.models.background_job import BackgroundJob
from src.models.user import User
from src.services.idempotency_service import IdempotencyService
from src.services.job_service import JobService

router = APIRouter(tags=["reports"])

_PDF_STREAM_CHUNK_BYTES = 65536


def _to_job_accepted(job: BackgroundJob) -> JobAcceptedResponse:
    return JobAcceptedResponse(
        id=job.id,
        job_type=job.job_type,
        status=job.status,
        profile_id=job.profile_id,
        correlation_id=job.correlation_id,
        status_url=f"/api/v1/jobs/{job.id}",
        download_url=f"/api/v1/reports/{job.id}/download",
        created_at=job.created_at,
    )


def _to_job_status(job: BackgroundJob) -> JobStatusResponse:
    return JobStatusResponse(
        id=job.id,
        job_type=job.job_type,
        status=job.status,
        profile_id=job.profile_id,
        correlation_id=job.correlation_id,
        attempts=job.attempts,
        max_attempts=job.max_attempts,
        result_metadata=job.result_metadata,
        error_message=job.error_message,
        download_url=f"/api/v1/reports/{job.id}/download" if job.status == "completed" else None,
        created_at=job.created_at,
        updated_at=job.updated_at,
        completed_at=job.completed_at,
    )


def _iter_pdf_chunks(data: bytes) -> Iterator[bytes]:
    for offset in range(0, len(data), _PDF_STREAM_CHUNK_BYTES):
        yield data[offset : offset + _PDF_STREAM_CHUNK_BYTES]


@router.post(
    "/reports/kundli",
    response_model=JobAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Enqueue asynchronous Vedic Kundli PDF generation (supports Idempotency-Key)",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def enqueue_kundli_report(
    payload: KundliReportRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    job_service: Annotated[JobService, Depends(get_job_service)],
    idempotency_service: Annotated[IdempotencyService, Depends(get_idempotency_service)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    """Validate BirthProfile ownership and enqueue an ARQ task for Kundli PDF rendering."""

    normalized_key = idempotency_key.strip() if idempotency_key is not None else None
    if normalized_key == "":
        normalized_key = None

    async def _enqueue_action() -> tuple[int, dict[str, Any]]:
        job = await job_service.enqueue_kundli_report(
            profile_id=payload.profile_id,
            vedic_request_payload=payload.model_dump(mode="json", exclude={"profile_id"}),
            user_id=current_user.id,
            correlation_id=get_correlation_id(),
            idempotency_key=normalized_key,
        )
        body = _to_job_accepted(job).model_dump(mode="json")
        return status.HTTP_202_ACCEPTED, body

    if normalized_key is not None:
        status_code, body, replayed = await idempotency_service.execute_idempotent(
            idempotency_key=normalized_key,
            endpoint="POST:/api/v1/reports/kundli",
            actor_scope=f"u:{current_user.id}",
            request_payload=payload.model_dump(mode="json"),
            action=_enqueue_action,
        )
        headers = {"X-Idempotency-Replayed": "true"} if replayed else None
        return JSONResponse(status_code=status_code, content=body, headers=headers)

    status_code, body = await _enqueue_action()
    return JSONResponse(status_code=status_code, content=body)


@router.get(
    "/jobs/{job_id}",
    response_model=JobStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Poll background job status and artifact metadata",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def get_job_status(
    job_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    job_service: Annotated[JobService, Depends(get_job_service)],
) -> JobStatusResponse:
    """Retrieve status, attempts, diagnostics, or artifact metadata for owned ``job_id``."""
    job = await job_service.get_job(job_id, owner_user_id=current_user.id)
    return _to_job_status(job)


@router.get(
    "/reports/{job_id}/download",
    status_code=status.HTTP_200_OK,
    summary="Stream generated Kundli PDF artifact",
    dependencies=[Depends(enforce_read_rate_limit)],
    responses={
        200: {"content": {"application/pdf": {}}, "description": "Generated Kundli PDF document"},
        404: {"description": "Job or persisted PDF artifact not found"},
        409: {"description": "Job has not reached completed state"},
    },
)
async def download_kundli_report(
    job_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    job_service: Annotated[JobService, Depends(get_job_service)],
) -> StreamingResponse:
    """Stream finished Kundli PDF bytes if and only if the owned job completed."""
    job, pdf_bytes = await job_service.read_report_pdf(job_id, owner_user_id=current_user.id)
    headers: dict[str, str] = {
        "Content-Disposition": f'attachment; filename="taravya-kundli-{job.id}.pdf"',
        "Content-Length": str(len(pdf_bytes)),
        "Cache-Control": "private, max-age=300",
    }
    sha256_hex = (job.result_metadata or {}).get("sha256_hex")
    if isinstance(sha256_hex, str) and sha256_hex:
        headers["X-Artifact-SHA256"] = sha256_hex

    return StreamingResponse(
        _iter_pdf_chunks(pdf_bytes),
        media_type="application/pdf",
        headers=headers,
    )
