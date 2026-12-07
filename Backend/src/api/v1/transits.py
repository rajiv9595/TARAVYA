"""Authenticated Gochar Transits snapshot & ingress/station endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from src.api.dependencies import get_current_user, get_transit_service
from src.api.rate_limit import enforce_write_rate_limit
from src.api.schemas.charts import ChartResponse
from src.api.schemas.transits import TransitEventsRequest, TransitSnapshotRequest
from src.api.v1.charts import _to_response
from src.models.user import User
from src.services.transit_service import TransitService

router = APIRouter(prefix="/transits", tags=["transits"])


@router.post(
    "/snapshot",
    response_model=ChartResponse,
    status_code=status.HTTP_200_OK,
    summary="Compute Gochar transit overlay snapshot on an owned BirthProfile",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def compute_transit_snapshot_endpoint(
    payload: TransitSnapshotRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    transit_service: Annotated[TransitService, Depends(get_transit_service)],
) -> ChartResponse:
    """Evaluate transiting planets, Vedha, Kakshya BAV bindus, Sade Sati, and aspects."""
    envelope = await transit_service.compute_snapshot(
        profile_id=payload.profile_id,
        transit_date=payload.transit_date,
        transit_time=payload.transit_time,
        iana_timezone=payload.iana_timezone,
        latitude=payload.latitude,
        longitude=payload.longitude,
        dst_ambiguity_policy=payload.dst_ambiguity_policy,
        ayanamsa=payload.ayanamsa,
        node_type=payload.node_type,
        include_western_aspects=payload.include_western_aspects,
        owner_user_id=current_user.id,
    )
    return _to_response(envelope, response)


@router.post(
    "/events",
    response_model=ChartResponse,
    status_code=status.HTTP_200_OK,
    summary="Find sub-second Rashi/Nakshatra ingresses & Retrograde/Direct stations",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def compute_transit_events_endpoint(
    payload: TransitEventsRequest,
    response: Response,
    _current_user: Annotated[User, Depends(get_current_user)],
    transit_service: Annotated[TransitService, Depends(get_transit_service)],
) -> ChartResponse:
    """Return Redis-cached universal planetary ingresses and stations over a bounded window."""
    envelope = await transit_service.compute_events(
        start_date=payload.start_date,
        end_date=payload.end_date,
        ayanamsa=payload.ayanamsa,
        node_type=payload.node_type,
        bodies=payload.bodies,
        include_rashi_ingress=payload.include_rashi_ingress,
        include_nakshatra_ingress=payload.include_nakshatra_ingress,
        include_retrograde_stations=payload.include_retrograde_stations,
    )
    return _to_response(envelope, response)
