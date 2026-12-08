"""AI-Readiness deterministic orchestration service (Varshaphal, Prashna, Doshas/Remedies)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, time
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.timezone import (
    DstAmbiguityPolicy,
    LocalizedTimestamp,
    resolve_iana_timezone,
)
from src.astro_engine.core.types import Ayanamsa, GeoLocation, NodeType, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION, canonical_rule_fingerprint
from src.astro_engine.vedic.chart import compute_vedic_chart
from src.astro_engine.vedic.config import NodeDignityRule, VedicConfig
from src.astro_engine.vedic.doshas import evaluate_doshas_for_chart
from src.astro_engine.vedic.prashna import (
    compute_prashna_chart,
    compute_prashna_chart_from_utc,
)
from src.astro_engine.vedic.remedies import evaluate_remedies_for_chart
from src.astro_engine.vedic.varshaphal import compute_varshaphal
from src.core.config import Settings
from src.core.exceptions import NotFoundError
from src.repositories.profile_repo import BirthProfileRepository
from src.services.chart_service import ChartComputationEnvelope
from src.services.serializers import serialize_astro_payload

logger = logging.getLogger(__name__)


class AIAnalysisService:
    """Computes Varshaphal, Prashna/KP-249, Doshas & Safe Remedies with fail-open Redis L1."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        redis: Redis | None,
        ephemeris: EphemerisEngine,
        settings: Settings,
        compute_semaphore: asyncio.Semaphore | None = None,
    ) -> None:
        self._session = session
        self._redis = redis
        self._ephemeris = ephemeris
        self._settings = settings
        self._profile_repo = BirthProfileRepository(session)
        self._semaphore = compute_semaphore or asyncio.Semaphore(
            settings.astro_compute_max_concurrency
        )

    async def _safe_redis_get(self, key: str) -> dict[str, Any] | None:
        if self._redis is None:
            return None
        try:
            raw = await self._redis.get(key)
        except RedisError as exc:
            logger.warning("Redis M7 GET failed cleanly: %s", exc)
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
            logger.warning("Redis M7 SET failed cleanly: %s", exc)

    async def _compute_with_redis_l1(
        self,
        *,
        cache_key: str,
        chart_type: str,
        ayanamsa: str,
        house_system: str,
        node_type: str,
        rule_fingerprint: str,
        birth_profile_id: UUID | None,
        compute_fn: Callable[[], dict[str, Any]],
    ) -> ChartComputationEnvelope:
        etag = (
            '"'
            + hashlib.sha256(
                f"{ENGINE_VERSION}:{chart_type}:{ayanamsa}:{house_system}:{node_type}:{rule_fingerprint}".encode()
            ).hexdigest()[:24]
            + '"'
        )

        cached = await self._safe_redis_get(cache_key)
        if cached is not None and isinstance(cached.get("payload"), dict):
            return ChartComputationEnvelope(
                chart_type=chart_type,
                engine_version=ENGINE_VERSION,
                ayanamsa=ayanamsa,
                house_system=house_system,
                node_type=node_type,
                rule_fingerprint=rule_fingerprint,
                cache_status="redis_hit",
                etag=etag,
                computed_at=datetime.fromisoformat(str(cached["computed_at"])),
                payload=cached["payload"],
                birth_profile_id=birth_profile_id,
            )

        async with self._semaphore:
            payload = await asyncio.to_thread(compute_fn)

        now = datetime.now(UTC)
        await self._safe_redis_set(
            cache_key,
            {"computed_at": now.isoformat(), "payload": payload},
        )
        return ChartComputationEnvelope(
            chart_type=chart_type,
            engine_version=ENGINE_VERSION,
            ayanamsa=ayanamsa,
            house_system=house_system,
            node_type=node_type,
            rule_fingerprint=rule_fingerprint,
            cache_status="computed",
            etag=etag,
            computed_at=now,
            payload=payload,
            birth_profile_id=birth_profile_id,
        )

    async def _load_owned_profile(self, profile_id: UUID, owner_user_id: UUID | None) -> Any:
        profile = await self._profile_repo.get_by_id(profile_id, owner_user_id=owner_user_id)
        if profile is None:
            raise NotFoundError(
                f"Birth profile {profile_id} was not found",
                code="PROFILE_NOT_FOUND",
                details={"profile_id": str(profile_id)},
            )
        return profile

    async def compute_varshaphal(
        self,
        *,
        profile_id: UUID,
        varsha_year: int,
        varsha_latitude: float | None,
        varsha_longitude: float | None,
        iana_timezone: str | None,
        ayanamsa: Ayanamsa,
        node_type: NodeType,
        owner_user_id: UUID | None = None,
    ) -> ChartComputationEnvelope:
        """Compute Annual Solar Return (Varshaphal) for an owned BirthProfile."""
        if not ayanamsa.is_sidereal:
            raise InvalidAstroConfigError("Tajika Varshaphal requires a sidereal ayanamsa")

        profile = await self._load_owned_profile(profile_id, owner_user_id)
        eff_lat = varsha_latitude if varsha_latitude is not None else profile.latitude
        eff_lon = varsha_longitude if varsha_longitude is not None else profile.longitude
        if iana_timezone is not None and iana_timezone.strip():
            eff_tz = iana_timezone.strip()
        elif varsha_latitude is None:
            eff_tz = profile.iana_timezone
        else:
            eff_tz = await asyncio.to_thread(resolve_iana_timezone, eff_lat, eff_lon)

        rule_fp = canonical_rule_fingerprint(
            "m7_varshaphal",
            {
                "profile_id": str(profile.id),
                "year": varsha_year,
                "lat": round(eff_lat, 6),
                "lon": round(eff_lon, 6),
                "tz": eff_tz,
                "aya": ayanamsa.value,
                "node": node_type.value,
            },
        )
        cache_key = f"taravya:m7:varshaphal:v1:{ENGINE_VERSION}:{rule_fp}"

        def _run() -> dict[str, Any]:
            cfg = VedicConfig.parashari_reference(ayanamsa=ayanamsa, node_type=node_type)
            natal = compute_vedic_chart(
                local_date=profile.birth_date,
                local_time=profile.birth_time,
                location=GeoLocation(latitude=profile.latitude, longitude=profile.longitude),
                config=cfg,
                engine=self._ephemeris,
                iana_timezone=profile.iana_timezone,
                dst_ambiguity_policy=DstAmbiguityPolicy(profile.dst_ambiguity_policy),
                vimshottari_max_level=1,
            )
            res = compute_varshaphal(
                natal_chart=natal,
                varsha_year=varsha_year,
                engine=self._ephemeris,
                varsha_location=GeoLocation(latitude=eff_lat, longitude=eff_lon),
                varsha_iana_timezone=eff_tz,
                ayanamsa=ayanamsa,
                node_type=node_type,
            )
            return serialize_astro_payload(res)

        return await self._compute_with_redis_l1(
            cache_key=cache_key,
            chart_type="varshaphal",
            ayanamsa=ayanamsa.value,
            house_system="whole_sign",
            node_type=node_type.value,
            rule_fingerprint=rule_fp,
            birth_profile_id=profile.id,
            compute_fn=_run,
        )

    async def compute_prashna(
        self,
        *,
        local_date: date | None,
        local_time: time | None,
        latitude: float,
        longitude: float,
        iana_timezone: str | None,
        dst_ambiguity_policy: DstAmbiguityPolicy,
        ayanamsa: Ayanamsa,
        node_type: NodeType,
        kp_horary_number: int | None,
    ) -> ChartComputationEnvelope:
        """Compute Vedic Prashna + KP Horary (1..249) or query-moment KP chart."""
        if not ayanamsa.is_sidereal:
            raise InvalidAstroConfigError("Prashna calculation requires a sidereal ayanamsa")

        eff_tz = (
            iana_timezone.strip()
            if iana_timezone is not None and iana_timezone.strip()
            else await asyncio.to_thread(resolve_iana_timezone, latitude, longitude)
        )
        location = GeoLocation(latitude=latitude, longitude=longitude)

        if local_date is None:
            now_utc = datetime.now(UTC).replace(microsecond=0)
            local_dt = now_utc.astimezone(ZoneInfo(eff_tz))
            offset_td = local_dt.utcoffset()
            localized_live = LocalizedTimestamp(
                local_datetime=local_dt.replace(tzinfo=None),
                utc_datetime=now_utc,
                iana_timezone=eff_tz,
                utc_offset_seconds=int(offset_td.total_seconds()) if offset_td else 0,
                fold=local_dt.fold,
                is_ambiguous=False,
            )
            moment_key = now_utc.isoformat()
        else:
            eff_time = local_time if local_time is not None else time(12, 0, 0)
            localized_live = None
            moment_key = f"{local_date.isoformat()}T{eff_time.isoformat()}"

        rule_fp = canonical_rule_fingerprint(
            "m7_prashna",
            {
                "moment": moment_key,
                "lat": round(latitude, 6),
                "lon": round(longitude, 6),
                "tz": eff_tz,
                "dst": dst_ambiguity_policy.value,
                "aya": ayanamsa.value,
                "node": node_type.value,
                "kp_num": kp_horary_number if kp_horary_number is not None else 0,
            },
        )
        cache_key = f"taravya:m7:prashna:v1:{ENGINE_VERSION}:{rule_fp}"

        def _run() -> dict[str, Any]:
            if local_date is not None:
                eff_t = local_time if local_time is not None else time(12, 0, 0)
                res = compute_prashna_chart(
                    local_date=local_date,
                    local_time=eff_t,
                    location=location,
                    engine=self._ephemeris,
                    iana_timezone=eff_tz,
                    dst_ambiguity_policy=dst_ambiguity_policy,
                    ayanamsa=ayanamsa,
                    node_type=node_type,
                    kp_horary_number=kp_horary_number,
                )
            else:
                if localized_live is None:
                    raise InvalidAstroConfigError("Prashna live moment could not be initialized")
                res = compute_prashna_chart_from_utc(
                    utc_dt=localized_live.utc_datetime,
                    localized_query=localized_live,
                    location=location,
                    engine=self._ephemeris,
                    ayanamsa=ayanamsa,
                    node_type=node_type,
                    kp_horary_number=kp_horary_number,
                )
            return serialize_astro_payload(res)

        return await self._compute_with_redis_l1(
            cache_key=cache_key,
            chart_type="prashna",
            ayanamsa=ayanamsa.value,
            house_system="placidus",
            node_type=node_type.value,
            rule_fingerprint=rule_fp,
            birth_profile_id=None,
            compute_fn=_run,
        )

    async def compute_doshas_and_remedies(
        self,
        *,
        profile_id: UUID,
        ayanamsa: Ayanamsa,
        node_type: NodeType,
        node_dignity_rule: NodeDignityRule,
        owner_user_id: UUID | None = None,
    ) -> ChartComputationEnvelope:
        """Compute Dosha Detector, 64th Navamsha/22nd Drekkana, Special Points & Safe Remedies."""
        if not ayanamsa.is_sidereal:
            raise InvalidAstroConfigError("Dosha & Remedy analysis requires a sidereal ayanamsa")

        profile = await self._load_owned_profile(profile_id, owner_user_id)
        rule_fp = canonical_rule_fingerprint(
            "m7_doshas_remedies",
            {
                "profile_id": str(profile.id),
                "aya": ayanamsa.value,
                "node": node_type.value,
                "node_dig": node_dignity_rule.value,
            },
        )
        cache_key = f"taravya:m7:doshas_remedies:v1:{ENGINE_VERSION}:{rule_fp}"

        def _run() -> dict[str, Any]:
            cfg = replace(
                VedicConfig.parashari_reference(ayanamsa=ayanamsa, node_type=node_type),
                node_dignity_rule=node_dignity_rule,
            )
            natal = compute_vedic_chart(
                local_date=profile.birth_date,
                local_time=profile.birth_time,
                location=GeoLocation(latitude=profile.latitude, longitude=profile.longitude),
                config=cfg,
                engine=self._ephemeris,
                iana_timezone=profile.iana_timezone,
                dst_ambiguity_policy=DstAmbiguityPolicy(profile.dst_ambiguity_policy),
                vimshottari_max_level=1,
            )
            doshas = evaluate_doshas_for_chart(natal)
            remedies = evaluate_remedies_for_chart(natal)
            return {
                "engine_version": ENGINE_VERSION,
                "ayanamsa": ayanamsa.value,
                "node_type": node_type.value,
                "lagna_rashi": int(natal.lagna_rashi),
                "moon_rashi": int(natal.planets[PlanetBody.MOON].rashi),
                "doshas_and_vulnerabilities": serialize_astro_payload(doshas),
                "functional_and_remedies": serialize_astro_payload(remedies),
            }

        return await self._compute_with_redis_l1(
            cache_key=cache_key,
            chart_type="doshas_and_remedies",
            ayanamsa=ayanamsa.value,
            house_system="whole_sign",
            node_type=node_type.value,
            rule_fingerprint=rule_fp,
            birth_profile_id=profile.id,
            compute_fn=_run,
        )
