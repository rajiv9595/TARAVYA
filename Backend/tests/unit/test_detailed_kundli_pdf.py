"""Reject incomplete or internally inconsistent detailed report snapshots."""

from copy import deepcopy
from datetime import date, time
from typing import Any

import pytest
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.types import GeoLocation
from src.astro_engine.vedic.chart import compute_vedic_chart
from src.astro_engine.vedic.config import VedicConfig
from src.services.detailed_kundli_pdf import validate_snapshot
from src.services.serializers import serialize_astro_payload


@pytest.fixture(scope="module")
def snapshot(ephemeris_engine: EphemerisEngine) -> dict[str, Any]:
    return serialize_astro_payload(
        compute_vedic_chart(
            local_date=date(2005, 8, 17),
            local_time=time(0, 2),
            location=GeoLocation(latitude=16.9341, longitude=81.9552),
            config=VedicConfig.parashari_reference(),
            engine=ephemeris_engine,
            iana_timezone="Asia/Kolkata",
            vimshottari_max_level=3,
        )
    )


def test_complete_snapshot_is_accepted(snapshot: dict[str, Any]) -> None:
    validate_snapshot(snapshot)


@pytest.mark.parametrize(
    "defect",
    [
        "missing_chart",
        "missing_planet",
        "wrong_house",
        "dasha_depth",
        "dasha_gap",
        "truncated_cycle",
        "strength_total",
        "bav_total",
        "sav_total",
    ],
)
def test_invalid_snapshot_is_rejected(snapshot: dict[str, Any], defect: str) -> None:
    payload = deepcopy(snapshot)
    match defect:
        case "missing_chart":
            del payload["vargas"]["D60"]
        case "missing_planet":
            del payload["planets"]["moon"]
        case "wrong_house":
            payload["vargas"]["D9"]["planets"]["moon"]["whole_sign_house"] = 0
        case "dasha_depth":
            payload["vimshottari"]["mahadashas"][0]["sub_periods"][0]["sub_periods"] = []
        case "dasha_gap":
            payload["vimshottari"]["mahadashas"][1]["start_utc"] = "2050-01-01T00:00:00+00:00"
        case "truncated_cycle":
            payload["vimshottari"]["mahadashas"].pop()
        case "strength_total":
            payload["shadbala"]["planets"]["sun"]["total_virupas"] += 1
        case "bav_total":
            payload["ashtakavarga"]["planet_bavs"]["sun"]["bindus_by_sign"][0] += 1
        case "sav_total":
            payload["ashtakavarga"]["sav_by_sign"][0] += 1
    with pytest.raises(ValueError):
        validate_snapshot(payload)


@pytest.mark.asyncio
async def test_pdf_job_upgrades_default_dasha_depth(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock
    from uuid import uuid4

    from src.workers import tasks

    profile = SimpleNamespace(id=uuid4())
    repository = SimpleNamespace(get_by_id=AsyncMock(return_value=profile))
    envelope = SimpleNamespace(
        payload={"snapshot": "test"},
        ayanamsa="lahiri",
        house_system="whole_sign",
        node_type="mean",
        engine_version="test",
        snapshot_id=uuid4(),
    )
    chart_service = SimpleNamespace(compute_vedic=AsyncMock(return_value=envelope))
    renderer = Mock()
    renderer.render.return_value = b"report-pdf"
    stored = SimpleNamespace(
        storage_key="report.pdf", content_type="application/pdf", size_bytes=10, sha256_hex="digest"
    )
    storage = SimpleNamespace(save_bytes=AsyncMock(return_value=stored))

    async def run_work(_ctx: Any, **kwargs: Any) -> dict[str, Any]:
        result: dict[str, Any] = await kwargs["work_fn"](None)
        return result

    monkeypatch.setattr(tasks, "_run_with_dlq", run_work)
    monkeypatch.setattr(tasks, "BirthProfileRepository", lambda session: repository)
    monkeypatch.setattr(tasks, "ChartService", lambda **kwargs: chart_service)
    context = {
        "ephemeris": None,
        "redis": None,
        "settings": None,
        "storage": storage,
        "pdf_generator": renderer,
        "compute_semaphore": None,
    }
    result = await tasks.generate_kundli_pdf_task(context, str(uuid4()), str(profile.id), {})
    assert chart_service.compute_vedic.await_args.kwargs["vimshottari_max_level"] == 3
    assert renderer.render.call_args.kwargs["chart_payload"] is envelope.payload
    assert storage.save_bytes.await_args.kwargs["data"] == b"report-pdf"
    assert result["snapshot_id"] == str(envelope.snapshot_id)
