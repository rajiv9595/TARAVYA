"""Unit & API integration tests for Muhurta M2 FastAPI endpoints & multi-script Patrika PDF."""

from __future__ import annotations

import asyncio
import io
import uuid
from collections.abc import AsyncIterator
from datetime import date, time
from pathlib import Path
from typing import Any

import httpx
import pytest
from pypdf import PdfReader
from redis.exceptions import RedisError
from src.api.dependencies import (
    get_app_settings,
    get_compute_semaphore,
    get_current_user,
    get_db_session,
    get_ephemeris_engine,
    get_redis_client,
)
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.versioning import ENGINE_VERSION
from src.core.config import Settings
from src.main import create_app
from src.models.birth_profile import BirthProfile
from src.models.user import User
from src.repositories.profile_repo import BirthProfileRepository

EPHE_DIR = Path(__file__).resolve().parents[2] / "ephe"


class _FakeRepoSession:
    async def flush(self) -> None:
        return None


class _FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.fail_ops: bool = False

    async def get(self, key: str) -> str | None:
        if self.fail_ops:
            raise RedisError("simulated redis read failure")
        return self.store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        _ = ex
        if self.fail_ops:
            raise RedisError("simulated redis write failure")
        self.store[key] = value
        return True

    async def ping(self) -> bool:
        return True


def _unit_settings() -> Settings:
    return Settings(
        _env_file=None,
        env="test",
        database_url="postgresql+asyncpg://test:test@localhost:5432/taravya_test",
        redis_url="redis://localhost:6379/15",
        jwt_secret_key="taravya-unit-test-secret-key-with-sufficient-entropy-012345",
        rate_limit_enabled=False,
        ephe_dir=EPHE_DIR,
    )


def _dummy_user() -> User:
    return User(
        id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        email="muhurta.unit@taravya.in",
        password_hash="not-used",
        role="user",
        is_active=True,
        version=1,
    )


def _sample_profile(
    user_id: uuid.UUID,
    *,
    profile_id: uuid.UUID,
    name: str,
    birth_date: date,
    birth_time: time,
    latitude: float = 17.385,
    longitude: float = 78.4867,
    place_name: str = "Hyderabad, IN",
) -> BirthProfile:
    return BirthProfile(
        id=profile_id,
        user_id=user_id,
        name=name,
        birth_date=birth_date,
        birth_time=birth_time,
        latitude=latitude,
        longitude=longitude,
        iana_timezone="Asia/Kolkata",
        dst_ambiguity_policy="raise",
        place_name=place_name,
    )


def _build_muhurta_test_app(
    ephemeris: EphemerisEngine,
    monkeypatch: pytest.MonkeyPatch,
    *,
    fake_redis: _FakeRedis,
    owned_profiles: dict[uuid.UUID, BirthProfile],
    user: User,
) -> Any:
    settings = _unit_settings()
    app = create_app(settings)

    async def _get_by_id(
        _self: Any,
        profile_id: uuid.UUID,
        *,
        owner_user_id: uuid.UUID | None = None,
    ) -> BirthProfile | None:
        found = owned_profiles.get(profile_id)
        if found is None:
            return None
        if owner_user_id is not None and found.user_id != owner_user_id:
            return None
        return found

    monkeypatch.setattr(BirthProfileRepository, "get_by_id", _get_by_id)

    async def _fake_db() -> AsyncIterator[Any]:
        yield _FakeRepoSession()

    sem = asyncio.Semaphore(4)
    app.dependency_overrides[get_app_settings] = lambda: settings
    app.dependency_overrides[get_db_session] = _fake_db
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_redis_client] = lambda: fake_redis
    app.dependency_overrides[get_ephemeris_engine] = lambda: ephemeris
    app.dependency_overrides[get_compute_semaphore] = lambda: sem
    return app


def _collect_embedded_basefonts(reader: PdfReader) -> list[str]:
    page = reader.pages[0]
    resources = page.get("/Resources")
    if resources is None:
        return []
    fonts = resources.get("/Font")
    if fonts is None:
        return []
    basefonts: list[str] = []
    for font_ref in fonts.values():
        font_obj = font_ref.get_object()
        basefont = font_obj.get("/BaseFont")
        if basefont is not None:
            basefonts.append(str(basefont))
    return basefonts


@pytest.mark.unit
@pytest.mark.asyncio
async def test_muhurta_auth_idor_and_request_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enforce 401 auth, 404 profile IDOR, and 422 schema bounds on Muhurta routes."""
    eng = EphemerisEngine(EPHE_DIR)
    user = _dummy_user()
    p1_id = uuid.UUID("22222222-2222-2222-2222-222222222222")
    other_user_id = uuid.UUID("99999999-9999-9999-9999-999999999999")
    foreign_id = uuid.UUID("88888888-8888-8888-8888-888888888888")

    owned = {
        p1_id: _sample_profile(
            user.id,
            profile_id=p1_id,
            name="Aarav Sharma",
            birth_date=date(1995, 5, 14),
            birth_time=time(8, 30, 0),
        ),
        foreign_id: _sample_profile(
            other_user_id,
            profile_id=foreign_id,
            name="Foreign User Profile",
            birth_date=date(1997, 8, 20),
            birth_time=time(14, 15, 0),
        ),
    }
    app = _build_muhurta_test_app(
        eng,
        monkeypatch,
        fake_redis=_FakeRedis(),
        owned_profiles=owned,
        user=user,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. IDOR on primary profile_id and secondary_profile_id
        r_idor_primary = await client.post(
            "/api/v1/muhurta/search",
            json={
                "event_type": "new_vehicle",
                "from_date": "2026-05-14",
                "to_date": "2026-05-15",
                "profile_id": str(foreign_id),
            },
        )
        assert r_idor_primary.status_code == 404
        assert r_idor_primary.json()["error"]["code"] == "PROFILE_NOT_FOUND"

        r_idor_secondary = await client.post(
            "/api/v1/muhurta/search",
            json={
                "event_type": "marriage",
                "from_date": "2026-05-14",
                "to_date": "2026-05-15",
                "profile_id": str(p1_id),
                "secondary_profile_id": str(foreign_id),
            },
        )
        assert r_idor_secondary.status_code == 404
        assert r_idor_secondary.json()["error"]["code"] == "PROFILE_NOT_FOUND"

        r_pdf_idor = await client.post(
            "/api/v1/muhurta/patrika-pdf",
            json={
                "event_type": "marriage",
                "start_utc": "2026-05-14T04:00:00Z",
                "end_utc": "2026-05-14T05:00:00Z",
                "profile_id": str(p1_id),
                "secondary_profile_id": str(foreign_id),
            },
        )
        assert r_pdf_idor.status_code == 404
        assert r_pdf_idor.json()["error"]["code"] == "PROFILE_NOT_FOUND"

        # 2. Request validation errors (422)
        invalid_payloads: list[tuple[str, dict[str, Any]]] = [
            (
                "/api/v1/muhurta/search",
                {
                    "event_type": "general_auspicious",
                    "from_date": "2026-05-20",
                    "to_date": "2026-05-14",
                    "latitude": 17.385,
                    "longitude": 78.4867,
                },
            ),
            (
                "/api/v1/muhurta/search",
                {
                    "event_type": "general_auspicious",
                    "from_date": "2026-05-01",
                    "to_date": "2026-07-15",
                    "latitude": 17.385,
                    "longitude": 78.4867,
                },
            ),
            (
                "/api/v1/muhurta/search",
                {
                    "event_type": "general_auspicious",
                    "from_date": "2026-05-14",
                    "to_date": "2026-05-15",
                    "ayanamsa": "tropical",
                    "latitude": 17.385,
                    "longitude": 78.4867,
                },
            ),
            (
                "/api/v1/muhurta/search",
                {
                    "event_type": "general_auspicious",
                    "from_date": "2026-05-14",
                    "to_date": "2026-05-15",
                },
            ),
            (
                "/api/v1/muhurta/search",
                {
                    "event_type": "marriage",
                    "from_date": "2026-05-14",
                    "to_date": "2026-05-15",
                    "profile_id": str(p1_id),
                    "secondary_profile_id": str(p1_id),
                },
            ),
            (
                "/api/v1/muhurta/patrika-pdf",
                {
                    "event_type": "general_auspicious",
                    "start_utc": "2026-05-14T04:00:00",
                    "end_utc": "2026-05-14T05:00:00",
                    "latitude": 17.385,
                    "longitude": 78.4867,
                },
            ),
            (
                "/api/v1/muhurta/patrika-pdf",
                {
                    "event_type": "general_auspicious",
                    "start_utc": "2026-05-14T04:00:00Z",
                    "end_utc": "2026-05-14T05:00:00Z",
                    "latitude": 17.385,
                    "longitude": 78.4867,
                    "script": "ta",
                },
            ),
            (
                "/api/v1/muhurta/search",
                {
                    "event_type": "marriage",
                    "from_date": "2026-05-14",
                    "to_date": "2026-05-15",
                    "latitude": 17.385,
                    "longitude": 78.4867,
                    "primary_partner_role": "invalid_role",
                },
            ),
        ]
        for path, body in invalid_payloads:
            resp = await client.post(path, json=body)
            assert resp.status_code == 422, f"Expected 422 for {path}: {body}"

        # 3. Unauthenticated -> 401
        app.dependency_overrides.pop(get_current_user, None)
        r_unauth_search = await client.post(
            "/api/v1/muhurta/search",
            json={
                "event_type": "new_vehicle",
                "from_date": "2026-05-14",
                "to_date": "2026-05-15",
                "latitude": 17.385,
                "longitude": 78.4867,
            },
        )
        assert r_unauth_search.status_code == 401
        r_unauth_pdf = await client.post(
            "/api/v1/muhurta/patrika-pdf",
            json={
                "event_type": "new_vehicle",
                "start_utc": "2026-05-14T04:00:00Z",
                "end_utc": "2026-05-14T05:00:00Z",
                "latitude": 17.385,
                "longitude": 78.4867,
            },
        )
        assert r_unauth_pdf.status_code == 401


@pytest.mark.unit
@pytest.mark.asyncio
async def test_muhurta_search_and_multi_script_patrika_pdf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify full search + Redis hit/fail-open + 4-script Patrika PDFs (en/te/hi/sa)."""
    eng = EphemerisEngine(EPHE_DIR)
    user = _dummy_user()
    p1_id = uuid.UUID("22222222-2222-2222-2222-222222222222")
    p2_id = uuid.UUID("33333333-3333-3333-3333-333333333333")

    owned = {
        p1_id: _sample_profile(
            user.id,
            profile_id=p1_id,
            name="Ananya Rao",
            birth_date=date(1996, 11, 21),
            birth_time=time(7, 15, 0),
        ),
        p2_id: _sample_profile(
            user.id,
            profile_id=p2_id,
            name="Karthik Verma",
            birth_date=date(1994, 4, 18),
            birth_time=time(19, 45, 0),
        ),
    }
    fake_redis = _FakeRedis()
    app = _build_muhurta_test_app(
        eng,
        monkeypatch,
        fake_redis=fake_redis,
        owned_profiles=owned,
        user=user,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Explicit coordinate search (no profile_id)
        r_explicit = await client.post(
            "/api/v1/muhurta/search",
            json={
                "event_type": "new_vehicle",
                "from_date": "2026-05-14",
                "to_date": "2026-05-15",
                "latitude": 17.385,
                "longitude": 78.4867,
                "location_name": "Hyderabad, India",
                "include_caution_windows": True,
                "include_rejected_windows": True,
            },
        )
        assert r_explicit.status_code == 200
        explicit_body = r_explicit.json()
        assert ENGINE_VERSION == "1.8.0"
        assert explicit_body["engine_version"] == "1.8.0"
        assert explicit_body["methodology_id"] == "telugu_amanta_purohita_v1"
        assert explicit_body["mode"] == "find_best"
        assert explicit_body["primary_profile"] is None
        assert explicit_body["location"]["iana_timezone"] == "Asia/Kolkata"
        assert explicit_body["location"]["name"] == "Hyderabad, India"
        assert len(explicit_body["daily_overview"]) == 2
        assert len(explicit_body["windows"]) > 0
        assert 1 <= len(explicit_body["curated_windows"]) <= 5
        assert explicit_body["windows"][0]["priest_tier"] in ("uttama", "shubha")
        assert len(explicit_body["windows"][0]["auspicious_highlights"]) >= 2

        # 2. Dual-partner Marriage search -> computed -> redis_hit -> fail-open
        req_marriage = {
            "event_type": "marriage",
            "from_date": "2026-05-14",
            "to_date": "2026-05-16",
            "profile_id": str(p1_id),
            "secondary_profile_id": str(p2_id),
            "include_caution_windows": True,
            "include_rejected_windows": True,
        }
        r_m1 = await client.post("/api/v1/muhurta/search", json=req_marriage)
        assert r_m1.status_code == 200
        assert r_m1.headers["X-Cache-Status"] == "computed"
        body_m1 = r_m1.json()
        assert body_m1["cache_status"] == "computed"
        assert body_m1["primary_profile"]["name"] == "Ananya Rao"
        assert body_m1["secondary_profile"]["name"] == "Karthik Verma"
        assert len(body_m1["windows"]) > 0

        sample_win = body_m1["windows"][0]
        assert 0 <= sample_win["score"] <= 100
        assert len(sample_win["scorecard"]["layer_3_compatibility"]) == 2
        assert len(sample_win["kundli_snapshot"]["planets"]) == 9
        assert "bhadra_vasa" in sample_win
        assert "mahadosha_flags" in sample_win
        assert "dosha_bhangas" in sample_win
        assert sample_win["bala_traya"] is not None

        # 2b. primary_partner_role="groom" swaps Guru/Surya Bala owners cleanly & uses separate cache key
        req_groom = {**req_marriage, "primary_partner_role": "groom"}
        r_groom = await client.post("/api/v1/muhurta/search", json=req_groom)
        assert r_groom.status_code == 200
        assert r_groom.headers["X-Cache-Status"] == "computed"
        groom_win = r_groom.json()["windows"][0]
        assert groom_win["bala_traya"]["guru_bala_partner"] == "Bride / Partner 2"
        assert groom_win["bala_traya"]["surya_bala_partner"] == "Groom / Partner 1"

        # 2c. M6 parameters strictness_mode, house_entry_type, door_facing isolate cache keys & pass cleanly
        r_gp = await client.post(
            "/api/v1/muhurta/search",
            json={
                "event_type": "griha_pravesh",
                "from_date": "2026-04-29",
                "to_date": "2026-04-30",
                "latitude": 17.385,
                "longitude": 78.4867,
                "strictness_mode": "strict_purohita",
                "house_entry_type": "jeerna",
                "door_facing": "east",
                "include_rejected_windows": True,
            },
        )
        assert r_gp.status_code == 200
        gp_body = r_gp.json()
        assert gp_body["strictness_mode"] == "strict_purohita"
        assert gp_body["house_entry_type"] == "jeerna"
        assert gp_body["door_facing"] == "east"
        assert gp_body["windows"]

        r_m2 = await client.post("/api/v1/muhurta/search", json=req_marriage)
        assert r_m2.status_code == 200
        assert r_m2.headers["X-Cache-Status"] == "redis_hit"
        assert r_m2.json()["etag"] == body_m1["etag"]

        fake_redis.fail_ops = True
        r_degraded = await client.post("/api/v1/muhurta/search", json=req_marriage)
        assert r_degraded.status_code == 200
        assert r_degraded.headers["X-Cache-Status"] == "computed"

        # 3. Render Patrika PDFs across all 4 scripts + North/South styles
        combinations: list[tuple[str, str]] = [
            ("en", "south"),
            ("te", "north"),
            ("hi", "south"),
            ("sa", "north"),
        ]
        for script, chart_style in combinations:
            pdf_resp = await client.post(
                "/api/v1/muhurta/patrika-pdf",
                json={
                    "event_type": "marriage",
                    "start_utc": sample_win["start_utc"],
                    "end_utc": sample_win["end_utc"],
                    "profile_id": str(p1_id),
                    "secondary_profile_id": str(p2_id),
                    "script": script,
                    "chart_style": chart_style,
                    "primary_partner_role": "bride",
                },
            )
            assert pdf_resp.status_code == 200, f"Failed PDF render for {script}/{chart_style}"
            assert pdf_resp.headers["content-type"] == "application/pdf"
            disposition = pdf_resp.headers["content-disposition"]
            assert (
                f"taravya-sumuhurtam-patrika-marriage-{sample_win['local_date']}-{script}.pdf"
                in disposition
            )
            pdf_bytes = pdf_resp.content
            assert pdf_bytes.startswith(b"%PDF-")
            assert len(pdf_bytes) > 5000

            reader = PdfReader(io.BytesIO(pdf_bytes))
            assert len(reader.pages) == 1
            page_txt = reader.pages[0].extract_text() or ""
            assert "/100" not in page_txt
            assert "Caution" not in page_txt
            assert f"TARAVYA Engine v{ENGINE_VERSION}" in page_txt
            assert "Telugu Amanta" in page_txt
            basefonts = " ".join(_collect_embedded_basefonts(reader))
            assert "NotoSerif" in basefonts or "Nirmala" in basefonts
            assert "Devanagari" in basefonts or "Nirmala" in basefonts
            if script == "te":
                assert "Telugu" in basefonts or "Nirmala" in basefonts

        # 3b. Check My Date endpoint validation + good_date vs avoid_date + nearest_good_window
        r_check_invalid = await client.post(
            "/api/v1/muhurta/search",
            json={
                "event_type": "new_vehicle",
                "mode": "check_date",
                "from_date": "2026-05-14",
                "to_date": "2026-05-16",
                "latitude": 17.385,
                "longitude": 78.4867,
            },
        )
        assert r_check_invalid.status_code == 422

        r_check_good = await client.post(
            "/api/v1/muhurta/search",
            json={
                "event_type": "new_vehicle",
                "mode": "check_date",
                "from_date": "2026-04-23",
                "to_date": "2026-04-23",
                "latitude": 17.385,
                "longitude": 78.4867,
            },
        )
        assert r_check_good.status_code == 200
        good_body = r_check_good.json()
        assert good_body["date_verdict"] == "good_date"
        assert good_body["avoid_reasons_plain"] == []
        assert good_body["nearest_good_window"] is None
        assert len(good_body["windows"]) > 0

        r_check_avoid = await client.post(
            "/api/v1/muhurta/search",
            json={
                "event_type": "marriage",
                "mode": "check_date",
                "from_date": "2026-05-09",
                "to_date": "2026-05-09",
                "latitude": 17.385,
                "longitude": 78.4867,
            },
        )
        assert r_check_avoid.status_code == 200
        avoid_body = r_check_avoid.json()
        assert avoid_body["date_verdict"] == "avoid_date"
        assert 1 <= len(avoid_body["avoid_reasons_plain"]) <= 2
        assert avoid_body["nearest_good_window"] is not None
        assert avoid_body["nearest_good_window"]["local_date"] > "2026-05-09"
        assert avoid_body["nearest_good_window"]["priest_tier"] in ("uttama", "shubha")

        # 4. Worst-case dense M5 + M6 payload stays strictly 1-page A4 across all 4 scripts
        from dataclasses import replace as dc_replace

        from src.astro_engine.core.types import GeoLocation
        from src.astro_engine.muhurta import (
            BalaTrayaSummary,
            DoshaBhangaEntry,
            MuhurtaEventType,
            NatalCompatibilityInput,
            find_sumuhurtam,
        )
        from src.astro_engine.vedic.constants import Rashi
        from src.services.patrika_pdf_service import PatrikaNativeInfo, PatrikaPdfGenerator

        m5_res = find_sumuhurtam(
            event_type=MuhurtaEventType.MARRIAGE,
            from_date=date(2026, 5, 8),
            to_date=date(2026, 5, 8),
            location=GeoLocation(latitude=17.385, longitude=78.4867),
            iana_timezone="Asia/Kolkata",
            primary_natal=NatalCompatibilityInput(
                natal_moon_longitude=18.0, natal_lagna_rashi=Rashi.ARIES, label="Bride"
            ),
            secondary_natal=NatalCompatibilityInput(
                natal_moon_longitude=108.0, natal_lagna_rashi=Rashi.VIRGO, label="Groom"
            ),
            engine=eng,
        )
        assert m5_res.windows
        base_win = m5_res.windows[0]
        dense_l1 = dc_replace(
            base_win.scorecard.layer_1_macro,
            simhastha_guru=True,
            karaka_health_ok=False,
            karaka_health_notes=("Karaka Venus debilitated with Neecha Bhanga",),
        )
        dense_l2 = dc_replace(
            base_win.scorecard.layer_2_panchanga,
            kalasha_chakra_count=12,
            kalasha_chakra_ok=True,
            latta_planets=("Sun (+12 Puro Latta)",),
            abujha_muhurta="Akshaya Tritiya",
            agnivasa="akasha",
            agnivasa_exempted_by_shastra=True,
        )
        dense_l4 = dc_replace(
            base_win.scorecard.layer_4_lagna,
            lagna_lord_house=6,
            lagna_lord_weak=True,
            door_facing_alignment="aligned",
        )
        dense_win = dc_replace(
            base_win,
            is_abhijit_fallback=True,
            special_yogas=(
                "Abujha Muhurta: Akshaya Tritiya",
                "Sarvartha Siddhi Yoga",
                "Tripushkara Yoga (3x Prosperity)",
            ),
            boosters=(
                "Standalone Abhijit Muhurtam Fallback",
                "Abujha Muhurta: Akshaya Tritiya",
                "Tripushkara Yoga (3x Prosperity)",
                "Pushkara Navamsha",
            ),
            bala_traya=BalaTrayaSummary(
                guru_bala_partner="Bride",
                guru_bala_house=5,
                guru_bala_status="good",
                surya_bala_partner="Groom",
                surya_bala_house=12,
                surya_bala_status="weak",
                chandra_bala_ok=True,
                notes=("Guru Bala (Bride): H5 (good)", "Surya Bala (Groom): H12 (weak)"),
            ),
            dosha_bhangas=(
                DoshaBhangaEntry(
                    code="DB_BENEFIC_LAGNA_LORD_MITIGATION",
                    rule_name="Jupiter/Venus in Lagna Mitigation",
                    mitigated_issue="Lagna lord weakened (Dusthana H6)",
                    reason="Jupiter occupying Lagna softens Lagna lord Dusthana to Caution.",
                ),
            ),
            scorecard=dc_replace(
                base_win.scorecard,
                layer_1_macro=dense_l1,
                layer_2_panchanga=dense_l2,
                layer_4_lagna=dense_l4,
            ),
        )
        pdf_gen = PatrikaPdfGenerator()
        for sc in ("en", "te", "hi", "sa"):
            dense_bytes = pdf_gen.render(
                window=dense_win,
                score=72,
                event_type=MuhurtaEventType.GRIHA_PRAVESH,
                script=sc,
                chart_style="south",
                location_name="Hyderabad, Telangana, India",
                iana_timezone="Asia/Kolkata",
                ayanamsa_label="LAHIRI",
                engine_version=ENGINE_VERSION,
                primary_native=PatrikaNativeInfo("Ananya Rao", "Mesha (Aries)", "Bharani (Pada 2)"),
                secondary_native=PatrikaNativeInfo(
                    "Karthik Verma", "Karka (Cancer)", "Ashlesha (Pada 1)"
                ),
                strictness_mode="strict_purohita",
                house_entry_type="jeerna",
                door_facing="east",
            )
            dense_reader = PdfReader(io.BytesIO(dense_bytes))
            assert len(dense_reader.pages) == 1, f"Dense M6 Patrika overflowed 1 page for {sc}"
            dense_text = dense_reader.pages[0].extract_text() or ""
            assert "/100" not in dense_text
            assert "Caution" not in dense_text
