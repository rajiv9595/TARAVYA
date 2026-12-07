"""Gochar Transits orchestration service with IDOR profile checks and Redis L1 caching."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, time
from typing import Any
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from src.astro_engine.core.ephemeris import EphemerisEngine
from src.astro_engine.core.exceptions import InvalidAstroConfigError
from src.astro_engine.core.timezone import (
    DstAmbiguityPolicy,
    local_to_utc,
    resolve_iana_timezone,
)
from src.astro_engine.core.types import Ayanamsa, GeoLocation, NodeType, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION, canonical_rule_fingerprint
from src.astro_engine.transits import compute_transit_events, compute_transit_snapshot
from src.astro_engine.vedic.chart import compute_vedic_chart
from src.astro_engine.vedic.config import VedicConfig
from src.core.config import Settings
from src.core.exceptions import NotFoundError
from src.repositories.profile_repo import BirthProfileRepository
from src.services.chart_service import ChartComputationEnvelope
from src.services.serializers import serialize_astro_payload

logger = logging.getLogger(__name__)


class TransitService:
    """Computes Gochar transit overlays and planetary ingresses backed by Redis L1 cache."""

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
            logger.warning("Redis transit GET failed cleanly: %s", exc)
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
            logger.warning("Redis transit SET failed cleanly: %s", exc)

    async def _compute_with_cache(
        self,
        *,
        cache_key: str,
        chart_type: str,
        ayanamsa: str,
        node_type: str,
        rule_fingerprint: str,
        birth_profile_id: UUID | None,
        compute_fn: Callable[[], dict[str, Any]],
    ) -> ChartComputationEnvelope:
        etag = (
            '"'
            + hashlib.sha256(
                f"{ENGINE_VERSION}:{chart_type}:{ayanamsa}:none:{node_type}:{rule_fingerprint}".encode()
            ).hexdigest()[:24]
            + '"'
        )

        cached = await self._safe_redis_get(cache_key)
        if cached is not None and isinstance(cached.get("payload"), dict):
            return ChartComputationEnvelope(
                chart_type=chart_type,
                engine_version=ENGINE_VERSION,
                ayanamsa=ayanamsa,
                house_system="whole_sign" if birth_profile_id else "none",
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
            house_system="whole_sign" if birth_profile_id else "none",
            node_type=node_type,
            rule_fingerprint=rule_fingerprint,
            cache_status="computed",
            etag=etag,
            computed_at=now,
            payload=payload,
            birth_profile_id=birth_profile_id,
        )

    async def compute_snapshot(
        self,
        *,
        profile_id: UUID,
        transit_date: date | None,
        transit_time: time | None,
        iana_timezone: str | None,
        latitude: float | None,
        longitude: float | None,
        dst_ambiguity_policy: DstAmbiguityPolicy,
        ayanamsa: Ayanamsa,
        node_type: NodeType,
        include_western_aspects: bool,
        owner_user_id: UUID | None = None,
    ) -> ChartComputationEnvelope:
        """Compute a live/target-moment Gochar overlay on a user-owned BirthProfile."""
        if not ayanamsa.is_sidereal:
            raise InvalidAstroConfigError("Vedic Gochar snapshot requires a sidereal ayanamsa")

        profile = await self._profile_repo.get_by_id(
            profile_id,
            owner_user_id=owner_user_id,
        )
        if profile is None:
            raise NotFoundError(
                f"Birth profile {profile_id} was not found",
                code="PROFILE_NOT_FOUND",
                details={"profile_id": str(profile_id)},
            )

        eff_lat = latitude if latitude is not None else profile.latitude
        eff_lon = longitude if longitude is not None else profile.longitude
        transit_location = GeoLocation(latitude=eff_lat, longitude=eff_lon)

        if iana_timezone is not None and iana_timezone.strip():
            eff_tz = iana_timezone.strip()
        elif latitude is None:
            eff_tz = profile.iana_timezone
        else:
            eff_tz = await asyncio.to_thread(resolve_iana_timezone, eff_lat, eff_lon)

        if transit_date is None:
            # Default to live UTC timestamp truncated to whole seconds when date omitted.
            transit_utc = datetime.now(UTC).replace(microsecond=0)
        else:
            eff_time = transit_time if transit_time is not None else time(12, 0, 0)
            localized = local_to_utc(
                transit_date,
                eff_time,
                eff_tz,
                ambiguity_policy=dst_ambiguity_policy,
            )
            transit_utc = localized.utc_datetime

        rule_fp = canonical_rule_fingerprint(
            "transit_snapshot",
            {
                "profile_id": str(profile.id),
                "transit_utc": transit_utc.isoformat(),
                "lat": round(eff_lat, 6),
                "lon": round(eff_lon, 6),
                "aya": ayanamsa.value,
                "node": node_type.value,
                "western": include_western_aspects,
            },
        )
        cache_key = f"taravya:transit:snap:v1:{ENGINE_VERSION}:{rule_fp}"

        def _run() -> dict[str, Any]:
            natal_cfg = VedicConfig.parashari_reference(ayanamsa=ayanamsa, node_type=node_type)
            natal_chart = compute_vedic_chart(
                local_date=profile.birth_date,
                local_time=profile.birth_time,
                location=GeoLocation(latitude=profile.latitude, longitude=profile.longitude),
                config=natal_cfg,
                engine=self._ephemeris,
                iana_timezone=profile.iana_timezone,
                dst_ambiguity_policy=DstAmbiguityPolicy(profile.dst_ambiguity_policy),
                vimshottari_max_level=1,
            )
            res = compute_transit_snapshot(
                natal_chart=natal_chart,
                transit_utc=transit_utc,
                transit_location=transit_location,
                ayanamsa=ayanamsa,
                node_type=node_type,
                engine=self._ephemeris,
                include_western_aspects=include_western_aspects,
            )
            return serialize_astro_payload(res)

        return await self._compute_with_cache(
            cache_key=cache_key,
            chart_type="transit_snapshot",
            ayanamsa=ayanamsa.value,
            node_type=node_type.value,
            rule_fingerprint=rule_fp,
            birth_profile_id=profile.id,
            compute_fn=_run,
        )

    async def compute_events(
        self,
        *,
        start_date: date,
        end_date: date,
        ayanamsa: Ayanamsa,
        node_type: NodeType,
        bodies: list[PlanetBody],
        include_rashi_ingress: bool,
        include_nakshatra_ingress: bool,
        include_retrograde_stations: bool,
    ) -> ChartComputationEnvelope:
        """Compute globally Redis-cached Rashi/Nakshatra ingresses and Retrograde stations."""
        start_utc = datetime.combine(start_date, time(0, 0, 0), tzinfo=UTC)
        end_utc = datetime.combine(end_date, time(0, 0, 0), tzinfo=UTC)
        bodies_tuple = tuple(bodies)

        rule_fp = canonical_rule_fingerprint(
            "transit_events",
            {
                "start": start_utc.isoformat(),
                "end": end_utc.isoformat(),
                "aya": ayanamsa.value,
                "node": node_type.value,
                "bodies": ",".join(b.value for b in bodies_tuple),
                "rashi": include_rashi_ingress,
                "nak": include_nakshatra_ingress,
                "stations": include_retrograde_stations,
            },
        )
        cache_key = f"taravya:transit:events:v1:{ENGINE_VERSION}:{rule_fp}"

        def _run() -> dict[str, Any]:
            res = compute_transit_events(
                start_utc=start_utc,
                end_utc=end_utc,
                ayanamsa=ayanamsa,
                node_type=node_type,
                engine=self._ephemeris,
                bodies=bodies_tuple,
                include_rashi_ingress=include_rashi_ingress,
                include_nakshatra_ingress=include_nakshatra_ingress,
                include_retrograde_stations=include_retrograde_stations,
            )
            return serialize_astro_payload(res)

        return await self._compute_with_cache(
            cache_key=cache_key,
            chart_type="transit_events",
            ayanamsa=ayanamsa.value,
            node_type=node_type.value,
            rule_fingerprint=rule_fp,
            birth_profile_id=None,
            compute_fn=_run,
        )
