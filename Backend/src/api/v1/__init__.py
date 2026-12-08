"""API v1 router aggregation."""

from __future__ import annotations

from fastapi import APIRouter

from src.api.v1.ai_astrologer import router as ai_astrologer_router
from src.api.v1.analysis import router as analysis_router
from src.api.v1.auth import router as auth_router
from src.api.v1.charts import router as charts_router
from src.api.v1.dev import router as dev_router
from src.api.v1.locations import router as locations_router
from src.api.v1.muhurta import router as muhurta_router
from src.api.v1.profiles import router as profiles_router
from src.api.v1.reports import router as reports_router
from src.api.v1.transits import router as transits_router
from src.api.v1.webhooks import router as webhooks_router

v1_router = APIRouter(prefix="/api/v1")
v1_router.include_router(auth_router)
v1_router.include_router(profiles_router)
v1_router.include_router(charts_router)
v1_router.include_router(dev_router)
v1_router.include_router(analysis_router)
v1_router.include_router(ai_astrologer_router)
v1_router.include_router(locations_router)
v1_router.include_router(reports_router)
v1_router.include_router(muhurta_router)
v1_router.include_router(transits_router)
v1_router.include_router(webhooks_router)

__all__ = ["v1_router"]
