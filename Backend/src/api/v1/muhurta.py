"""Authenticated Muhurta Shastra search & Sumuhurtam Patrika PDF endpoints (``/api/v1/muhurta``)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import StreamingResponse

from src.api.dependencies import get_current_user, get_muhurta_service
from src.api.rate_limit import enforce_write_rate_limit
from src.api.schemas.muhurta import (
    MuhurtaSearchRequest,
    MuhurtaSearchResponse,
    PatrikaPdfRequest,
)
from src.models.user import User
from src.services.muhurta_service import MuhurtaService

router = APIRouter(prefix="/muhurta", tags=["muhurta"])

_PDF_STREAM_CHUNK_BYTES = 65536


def _iter_pdf_chunks(data: bytes) -> Iterator[bytes]:
    for offset in range(0, len(data), _PDF_STREAM_CHUNK_BYTES):
        yield data[offset : offset + _PDF_STREAM_CHUNK_BYTES]


@router.post(
    "/search",
    response_model=MuhurtaSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Search deterministic 6-layer Sumuhurtam electional windows",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def search_muhurta_endpoint(
    payload: MuhurtaSearchRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    muhurta_service: Annotated[MuhurtaService, Depends(get_muhurta_service)],
) -> dict[str, Any]:
    """Compute 6-layer Sumuhurtam windows, 4-tier verdicts, daily overview & Kundli snapshots."""
    result = await muhurta_service.search_muhurta(
        event_type=payload.event_type,
        from_date=payload.from_date,
        to_date=payload.to_date,
        profile_id=payload.profile_id,
        secondary_profile_id=payload.secondary_profile_id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        iana_timezone=payload.iana_timezone,
        location_name=payload.location_name,
        ayanamsa=payload.ayanamsa,
        daytime_only=payload.daytime_only,
        min_window_minutes=payload.min_window_minutes,
        include_caution_windows=payload.include_caution_windows,
        include_rejected_windows=payload.include_rejected_windows,
        primary_partner_role=payload.primary_partner_role,
        strictness_mode=payload.strictness_mode,
        methodology_id=payload.methodology_id,
        house_entry_type=payload.house_entry_type,
        door_facing=payload.door_facing,
        mode=payload.mode,
        owner_user_id=current_user.id,
    )
    response.headers["ETag"] = str(result["etag"])
    response.headers["X-Cache-Status"] = str(result["cache_status"])
    return result


@router.post(
    "/patrika-pdf",
    status_code=status.HTTP_200_OK,
    summary="Render server-verified Turmeric-Cornered Sumuhurtam Patrika PDF",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def generate_muhurta_patrika_pdf_endpoint(
    payload: PatrikaPdfRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    muhurta_service: Annotated[MuhurtaService, Depends(get_muhurta_service)],
) -> StreamingResponse:
    """Re-verify selected window server-side and stream ceremonial Patrika A4 PDF bytes."""
    pdf_bytes, filename = await muhurta_service.generate_patrika_pdf(
        event_type=payload.event_type,
        start_utc=payload.start_utc,
        end_utc=payload.end_utc,
        profile_id=payload.profile_id,
        secondary_profile_id=payload.secondary_profile_id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        iana_timezone=payload.iana_timezone,
        location_name=payload.location_name,
        ayanamsa=payload.ayanamsa,
        script=payload.script,
        chart_style=payload.chart_style,
        primary_partner_role=payload.primary_partner_role,
        strictness_mode=payload.strictness_mode,
        methodology_id=payload.methodology_id,
        house_entry_type=payload.house_entry_type,
        door_facing=payload.door_facing,
        owner_user_id=current_user.id,
    )
    return StreamingResponse(
        _iter_pdf_chunks(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(pdf_bytes)),
            "Cache-Control": "private, max-age=300",
        },
    )
