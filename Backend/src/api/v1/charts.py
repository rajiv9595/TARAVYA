"""Versioned chart, Panchang, and matchmaking calculation endpoints (``/api/v1/``)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from src.api.dependencies import get_chart_service, get_current_user
from src.api.rate_limit import enforce_write_rate_limit
from src.api.schemas.charts import (
    ChartResponse,
    JaiminiChartRequest,
    KPChartRequest,
    MatchmakingRequest,
    NumerologyChartRequest,
    PanchangRequest,
    VedicChartRequest,
    WesternChartRequest,
)
from src.models.user import User
from src.services.chart_service import ChartComputationEnvelope, ChartService

router = APIRouter(tags=["charts"])


def _to_response(envelope: ChartComputationEnvelope, response: Response) -> ChartResponse:
    response.headers["ETag"] = envelope.etag
    response.headers["Cache-Control"] = "private, max-age=60"
    response.headers["X-Cache-Status"] = envelope.cache_status
    return ChartResponse(
        chart_type=envelope.chart_type,
        engine_version=envelope.engine_version,
        ayanamsa=envelope.ayanamsa,
        house_system=envelope.house_system,
        node_type=envelope.node_type,
        rule_fingerprint=envelope.rule_fingerprint,
        cache_status=envelope.cache_status,
        etag=envelope.etag,
        computed_at=envelope.computed_at,
        snapshot_id=envelope.snapshot_id,
        birth_profile_id=envelope.birth_profile_id,
        payload=envelope.payload,
    )


@router.post(
    "/charts/vedic",
    response_model=ChartResponse,
    status_code=status.HTTP_200_OK,
    summary="Compute or retrieve a versioned Vedic Parashari chart",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def compute_vedic_chart_endpoint(
    payload: VedicChartRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    chart_service: Annotated[ChartService, Depends(get_chart_service)],
) -> ChartResponse:
    """Compute/fetch Vedic chart backed by L1 Redis + L2 PostgreSQL snapshots."""
    envelope = await chart_service.compute_vedic(
        profile_id=payload.profile_id,
        config=payload.to_vedic_config(),
        vimshottari_max_level=payload.vimshottari_max_level,
        owner_user_id=current_user.id,
    )
    return _to_response(envelope, response)


@router.post(
    "/charts/kp",
    response_model=ChartResponse,
    status_code=status.HTTP_200_OK,
    summary="Compute or retrieve a versioned KP (Krishnamurti Paddhati) chart",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def compute_kp_chart_endpoint(
    payload: KPChartRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    chart_service: Annotated[ChartService, Depends(get_chart_service)],
) -> ChartResponse:
    """Compute/fetch KP chart backed by L1 Redis + L2 PostgreSQL snapshots."""
    envelope = await chart_service.compute_kp(
        profile_id=payload.profile_id,
        config=payload.to_kp_config(),
        owner_user_id=current_user.id,
    )
    return _to_response(envelope, response)


@router.post(
    "/charts/jaimini",
    response_model=ChartResponse,
    status_code=status.HTTP_200_OK,
    summary="Compute or retrieve a versioned Jaimini Sutras chart",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def compute_jaimini_chart_endpoint(
    payload: JaiminiChartRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    chart_service: Annotated[ChartService, Depends(get_chart_service)],
) -> ChartResponse:
    """Compute/fetch Jaimini chart backed by L1 Redis + L2 PostgreSQL snapshots."""
    envelope = await chart_service.compute_jaimini(
        profile_id=payload.profile_id,
        config=payload.to_jaimini_config(),
        include_antardasha=payload.include_antardasha,
        owner_user_id=current_user.id,
    )
    return _to_response(envelope, response)


@router.post(
    "/charts/western",
    response_model=ChartResponse,
    status_code=status.HTTP_200_OK,
    summary="Compute or retrieve a versioned Western Tropical chart",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def compute_western_chart_endpoint(
    payload: WesternChartRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    chart_service: Annotated[ChartService, Depends(get_chart_service)],
) -> ChartResponse:
    """Compute/fetch Western Tropical chart backed by L1 Redis + L2 PostgreSQL snapshots."""
    envelope = await chart_service.compute_western(
        profile_id=payload.profile_id,
        config=payload.to_western_config(),
        owner_user_id=current_user.id,
    )
    return _to_response(envelope, response)


@router.post(
    "/charts/numerology",
    response_model=ChartResponse,
    status_code=status.HTTP_200_OK,
    summary="Compute or retrieve a versioned Numerology profile",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def compute_numerology_endpoint(
    payload: NumerologyChartRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    chart_service: Annotated[ChartService, Depends(get_chart_service)],
) -> ChartResponse:
    """Compute/fetch Chaldean or Pythagorean numerology profile."""
    envelope = await chart_service.compute_numerology(
        profile_id=payload.profile_id,
        config=payload.to_numerology_config(),
        target_date=payload.target_date,
        full_name=payload.full_name,
        owner_user_id=current_user.id,
    )
    return _to_response(envelope, response)


@router.post(
    "/panchang",
    response_model=ChartResponse,
    status_code=status.HTTP_200_OK,
    summary="Compute sunrise-anchored Vedic Panchang (profile_id or explicit coordinates)",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def compute_panchang_endpoint(
    payload: PanchangRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    chart_service: Annotated[ChartService, Depends(get_chart_service)],
) -> ChartResponse:
    """Compute Panchang for an owned profile or ad-hoc date/location."""
    if payload.profile_id is not None:
        envelope = await chart_service.compute_panchang_for_profile(
            profile_id=payload.profile_id,
            ayanamsa=payload.ayanamsa,
            node_type=payload.node_type,
            sunrise_convention=payload.sunrise_convention,
            include_almanac=payload.include_almanac,
            owner_user_id=current_user.id,
        )
    else:
        if (
            payload.local_date is None
            or payload.local_time is None
            or payload.latitude is None
            or payload.longitude is None
        ):
            raise ValueError("Missing Panchang coordinates")
        envelope = await chart_service.compute_panchang_adhoc(
            local_date=payload.local_date,
            local_time=payload.local_time,
            latitude=payload.latitude,
            longitude=payload.longitude,
            iana_timezone=payload.iana_timezone,
            dst_ambiguity_policy=payload.dst_ambiguity_policy,
            ayanamsa=payload.ayanamsa,
            node_type=payload.node_type,
            sunrise_convention=payload.sunrise_convention,
            include_almanac=payload.include_almanac,
        )
    return _to_response(envelope, response)


@router.post(
    "/matchmaking",
    response_model=ChartResponse,
    status_code=status.HTTP_200_OK,
    summary="Compute 36-point Ashtakoota + bilateral Manglik compatibility",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def compute_matchmaking_endpoint(
    payload: MatchmakingRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    chart_service: Annotated[ChartService, Depends(get_chart_service)],
) -> ChartResponse:
    """Evaluate Ashtakoota Guna Milan and Manglik Dosha between two owned profiles."""
    envelope = await chart_service.compute_matchmaking(
        bride_profile_id=payload.bride_profile_id,
        groom_profile_id=payload.groom_profile_id,
        ayanamsa=payload.ayanamsa,
        node_type=payload.node_type,
        manglik_config=payload.to_manglik_config(),
        owner_user_id=current_user.id,
    )
    return _to_response(envelope, response)
