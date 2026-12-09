"""Muhurta search orchestration & server-verified Patrika PDF generation service."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Final, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from src.astro_engine.core.ayanamsa import calculate_ayanamsa_ut
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.houses import calculate_houses
from src.astro_engine.core.julian import datetime_utc_to_jd_ut, jd_ut_to_datetime_utc
from src.astro_engine.core.root_finding import wrap_signed_degrees
from src.astro_engine.core.timezone import (
    DstAmbiguityPolicy,
    local_to_utc,
    resolve_iana_timezone,
)
from src.astro_engine.core.types import (
    Ayanamsa,
    GeoLocation,
    HouseSystem,
    NodeType,
    PlanetBody,
    SunriseConvention,
)
from src.astro_engine.core.versioning import ENGINE_VERSION, canonical_rule_fingerprint
from src.astro_engine.muhurta import (
    MUHURTA_EVENT_RULES,
    TITHI_GANDANTA_MINUTES,
    DoorFacingDirection,
    HouseEntryType,
    MethodologyId,
    MuhurtaEventType,
    MuhurtaKundliSnapshot,
    MuhurtaPlanetSnapshot,
    MuhurtaScorecard,
    MuhurtaSearchConfig,
    MuhurtaSearchMode,
    MuhurtaStrictnessMode,
    MuhurtaVerdict,
    MuhurtaWindow,
    NatalCompatibilityInput,
    assess_planetary_balatva_vriddhatva,
    build_auspicious_highlights,
    build_eclipse_records,
    build_methodology_stamp,
    classify_priest_tier,
    classify_window_verdict_with_bhanga,
    collect_applied_provenance_and_conflicts,
    evaluate_bala_traya,
    evaluate_lagna_shuddhi_layer,
    evaluate_macro_calendar_layer,
    evaluate_mahadosha_layer,
    evaluate_micro_boosters_layer,
    evaluate_panchanga_shuddhi_layer,
    evaluate_partner_compatibility,
    find_lagna_tyajya_band,
    find_sumuhurtam,
    resolve_occasion_policy,
)
from src.astro_engine.muhurta.engine import (
    _detect_avama_tithi,
    _find_last_sankranti_jd,
    _yoga_timing_info,
)
from src.astro_engine.muhurta.slicer import _surya_sankramana_instants
from src.astro_engine.vedic.config import CombustionOrbs, HoraRule
from src.astro_engine.vedic.constants import (
    VEDIC_NINE_PLANETS,
    Rashi,
    circular_distance_deg,
    degree_in_sign,
    nakshatra_and_pada_from_longitude,
    rashi_from_longitude,
    whole_sign_house,
)
from src.astro_engine.vedic.panchang import (
    calculate_panchang,
    compute_karana,
    compute_tithi,
    compute_yoga,
)
from src.astro_engine.vedic.vargas import VargaDivision, calculate_varga_sign_and_degree
from src.core.config import Settings
from src.core.exceptions import NotFoundError
from src.models.birth_profile import BirthProfile
from src.repositories.profile_repo import BirthProfileRepository
from src.services.patrika_pdf_service import (
    PatrikaChartStyle,
    PatrikaNativeInfo,
    PatrikaPdfGenerator,
    PatrikaScript,
)
from src.services.serializers import serialize_astro_payload

logger = logging.getLogger(__name__)

_DEFAULT_ORBS: Final[CombustionOrbs] = CombustionOrbs()
_RASHI_ENGLISH_NAMES: Final[tuple[str, ...]] = (
    "Mesha (Aries)",
    "Vrishabha (Taurus)",
    "Mithuna (Gemini)",
    "Karka (Cancer)",
    "Simha (Leo)",
    "Kanya (Virgo)",
    "Tula (Libra)",
    "Vrischika (Scorpio)",
    "Dhanu (Sagittarius)",
    "Makara (Capricorn)",
    "Kumbha (Aquarius)",
    "Meena (Pisces)",
)


@dataclass(frozen=True, slots=True)
class _ResolvedNative:
    profile: BirthProfile
    natal: NatalCompatibilityInput
    native_info: PatrikaNativeInfo
    summary_dict: dict[str, Any]


def compute_window_score(window: MuhurtaWindow) -> int:
    """Compute a deterministic 0..100 auspiciousness score aligned with the 4-tier verdict."""
    if window.verdict == MuhurtaVerdict.MOST_FAVOURABLE:
        special_bonus = (
            1
            if any(
                y.startswith("Tripushkara") or y.startswith("Dwipushkara")
                for y in window.special_yogas
            )
            else 0
        )
        raw = (
            86
            + min(len(window.boosters), 4) * 3
            + (2 if window.pushkara_navamsha.is_active else 0)
            + special_bonus
        )
        return min(100, raw)
    if window.verdict == MuhurtaVerdict.FAVOURABLE:
        notes = len(window.scorecard.layer_4_lagna.strength_notes)
        return min(84, 74 + min(notes, 3) * 3)
    if window.verdict == MuhurtaVerdict.CAUTION:
        adhama_penalty = 4 if any("Adhama " in c for c in window.cautions) else 0
        lagna_lord_penalty = 3 if window.scorecard.layer_4_lagna.lagna_lord_weak else 0
        mild_only = sum(1 for c in window.cautions if "3rd-Paryaya Tarabala mild advisory" in c)
        regular_cautions = len(window.cautions) - mild_only
        return max(
            44,
            68 - regular_cautions * 6 - mild_only * 3 - adhama_penalty - lagna_lord_penalty,
        )
    return max(5, 38 - len(window.disqualifiers) * 7)


def _degree_in_slice_lagna(
    jd_ut: float,
    *,
    lagna_rashi: Rashi,
    location: GeoLocation,
    ayanamsa: Ayanamsa,
    engine: EphemerisEngine,
) -> float:
    asc = calculate_houses(
        jd_ut,
        location,
        house_system=HouseSystem.WHOLE_SIGN,
        ayanamsa=ayanamsa,
        engine=engine,
    ).ascendant
    base = float((int(lagna_rashi) - 1) * 30)
    prog = wrap_signed_degrees(asc - base)
    if prog < 0.0:
        return 0.0 if abs(prog) < 1.0 else min(30.0, prog + 30.0)
    return min(30.0, prog)


def _safe_filename_slug(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", value).strip("-")
    return cleaned or "muhurta"


class MuhurtaService:
    """Orchestrates Sumuhurtam searches, Redis L1 caching, and Patrika PDF verification."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        redis: Redis | None,
        ephemeris: EphemerisEngine,
        settings: Settings,
        compute_semaphore: asyncio.Semaphore | None = None,
        pdf_generator: PatrikaPdfGenerator | None = None,
    ) -> None:
        self._session = session
        self._redis = redis
        self._ephemeris = ephemeris
        self._settings = settings
        self._profile_repo = BirthProfileRepository(session)
        self._semaphore = compute_semaphore or asyncio.Semaphore(
            settings.astro_compute_max_concurrency
        )
        self._pdf_generator = pdf_generator or PatrikaPdfGenerator()

    async def _require_profile(
        self,
        profile_id: UUID,
        *,
        owner_user_id: UUID | None,
    ) -> BirthProfile:
        profile = await self._profile_repo.get_by_id(profile_id, owner_user_id=owner_user_id)
        if profile is None:
            raise NotFoundError(
                f"Birth profile {profile_id} was not found",
                code="PROFILE_NOT_FOUND",
                details={"profile_id": str(profile_id)},
            )
        return profile

    def _compute_natal_anchor(
        self,
        profile: BirthProfile,
        *,
        ayanamsa: Ayanamsa,
        label: str,
    ) -> _ResolvedNative:
        localized = local_to_utc(
            profile.birth_date,
            profile.birth_time,
            profile.iana_timezone,
            ambiguity_policy=DstAmbiguityPolicy(profile.dst_ambiguity_policy),
        )
        jd_ut = self._ephemeris.compute_julian_day_info(localized.utc_datetime).jd_ut
        birth_loc = GeoLocation(latitude=profile.latitude, longitude=profile.longitude)
        lagna_lon = calculate_houses(
            jd_ut,
            birth_loc,
            house_system=HouseSystem.WHOLE_SIGN,
            ayanamsa=ayanamsa,
            engine=self._ephemeris,
        ).ascendant
        moon_lon = self._ephemeris.calculate_planet_position(
            jd_ut,
            PlanetBody.MOON,
            ayanamsa=ayanamsa,
            node_type=NodeType.TRUE,
        ).longitude
        lagna_rashi = rashi_from_longitude(lagna_lon)
        moon_rashi = rashi_from_longitude(moon_lon)
        nak_meta, pada, _ = nakshatra_and_pada_from_longitude(moon_lon)

        janma_rashi = _RASHI_ENGLISH_NAMES[int(moon_rashi) - 1]
        janma_nak = f"{nak_meta.name} (Pada {pada})"
        return _ResolvedNative(
            profile=profile,
            natal=NatalCompatibilityInput(
                natal_moon_longitude=moon_lon,
                natal_lagna_rashi=lagna_rashi,
                label=label,
            ),
            native_info=PatrikaNativeInfo(
                name=profile.name,
                janma_rashi=janma_rashi,
                janma_nakshatra=janma_nak,
            ),
            summary_dict={
                "profile_id": str(profile.id),
                "name": profile.name,
                "janma_rashi": janma_rashi,
                "janma_nakshatra": janma_nak,
            },
        )

    async def _resolve_location_and_partners(
        self,
        *,
        event_type: MuhurtaEventType,
        profile_id: UUID | None,
        secondary_profile_id: UUID | None,
        latitude: float | None,
        longitude: float | None,
        iana_timezone: str | None,
        location_name: str | None,
        ayanamsa: Ayanamsa,
        primary_partner_role: Literal["bride", "groom"] = "bride",
        owner_user_id: UUID | None,
    ) -> tuple[
        GeoLocation,
        str,
        str,
        _ResolvedNative | None,
        _ResolvedNative | None,
    ]:
        if not ayanamsa.is_sidereal:
            raise InvalidAstroConfigError("Muhurta calculation requires a sidereal ayanamsa")

        primary_profile = (
            await self._require_profile(profile_id, owner_user_id=owner_user_id)
            if profile_id is not None
            else None
        )
        secondary_profile = (
            await self._require_profile(secondary_profile_id, owner_user_id=owner_user_id)
            if secondary_profile_id is not None
            else None
        )

        def _resolve_sync() -> tuple[
            GeoLocation, str, str, _ResolvedNative | None, _ResolvedNative | None
        ]:
            if event_type == MuhurtaEventType.MARRIAGE and secondary_profile is not None:
                primary_label = (
                    "Bride / Partner 1" if primary_partner_role == "bride" else "Groom / Partner 1"
                )
                secondary_label = (
                    "Groom / Partner 2" if primary_partner_role == "bride" else "Bride / Partner 2"
                )
            else:
                primary_label = "Primary"
                secondary_label = (
                    "Groom / Partner 2" if event_type == MuhurtaEventType.MARRIAGE else "Partner 2"
                )
            resolved_primary = (
                self._compute_natal_anchor(primary_profile, ayanamsa=ayanamsa, label=primary_label)
                if primary_profile is not None
                else None
            )
            resolved_secondary = (
                self._compute_natal_anchor(
                    secondary_profile, ayanamsa=ayanamsa, label=secondary_label
                )
                if secondary_profile is not None
                else None
            )

            eff_lat = (
                latitude
                if latitude is not None
                else (primary_profile.latitude if primary_profile is not None else 0.0)
            )
            eff_lon = (
                longitude
                if longitude is not None
                else (primary_profile.longitude if primary_profile is not None else 0.0)
            )
            loc = GeoLocation(latitude=eff_lat, longitude=eff_lon)

            if iana_timezone is not None and iana_timezone.strip():
                eff_tz = iana_timezone.strip()
            elif latitude is None and primary_profile is not None:
                eff_tz = primary_profile.iana_timezone
            else:
                eff_tz = resolve_iana_timezone(eff_lat, eff_lon)

            if location_name is not None and location_name.strip():
                eff_name = location_name.strip()
            elif latitude is None and primary_profile is not None and primary_profile.place_name:
                eff_name = primary_profile.place_name
            else:
                eff_name = f"{eff_lat:.4f}, {eff_lon:.4f}"

            return loc, eff_tz, eff_name, resolved_primary, resolved_secondary

        return await asyncio.to_thread(_resolve_sync)

    async def _safe_redis_get(self, key: str) -> dict[str, Any] | None:
        if self._redis is None:
            return None
        try:
            raw = await self._redis.get(key)
        except RedisError as exc:
            logger.warning("Redis muhurta GET failed cleanly: %s", exc)
            return None
        if not raw:
            return None
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None

    async def _safe_redis_set(self, key: str, value: dict[str, Any]) -> None:
        if self._redis is None:
            return
        try:
            await self._redis.set(
                key,
                json.dumps(value, separators=(",", ":")),
                ex=self._settings.chart_cache_ttl_seconds,
            )
        except RedisError as exc:
            logger.warning("Redis muhurta SET failed cleanly: %s", exc)

    async def search_muhurta(
        self,
        *,
        event_type: MuhurtaEventType,
        from_date: date,
        to_date: date,
        profile_id: UUID | None,
        secondary_profile_id: UUID | None,
        latitude: float | None,
        longitude: float | None,
        iana_timezone: str | None,
        location_name: str | None,
        ayanamsa: Ayanamsa,
        daytime_only: bool,
        min_window_minutes: int,
        include_caution_windows: bool,
        include_rejected_windows: bool,
        primary_partner_role: Literal["bride", "groom"] = "bride",
        strictness_mode: MuhurtaStrictnessMode = "standard",
        methodology_id: MethodologyId = "telugu_amanta_purohita_v1",
        house_entry_type: HouseEntryType = "nutan",
        door_facing: DoorFacingDirection | None = None,
        mode: MuhurtaSearchMode = "find_best",
        owner_user_id: UUID | None,
    ) -> dict[str, Any]:
        """Run 6-layer Sumuhurtam search with IDOR profile validation & graceful Redis caching."""
        (
            loc,
            eff_tz,
            eff_name,
            res_primary,
            res_secondary,
        ) = await self._resolve_location_and_partners(
            event_type=event_type,
            profile_id=profile_id,
            secondary_profile_id=secondary_profile_id,
            latitude=latitude,
            longitude=longitude,
            iana_timezone=iana_timezone,
            location_name=location_name,
            ayanamsa=ayanamsa,
            primary_partner_role=primary_partner_role,
            owner_user_id=owner_user_id,
        )

        fp_inputs: dict[str, str | bool | float | int] = {
            "event": event_type.value,
            "from": from_date.isoformat(),
            "to": to_date.isoformat(),
            "lat": round(loc.latitude, 6),
            "lon": round(loc.longitude, 6),
            "tz": eff_tz,
            "aya": ayanamsa.value,
            "daytime_only": daytime_only,
            "min_win": min_window_minutes,
            "inc_caution": include_caution_windows,
            "inc_rejected": include_rejected_windows,
            "p1_id": str(profile_id) if profile_id else "none",
            "p2_id": str(secondary_profile_id) if secondary_profile_id else "none",
            "p_role": primary_partner_role,
            "strictness": strictness_mode,
            "method": methodology_id,
            "entry": house_entry_type,
            "door": door_facing or "none",
            "mode": mode,
        }
        rule_fp = canonical_rule_fingerprint("muhurta_search", fp_inputs)
        cache_key = f"taravya:muhurta:search:v2:{ENGINE_VERSION}:{rule_fp}"
        etag = f'"{hashlib.sha256(f"{ENGINE_VERSION}:{rule_fp}".encode()).hexdigest()[:24]}"'

        cached = await self._safe_redis_get(cache_key)
        if cached is not None and isinstance(cached.get("response"), dict):
            hit_payload = dict(cached["response"])
            hit_payload["cache_status"] = "redis_hit"
            return hit_payload

        cfg = MuhurtaSearchConfig(
            ayanamsa=ayanamsa,
            node_type=NodeType.TRUE,
            sunrise_convention=SunriseConvention.APPARENT_UPPER_LIMB,
            min_window_minutes=min_window_minutes,
            daytime_only=daytime_only,
            include_caution_windows=include_caution_windows,
            include_rejected_windows=include_rejected_windows,
            primary_partner_role=primary_partner_role,
            strictness_mode=strictness_mode,
            methodology_id=methodology_id,
            house_entry_type=house_entry_type,
            door_facing=door_facing,
            mode=mode,
        )

        def _compute_sync() -> dict[str, Any]:
            result = find_sumuhurtam(
                event_type=event_type,
                from_date=from_date,
                to_date=to_date,
                location=loc,
                iana_timezone=eff_tz,
                config=cfg,
                primary_natal=res_primary.natal if res_primary else None,
                secondary_natal=res_secondary.natal if res_secondary else None,
                engine=self._ephemeris,
            )
            serialized = serialize_astro_payload(result)
            # Attach deterministic score onto each serialized window cleanly.
            scored_windows: list[dict[str, Any]] = []
            for win_obj, win_dict in zip(result.windows, serialized["windows"], strict=True):
                win_item = dict(win_dict)
                win_item["score"] = compute_window_score(win_obj)
                scored_windows.append(win_item)

            scored_curated: list[dict[str, Any]] = []
            for cur_obj, cur_dict in zip(
                result.curated_windows, serialized["curated_windows"], strict=True
            ):
                cur_item = dict(cur_dict)
                cur_item["score"] = compute_window_score(cur_obj)
                scored_curated.append(cur_item)

            nearest_dict: dict[str, Any] | None = None
            if (
                result.nearest_good_window is not None
                and serialized.get("nearest_good_window") is not None
            ):
                nearest_dict = dict(serialized["nearest_good_window"])
                nearest_dict["score"] = compute_window_score(result.nearest_good_window)

            return {
                "summary": serialized["summary"],
                "daily_overview": serialized["daily_overview"],
                "windows": scored_windows,
                "curated_windows": scored_curated,
                "date_verdict": serialized.get("date_verdict"),
                "avoid_reasons_plain": serialized.get("avoid_reasons_plain", []),
                "nearest_good_window": nearest_dict,
                "rule_title": result.event_rule.title,
                "sanskrit_name": result.event_rule.sanskrit_name,
            }

        async with self._semaphore:
            computed_bundle = await asyncio.to_thread(_compute_sync)

        now = datetime.now(UTC)
        total_days = (to_date - from_date).days + 1
        stamp = build_methodology_stamp(
            methodology_id=methodology_id,
            ayanamsa=ayanamsa,
            latitude=loc.latitude,
            longitude=loc.longitude,
            iana_timezone=eff_tz,
            engine_version=ENGINE_VERSION,
        )
        response_payload: dict[str, Any] = {
            "engine_version": ENGINE_VERSION,
            "cache_status": "computed",
            "etag": etag,
            "computed_at": now.isoformat(),
            "event_type": event_type.value,
            "event_title": computed_bundle["rule_title"],
            "sanskrit_name": computed_bundle["sanskrit_name"],
            "mode": mode,
            "date_verdict": computed_bundle["date_verdict"],
            "avoid_reasons_plain": computed_bundle["avoid_reasons_plain"],
            "nearest_good_window": computed_bundle["nearest_good_window"],
            "curated_windows": computed_bundle["curated_windows"],
            "strictness_mode": strictness_mode,
            "methodology_id": methodology_id,
            "methodology_version": stamp.methodology_version,
            "calendar_system": stamp.calendar_system,
            "methodology_stamp": serialize_astro_payload(stamp),
            "house_entry_type": house_entry_type,
            "door_facing": door_facing,
            "date_range": {
                "from_date": from_date.isoformat(),
                "to_date": to_date.isoformat(),
                "total_days": total_days,
            },
            "location": {
                "name": eff_name,
                "latitude": loc.latitude,
                "longitude": loc.longitude,
                "iana_timezone": eff_tz,
            },
            "primary_profile": res_primary.summary_dict if res_primary else None,
            "secondary_profile": res_secondary.summary_dict if res_secondary else None,
            "summary": computed_bundle["summary"],
            "daily_overview": computed_bundle["daily_overview"],
            "windows": computed_bundle["windows"],
        }

        await self._safe_redis_set(cache_key, {"response": response_payload})
        return response_payload

    def _reverify_window_sync(
        self,
        *,
        event_type: MuhurtaEventType,
        start_utc: datetime,
        end_utc: datetime,
        location: GeoLocation,
        iana_timezone: str,
        ayanamsa: Ayanamsa,
        partners: tuple[NatalCompatibilityInput, ...],
        primary_partner_role: Literal["bride", "groom"] = "bride",
        strictness_mode: MuhurtaStrictnessMode = "standard",
        methodology_id: MethodologyId = "telugu_amanta_purohita_v1",
        house_entry_type: HouseEntryType = "nutan",
        door_facing: DoorFacingDirection | None = None,
    ) -> tuple[MuhurtaWindow, int]:
        """Server-side re-verification of an exact requested Muhurta window for Patrika PDF."""
        tz = ZoneInfo(iana_timezone)
        start_jd = datetime_utc_to_jd_ut(start_utc.astimezone(UTC))
        end_jd = datetime_utc_to_jd_ut(end_utc.astimezone(UTC))
        mid_jd = 0.5 * (start_jd + end_jd)
        mid_utc = jd_ut_to_datetime_utc(mid_jd)
        local_dt = start_utc.astimezone(tz).date()

        rule = MUHURTA_EVENT_RULES[event_type]
        eff_policy = resolve_occasion_policy(
            event_type,
            methodology_id=methodology_id,
            strictness_mode=strictness_mode,
        )
        panchang = calculate_panchang(
            mid_jd,
            location,
            iana_timezone=iana_timezone,
            ayanamsa=ayanamsa,
            node_type=NodeType.TRUE,
            sunrise_convention=SunriseConvention.APPARENT_UPPER_LIMB,
            engine=self._ephemeris,
            include_almanac=True,
        )
        almanac = panchang.almanac
        if almanac is None:
            raise RuntimeError("Muhurta almanac payload unavailable")

        # Collect any blocked Kalam / Durmuhurtam / Varjyam overlapping [start_jd, end_jd)
        eps = 1e-6
        timing_blockers: list[str] = []
        checks = [
            ("Rahu Kalam", almanac.rahu_kalam.start_jd_ut, almanac.rahu_kalam.end_jd_ut),
            ("Yamagandam", almanac.yamagandam.start_jd_ut, almanac.yamagandam.end_jd_ut),
            *[
                (f"Durmuhurtam ({d.period.title()} #{d.muhurta_index})", d.start_jd_ut, d.end_jd_ut)
                for d in almanac.durmuhurtam
            ],
            *[
                (f"Varjyam ({v.nakshatra_name})", v.start_jd_ut, v.end_jd_ut)
                for v in almanac.varjyam
            ],
        ]
        gulika_overlap = (
            min(end_jd, almanac.gulika_kalam.end_jd_ut)
            - max(start_jd, almanac.gulika_kalam.start_jd_ut)
            > eps
        )
        if eff_policy.hard_exclude_gulika_kalam and gulika_overlap:
            checks.append(
                ("Gulika Kalam", almanac.gulika_kalam.start_jd_ut, almanac.gulika_kalam.end_jd_ut)
            )
        for lbl, b_start, b_end in checks:
            if min(end_jd, b_end) - max(start_jd, b_start) > eps:
                timing_blockers.append(lbl)

        aya_deg = calculate_ayanamsa_ut(mid_jd, ayanamsa=ayanamsa, engine=self._ephemeris)
        lagna_lon = calculate_houses(
            mid_jd,
            location,
            house_system=HouseSystem.WHOLE_SIGN,
            ayanamsa=ayanamsa,
            engine=self._ephemeris,
        ).ascendant
        lagna_rashi = rashi_from_longitude(lagna_lon)
        d9_lagna_rashi, _, _, _ = calculate_varga_sign_and_degree(
            lagna_lon,
            VargaDivision.D9,
            hora_rule=HoraRule.PARASHARI,
        )

        raw_positions = {
            body: self._ephemeris.calculate_planet_position(
                mid_jd,
                body,
                ayanamsa=ayanamsa,
                node_type=NodeType.TRUE,
            )
            for body in VEDIC_NINE_PLANETS
        }
        planet_lons = {body: raw_positions[body].longitude for body in VEDIC_NINE_PLANETS}
        planet_speeds = {body: raw_positions[body].speed_longitude for body in VEDIC_NINE_PLANETS}
        sun_lon = planet_lons[PlanetBody.SUN]
        moon_lon = planet_lons[PlanetBody.MOON]
        jup_lon = planet_lons[PlanetBody.JUPITER]
        ven_lon = planet_lons[PlanetBody.VENUS]
        ven_retro = raw_positions[PlanetBody.VENUS].is_retrograde

        combust_map: dict[PlanetBody, bool] = {}
        for body in VEDIC_NINE_PLANETS:
            pos = raw_positions[body]
            orb = _DEFAULT_ORBS.orb_for(body, is_retrograde=pos.is_retrograde)
            combust_map[body] = (
                (circular_distance_deg(pos.longitude, sun_lon) <= orb) if orb is not None else False
            )

        tithi_info = compute_tithi(sun_lon, moon_lon)
        nak_meta, _, _ = nakshatra_and_pada_from_longitude(moon_lon)
        yoga_info = compute_yoga(sun_lon, moon_lon)
        karana_info = compute_karana(sun_lon, moon_lon)
        moon_rashi = rashi_from_longitude(moon_lon)
        period: Literal["day", "night"] = "day" if mid_jd < panchang.sunset_jd_ut else "night"

        eclipses = build_eclipse_records(
            start_jd_ut=start_jd,
            end_jd_ut=end_jd,
            ayanamsa=ayanamsa,
            node_type=NodeType.TRUE,
            engine=self._ephemeris,
        )
        g_bal, g_vrid, v_bal, v_vrid = assess_planetary_balatva_vriddhatva(
            jd_ut=mid_jd,
            sun_lon=sun_lon,
            jup_lon=jup_lon,
            ven_lon=ven_lon,
            ven_retro=ven_retro,
            ayanamsa=ayanamsa,
            node_type=NodeType.TRUE,
            engine=self._ephemeris,
        )
        sun_dec = self._ephemeris.calculate_equatorial_position(
            mid_jd, PlanetBody.SUN, node_type=NodeType.TRUE
        ).declination_deg
        moon_dec = self._ephemeris.calculate_equatorial_position(
            mid_jd, PlanetBody.MOON, node_type=NodeType.TRUE
        ).declination_deg

        tg_days = TITHI_GANDANTA_MINUTES / 1440.0
        in_tithi_gandanta = False
        for span in (almanac.tithi_window, almanac.next_tithi_window):
            if span is not None:
                if (
                    span.index_number in (5, 10, 15, 20, 25, 30)
                    and (span.end_jd_ut - tg_days) <= mid_jd <= span.end_jd_ut
                ):
                    in_tithi_gandanta = True
                if span.index_number in (1, 6, 11, 16, 21, 26) and span.start_jd_ut <= mid_jd <= (
                    span.start_jd_ut + tg_days
                ):
                    in_tithi_gandanta = True

        sankranti_instants = _surya_sankramana_instants(
            start_jd=start_jd,
            end_jd=end_jd,
            ayanamsa=ayanamsa,
            node_type=NodeType.TRUE,
            engine=self._ephemeris,
        )
        sankranti_min_dist = (
            min(abs(mid_jd - sk) for sk in sankranti_instants) if sankranti_instants else None
        )
        avama_flag = _detect_avama_tithi(almanac, panchang.next_sunrise_jd_ut)
        yoga_elapsed_min, yoga_dur_min, past_yoga_cutoff = _yoga_timing_info(
            mid_jd, yoga_info.number, yoga_info.name, almanac
        )
        solar_midday_jd = 0.5 * (panchang.sunrise_jd_ut + panchang.sunset_jd_ut)
        is_morning_half = panchang.sunrise_jd_ut <= mid_jd < solar_midday_jd

        days_since_sk: int | None = None
        if rule.event_type == MuhurtaEventType.LAND_PROPERTY:
            sk_cache: dict[int, float] = {}
            last_sk_jd = _find_last_sankranti_jd(
                mid_jd,
                ayanamsa=ayanamsa,
                node_type=NodeType.TRUE,
                engine=self._ephemeris,
                cache=sk_cache,
            )
            days_since_sk = int(max(0.0, mid_jd - last_sk_jd)) + 1

        macro_audit = evaluate_macro_calendar_layer(
            rule=rule,
            lunar_info=almanac.lunar_calendar,
            tithi_number=tithi_info.number,
            sun_longitude=sun_lon,
            jupiter_longitude=jup_lon,
            venus_longitude=ven_lon,
            venus_is_retrograde=ven_retro,
            moon_nakshatra_number=nak_meta.number,
            jd_ut=mid_jd,
            eclipses=eclipses,
            guru_balatva=g_bal,
            guru_vriddhatva=g_vrid,
            shukra_balatva=v_bal,
            shukra_vriddhatva=v_vrid,
            strictness_mode=strictness_mode,
            house_entry_type=house_entry_type,
            planet_longitudes=planet_lons,
            planet_speeds=planet_speeds,
            planet_combust_map=combust_map,
            lagna_rashi=lagna_rashi,
            methodology_id=methodology_id,
            policy=eff_policy,
        )
        panchanga_audit = evaluate_panchanga_shuddhi_layer(
            rule=rule,
            vara=panchang.vara,
            tithi_number=tithi_info.number,
            tithi_name=tithi_info.name,
            paksha=tithi_info.paksha,
            nakshatra=nak_meta,
            yoga_number=yoga_info.number,
            yoga_name=yoga_info.name,
            karana_name=karana_info.name,
            moon_rashi=moon_rashi,
            moon_longitude=moon_lon,
            sun_longitude=sun_lon,
            amanta_masa=almanac.lunar_calendar.amanta_masa,
            purnimanta_masa=almanac.lunar_calendar.purnimanta_masa,
            is_adhika_masa=almanac.lunar_calendar.is_adhika_masa,
            is_morning_half=is_morning_half,
            yoga_elapsed_minutes=yoga_elapsed_min,
            yoga_duration_minutes=yoga_dur_min,
            is_avama_tithi=avama_flag,
            strictness_mode=strictness_mode,
            planet_longitudes=planet_lons,
            days_since_sankranti=days_since_sk,
            methodology_id=methodology_id,
            policy=eff_policy,
        )
        compat_audits = tuple(
            evaluate_partner_compatibility(
                natal=partner,
                muhurta_moon_longitude=moon_lon,
                muhurta_lagna_rashi=lagna_rashi,
                jupiter_longitude=jup_lon,
                sun_longitude=sun_lon,
                event_type=rule.event_type,
                strictness_mode=strictness_mode,
                methodology_id=methodology_id,
                policy=eff_policy,
            )
            for partner in partners
        )
        bala_traya_summary, bala_traya_fatal, bala_traya_caution = evaluate_bala_traya(
            rule=rule,
            compatibilities=compat_audits,
            primary_partner_role=primary_partner_role,
        )
        lagna_audit = evaluate_lagna_shuddhi_layer(
            rule=rule,
            lagna_longitude=lagna_lon,
            planet_longitudes=planet_lons,
            vara=panchang.vara,
            tithi_number=tithi_info.number,
            nakshatra_number=nak_meta.number,
            amanta_masa=almanac.lunar_calendar.amanta_masa,
            sun_longitude=sun_lon,
            moon_longitude=moon_lon,
            planet_combust_map=combust_map,
            planet_speeds=planet_speeds,
            door_facing=door_facing,
            strictness_mode=strictness_mode,
            methodology_id=methodology_id,
            policy=eff_policy,
        )
        mahadosha_audit = evaluate_mahadosha_layer(
            lagna_longitude=lagna_lon,
            planet_longitudes=planet_lons,
            eclipse_nakshatra_taint=macro_audit.eclipse_nakshatra_taint,
            eclipse_blackout=macro_audit.eclipse_blackout,
            vara=panchang.vara,
            yoga_name=yoga_info.name,
            period=period,
            equatorial_declinations={PlanetBody.SUN: sun_dec, PlanetBody.MOON: moon_dec},
            udayasta_shuddhi_ok=lagna_audit.udayasta_shuddhi_ok,
            sankranti_min_dist_days=sankranti_min_dist,
            in_tithi_gandanta=in_tithi_gandanta,
            lagna_tyajya_band=find_lagna_tyajya_band(lagna_lon),
            past_yoga_opening_cutoff=past_yoga_cutoff,
            demote_secondary_to_stage4=eff_policy.demote_secondary_to_stage4,
        )
        boosters_audit = evaluate_micro_boosters_layer(
            rule=rule,
            start_jd=start_jd,
            end_jd=end_jd,
            midpoint_jd=mid_jd,
            lagna_longitude=lagna_lon,
            abhijit_muhurta=almanac.abhijit_muhurta,
            choghadiyas=almanac.choghadiyas,
            horas=almanac.horas,
        )

        verdict, cautions, disqualifiers, all_boosters, dosha_bhangas = (
            classify_window_verdict_with_bhanga(
                macro=macro_audit,
                panchanga=panchanga_audit,
                compatibilities=compat_audits,
                lagna=lagna_audit,
                mahadosha=mahadosha_audit,
                boosters=boosters_audit,
                timing_blockers=tuple(timing_blockers),
                rule=rule,
                bala_traya_fatal=bala_traya_fatal,
                bala_traya_caution=bala_traya_caution,
                planet_longitudes=planet_lons,
                midpoint_jd=mid_jd,
                solar_midday_jd=solar_midday_jd,
                strictness_mode=strictness_mode,
                methodology_id=methodology_id,
                policy=eff_policy,
                gulika_kalam_overlap=gulika_overlap,
            )
        )

        # Standalone Abhijit fallback parity for direct PDF verification of an emitted fallback window.
        is_abhijit_fallback = False
        ab_win_bounds = almanac.abhijit_muhurta
        contained_in_abhijit = (
            rule.allow_abhijit_fallback
            and not ab_win_bounds.is_avoided_on_wednesday
            and start_jd >= ab_win_bounds.start_jd_ut - eps
            and end_jd <= ab_win_bounds.end_jd_ut + eps
            and not timing_blockers
        )
        if contained_in_abhijit and verdict == MuhurtaVerdict.NOT_CONSIDERABLE:
            layer_123_ok = (
                not macro_audit.fatal_reasons
                and not macro_audit.eclipse_blackout
                and not panchanga_audit.fatal_reasons
                and not any(
                    c.tara_status == "rejected"
                    or c.is_ashtama_lagna_from_natal_lagna
                    or c.is_ashtama_lagna_from_natal_moon
                    or (
                        c.chandrabala_status == "rejected"
                        and (
                            not eff_policy.chandrashtama_allow_bhanga
                            or eff_policy.strict_purohita_escalations
                            or not any(
                                db.code == "DB_WAXING_BENEFIC_D9_CHANDRASHTAMA"
                                for db in dosha_bhangas
                            )
                        )
                    )
                    for c in compat_audits
                )
                and not mahadosha_audit.sankranti_16_ghati
                and not mahadosha_audit.tithi_gandanta
                and not mahadosha_audit.moon_gandanta
                and not mahadosha_audit.mahapata_dosha
                and (
                    eff_policy.demote_secondary_to_stage4
                    or (
                        not mahadosha_audit.sagraha_chandra
                        and not mahadosha_audit.krura_samyuta
                        and not mahadosha_audit.ekargala_dosha
                    )
                )
            )
            if layer_123_ok:
                is_abhijit_fallback = True
                h8_ok_or_ben = (
                    not lagna_audit.eighth_house_planets
                ) or lagna_audit.h8_benefic_caution_applied
                verdict = (
                    MuhurtaVerdict.FAVOURABLE
                    if (
                        not lagna_audit.eighth_house_planets
                        and h8_ok_or_ben
                        and not cautions
                        and not lagna_audit.fatal_reasons
                    )
                    else MuhurtaVerdict.CAUTION
                )
                cautions = tuple(
                    dict.fromkeys(
                        (
                            *cautions,
                            *(
                                r
                                for r in lagna_audit.fatal_reasons
                                if verdict == MuhurtaVerdict.CAUTION
                            ),
                        )
                    )
                )
                disqualifiers = ()
                all_boosters = tuple(
                    dict.fromkeys(("Standalone Abhijit Muhurtam Fallback", *all_boosters))
                )

        start_deg = _degree_in_slice_lagna(
            start_jd + eps,
            lagna_rashi=lagna_rashi,
            location=location,
            ayanamsa=ayanamsa,
            engine=self._ephemeris,
        )
        end_deg = _degree_in_slice_lagna(
            end_jd - eps,
            lagna_rashi=lagna_rashi,
            location=location,
            ayanamsa=ayanamsa,
            engine=self._ephemeris,
        )
        if end_deg < start_deg and abs(30.0 - end_deg) < 1.0:
            end_deg = 30.0

        snaps: list[MuhurtaPlanetSnapshot] = []
        for body in VEDIC_NINE_PLANETS:
            pos = raw_positions[body]
            p_sign = rashi_from_longitude(pos.longitude)
            p_nak, p_pada, _ = nakshatra_and_pada_from_longitude(pos.longitude)
            snaps.append(
                MuhurtaPlanetSnapshot(
                    body=body,
                    rashi=p_sign,
                    whole_sign_house=whole_sign_house(p_sign, lagna_rashi),
                    degree_in_sign=round(degree_in_sign(pos.longitude), 4),
                    nakshatra_name=p_nak.name,
                    pada=p_pada,
                    is_retrograde=pos.is_retrograde,
                    is_combust=combust_map[body],
                )
            )

        primary_paryaya = compat_audits[0].tarabala_paryaya if compat_audits else None
        prov_ids, conflict_notes = collect_applied_provenance_and_conflicts(
            policy=eff_policy,
            has_partners=bool(compat_audits),
            pitru_or_adhika_active=(macro_audit.is_pitru_paksha or macro_audit.is_adhika_masa),
            gulika_kalam_overlap=gulika_overlap,
            h8_benefic_caution_applied=lagna_audit.h8_benefic_caution_applied,
            h8_malefic_aspect_unprotected=lagna_audit.h8_malefic_aspect_unprotected,
            dosha_bhanga_codes=tuple(db.code for db in dosha_bhangas),
        )

        priest_tier = (
            "shubha"
            if is_abhijit_fallback
            else classify_priest_tier(
                verdict=verdict,
                rule=rule,
                panchanga=panchanga_audit,
                lagna=lagna_audit,
                boosters=boosters_audit,
                cautions=cautions,
                dosha_bhangas=dosha_bhangas,
                bala_traya=bala_traya_summary,
                gulika_kalam_overlap=gulika_overlap,
                is_abhijit_fallback=is_abhijit_fallback,
            )
        )
        highlights = build_auspicious_highlights(
            rule=rule,
            panchanga=panchanga_audit,
            lagna=lagna_audit,
            boosters=boosters_audit,
        )

        window = MuhurtaWindow(
            start_utc=start_utc.astimezone(UTC),
            end_utc=end_utc.astimezone(UTC),
            start_local_iso=start_utc.astimezone(tz).isoformat(),
            end_local_iso=end_utc.astimezone(tz).isoformat(),
            local_date=local_dt,
            duration_minutes=round((end_jd - start_jd) * 1440.0, 2),
            period=period,
            verdict=verdict,
            lagna_rashi=lagna_rashi,
            lagna_start_deg_in_sign=round(start_deg, 3),
            lagna_end_deg_in_sign=round(end_deg, 3),
            d9_lagna_rashi=d9_lagna_rashi,
            panchaka_rahita=lagna_audit.panchaka_rahita,
            pushkara_navamsha=boosters_audit.pushkara_navamsha,
            pushkara_bhaga=boosters_audit.pushkara_bhaga,
            cautions=cautions,
            disqualifiers=disqualifiers,
            boosters=all_boosters,
            scorecard=MuhurtaScorecard(
                layer_1_macro=macro_audit,
                layer_2_panchanga=panchanga_audit,
                layer_3_compatibility=compat_audits,
                layer_4_lagna=lagna_audit,
                layer_5_mahadosha=mahadosha_audit,
                layer_6_boosters=boosters_audit,
                bala_traya=bala_traya_summary,
                dosha_bhangas=dosha_bhangas,
            ),
            kundli_snapshot=MuhurtaKundliSnapshot(
                midpoint_utc=mid_utc,
                ayanamsa_deg=round(aya_deg, 6),
                d1_lagna_rashi=lagna_rashi,
                d1_lagna_longitude=round(lagna_lon, 6),
                d9_lagna_rashi=d9_lagna_rashi,
                planets=tuple(snaps),
            ),
            tarabala_paryaya=primary_paryaya,
            bala_traya=bala_traya_summary,
            bhadra_vasa=panchanga_audit.bhadra_vasa,
            special_yogas=panchanga_audit.special_yogas,
            mahadosha_flags=mahadosha_audit.mahadosha_flags,
            dosha_bhangas=dosha_bhangas,
            is_abhijit_fallback=is_abhijit_fallback,
            gulika_kalam_overlap=gulika_overlap,
            applied_rule_provenance_ids=prov_ids,
            conflict_resolutions=conflict_notes,
            priest_tier=priest_tier if verdict != MuhurtaVerdict.NOT_CONSIDERABLE else None,
            auspicious_highlights=highlights,
        )
        return window, compute_window_score(window)

    async def generate_patrika_pdf(
        self,
        *,
        event_type: MuhurtaEventType,
        start_utc: datetime,
        end_utc: datetime,
        profile_id: UUID | None,
        secondary_profile_id: UUID | None,
        latitude: float | None,
        longitude: float | None,
        iana_timezone: str | None,
        location_name: str | None,
        ayanamsa: Ayanamsa,
        script: PatrikaScript,
        chart_style: PatrikaChartStyle,
        primary_partner_role: Literal["bride", "groom"] = "bride",
        strictness_mode: MuhurtaStrictnessMode = "standard",
        methodology_id: MethodologyId = "telugu_amanta_purohita_v1",
        house_entry_type: HouseEntryType = "nutan",
        door_facing: DoorFacingDirection | None = None,
        owner_user_id: UUID | None,
    ) -> tuple[bytes, str]:
        """Re-verify exact window server-side and render the Turmeric-Cornered Patrika PDF."""
        (
            loc,
            eff_tz,
            eff_name,
            res_primary,
            res_secondary,
        ) = await self._resolve_location_and_partners(
            event_type=event_type,
            profile_id=profile_id,
            secondary_profile_id=secondary_profile_id,
            latitude=latitude,
            longitude=longitude,
            iana_timezone=iana_timezone,
            location_name=location_name,
            ayanamsa=ayanamsa,
            primary_partner_role=primary_partner_role,
            owner_user_id=owner_user_id,
        )

        partners = tuple(p.natal for p in (res_primary, res_secondary) if p is not None)
        stamp = build_methodology_stamp(
            methodology_id=methodology_id,
            ayanamsa=ayanamsa,
            latitude=loc.latitude,
            longitude=loc.longitude,
            iana_timezone=eff_tz,
            engine_version=ENGINE_VERSION,
        )
        cal_label = "Telugu Amanta" if stamp.calendar_system == "amanta" else "Compatibility Legacy"

        def _render_sync() -> tuple[bytes, MuhurtaWindow]:
            window, score = self._reverify_window_sync(
                event_type=event_type,
                start_utc=start_utc,
                end_utc=end_utc,
                location=loc,
                iana_timezone=eff_tz,
                ayanamsa=ayanamsa,
                partners=partners,
                primary_partner_role=primary_partner_role,
                strictness_mode=strictness_mode,
                methodology_id=methodology_id,
                house_entry_type=house_entry_type,
                door_facing=door_facing,
            )
            pdf_bytes = self._pdf_generator.render(
                window=window,
                score=score,
                event_type=event_type,
                script=script,
                chart_style=chart_style,
                location_name=eff_name,
                iana_timezone=eff_tz,
                ayanamsa_label=ayanamsa.value.upper(),
                engine_version=ENGINE_VERSION,
                calendar_label=cal_label,
                primary_native=res_primary.native_info if res_primary else None,
                secondary_native=res_secondary.native_info if res_secondary else None,
                strictness_mode=strictness_mode,
                house_entry_type=house_entry_type,
                door_facing=door_facing,
            )
            return pdf_bytes, window

        async with self._semaphore:
            pdf_bytes, verified_window = await asyncio.to_thread(_render_sync)

        event_slug = _safe_filename_slug(event_type.value)
        filename = f"taravya-sumuhurtam-patrika-{event_slug}-{verified_window.local_date.isoformat()}-{script}.pdf"
        return pdf_bytes, filename
