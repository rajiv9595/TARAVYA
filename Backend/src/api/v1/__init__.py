"""API v1 router aggregation."""

from __future__ import annotations

from fastapi import APIRouter

from src.api.v1.charts import router as charts_router
from src.api.v1.profiles import router as profiles_router

v1_router = APIRouter(prefix="/api/v1")
v1_router.include_router(profiles_router)
v1_router.include_router(charts_router)

__all__ = ["v1_router"]
