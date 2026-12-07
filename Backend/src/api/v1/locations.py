"""Authenticated Geoapify + Redis location autocomplete endpoint."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from src.api.dependencies import get_current_user, get_location_service
from src.api.rate_limit import enforce_read_rate_limit
from src.api.schemas.locations import (
    LocationAutocompleteRequest,
    LocationAutocompleteResponse,
)
from src.models.user import User
from src.services.location_service import GeoapifyLocationService

router = APIRouter(prefix="/locations", tags=["locations"])


@router.post(
    "/autocomplete",
    response_model=LocationAutocompleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Search geographic locations via Geoapify Address Autocomplete + Redis L1 cache",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def autocomplete_locations_endpoint(
    payload: LocationAutocompleteRequest,
    response: Response,
    _current_user: Annotated[User, Depends(get_current_user)],
    location_service: Annotated[GeoapifyLocationService, Depends(get_location_service)],
) -> LocationAutocompleteResponse:
    """Return coordinate- and timezone-enriched location suggestions."""
    result = await location_service.autocomplete(payload)
    response.headers["X-Cache-Status"] = result.cache_status
    return result
