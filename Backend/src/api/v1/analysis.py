"""Authenticated AI-Readiness deterministic chart endpoints (Varshaphal, Prashna, Doshas)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from src.api.dependencies import get_ai_analysis_service, get_current_user
from src.api.rate_limit import enforce_write_rate_limit
from src.api.schemas.analysis import (
    DoshasAndRemediesRequest,
    PrashnaRequest,
    VarshaphalRequest,
)
from src.api.schemas.charts import ChartResponse
from src.api.v1.charts import _to_response
from src.models.user import User
from src.services.ai_analysis_service import AIAnalysisService

router = APIRouter(tags=["ai-readiness"])


@router.post(
    "/charts/varshaphal",
    response_model=ChartResponse,
    status_code=status.HTTP_200_OK,
    summary="Compute Tajika Varshaphal (Annual Solar Return) on an owned BirthProfile",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def compute_varshaphal_endpoint(
    payload: VarshaphalRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    analysis_service: Annotated[AIAnalysisService, Depends(get_ai_analysis_service)],
) -> ChartResponse:
    """Compute exact Solar Return UTC, Muntha, Varsheshwar, Mudda Dasha, Yogas & Sahams."""
    envelope = await analysis_service.compute_varshaphal(
        profile_id=payload.profile_id,
        varsha_year=payload.varsha_year,
        varsha_latitude=payload.varsha_latitude,
        varsha_longitude=payload.varsha_longitude,
        iana_timezone=payload.iana_timezone,
        ayanamsa=payload.ayanamsa,
        node_type=payload.node_type,
        owner_user_id=current_user.id,
    )
    return _to_response(envelope, response)


@router.post(
    "/charts/prashna",
    response_model=ChartResponse,
    status_code=status.HTTP_200_OK,
    summary="Compute Vedic Prashna & KP 1-249 (or moment) Horary chart",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def compute_prashna_endpoint(
    payload: PrashnaRequest,
    response: Response,
    _current_user: Annotated[User, Depends(get_current_user)],
    analysis_service: Annotated[AIAnalysisService, Depends(get_ai_analysis_service)],
) -> ChartResponse:
    """Compute query-moment Vedic Prashna paired with KP 1-249 Horary or moment KP."""
    envelope = await analysis_service.compute_prashna(
        local_date=payload.local_date,
        local_time=payload.local_time,
        latitude=payload.latitude,
        longitude=payload.longitude,
        iana_timezone=payload.iana_timezone,
        dst_ambiguity_policy=payload.dst_ambiguity_policy,
        ayanamsa=payload.ayanamsa,
        node_type=payload.node_type,
        kp_horary_number=payload.kp_horary_number,
    )
    return _to_response(envelope, response)


@router.post(
    "/charts/analysis/doshas-and-remedies",
    response_model=ChartResponse,
    status_code=status.HTTP_200_OK,
    summary="Evaluate Doshas, 64th Navamsha/22nd Drekkana, Functional Nature & Safe Remedies",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def compute_doshas_and_remedies_endpoint(
    payload: DoshasAndRemediesRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    analysis_service: Annotated[AIAnalysisService, Depends(get_ai_analysis_service)],
) -> ChartResponse:
    """Return full Dosha detector, vulnerability points, Special Points & AI-safe Remedies."""
    envelope = await analysis_service.compute_doshas_and_remedies(
        profile_id=payload.profile_id,
        ayanamsa=payload.ayanamsa,
        node_type=payload.node_type,
        node_dignity_rule=payload.node_dignity_rule,
        owner_user_id=current_user.id,
    )
    return _to_response(envelope, response)
