"""Chart orchestration, 2-tier caching, single-flight Redis lock, and thread offloading."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time as monotonic_time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Any, Final, Literal, cast
from uuid import UUID, uuid4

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
from src.astro_engine.core.types import Ayanamsa, GeoLocation, HouseSystem, NodeType, PlanetBody
from src.astro_engine.core.versioning import ENGINE_VERSION, canonical_rule_fingerprint
from src.astro_engine.jaimini.chart import compute_jaimini_chart
from src.astro_engine.jaimini.config import JaiminiConfig
from src.astro_engine.kp.chart import compute_kp_chart
from src.astro_engine.kp.config import KPConfig
from src.astro_engine.numerology.calculator import NumerologyConfig, calculate_numerology
from src.astro_engine.vedic.chart import compute_vedic_chart
from src.astro_engine.vedic.config import ManglikConfig, VedicConfig
from src.astro_engine.vedic.constants import rashi_from_longitude
from src.astro_engine.vedic.matchmaking import calculate_ashtakoota, evaluate_manglik_dosha
from src.astro_engine.vedic.panchang import calculate_panchang
from src.astro_engine.vedic.planets import calculate_vedic_planets
from src.astro_engine.western.chart import compute_western_chart
from src.astro_engine.western.config import WesternConfig
from src.core.config import Settings
from src.core.exceptions import NotFoundError
from src.models.birth_profile import BirthProfile
from src.repositories.profile_repo import BirthProfileRepository
from src.repositories.snapshot_repo import ChartSnapshotRepository
from src.services.serializers import serialize_astro_payload

logger = logging.getLogger(__name__)

_NONE_TOKEN: Final[str] = "none"  # noqa: S105

_UNLOCK_LUA: Final[str] = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"""


@dataclass(frozen=True, slots=True)
class ChartComputationEnvelope:
    """Returned chart payload paired with cache lineage and ETag metadata."""

    chart_type: str
    engine_version: str
    ayanamsa: str
    house_system: str
    node_type: str
    rule_fingerprint: str
    cache_status: Literal["redis_hit", "postgres_hit", "computed"]
    etag: str
    computed_at: datetime
    payload: dict[str, Any]
    snapshot_id: UUID | None = None
    birth_profile_id: UUID | None = None


class ChartService:
    """Coordinates L1 Redis, L2 PostgreSQL, distributed single-flight locking, and compute."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        redis: Redis,
        ephemeris: EphemerisEngine,
        settings: Settings,
        compute_semaphore: asyncio.Semaphore | None = None,
    ) -> None:
        self._session = session
        self._redis = redis
        self._ephemeris = ephemeris
        self._settings = settings
        self._profile_repo = BirthProfileRepository(session)
        self._snapshot_repo = ChartSnapshotRepository(session)
        self._semaphore = compute_semaphore or asyncio.Semaphore(
            settings.astro_compute_max_concurrency
        )

    async def compute_vedic(
        self,
        *,
        profile_id: UUID,
        config: VedicConfig,
        vimshottari_max_level: int = 4,
        owner_user_id: UUID | None = None,
    ) -> ChartComputationEnvelope:
        """Compute or retrieve a versioned Vedic Parashari chart."""
        profile = await self._require_profile(profile_id, owner_user_id=owner_user_id)
        rule_fp = canonical_rule_fingerprint(
            "vedic_api",
            {"cfg": config.fingerprint(), "vim_level": vimshottari_max_level},
        )
        return await self._compute_or_load_profile_snapshot(
            profile=profile,
            chart_type="vedic",
            ayanamsa=config.ayanamsa.value,
            house_system=config.house_system.value,
            node_type=config.node_type.value,
            rule_fingerprint=rule_fp,
            compute_fn=lambda: serialize_astro_payload(
                compute_vedic_chart(
                    local_date=profile.birth_date,
                    local_time=profile.birth_time,
                    location=GeoLocation(latitude=profile.latitude, longitude=profile.longitude),
                    config=config,
                    engine=self._ephemeris,
                    iana_timezone=profile.iana_timezone,
                    dst_ambiguity_policy=DstAmbiguityPolicy(profile.dst_ambiguity_policy),
                    vimshottari_max_level=vimshottari_max_level,
                )
            ),
        )

    async def compute_kp(
        self,
        *,
        profile_id: UUID,
        config: KPConfig,
        owner_user_id: UUID | None = None,
    ) -> ChartComputationEnvelope:
        """Compute or retrieve a versioned Krishnamurti Paddhati (KP) chart."""
        profile = await self._require_profile(profile_id, owner_user_id=owner_user_id)
        return await self._compute_or_load_profile_snapshot(
            profile=profile,
            chart_type="kp",
            ayanamsa=config.ayanamsa.value,
            house_system=HouseSystem.PLACIDUS.value,
            node_type=config.node_type.value,
            rule_fingerprint=config.fingerprint(),
            compute_fn=lambda: serialize_astro_payload(
                compute_kp_chart(
                    local_date=profile.birth_date,
                    local_time=profile.birth_time,
                    location=GeoLocation(latitude=profile.latitude, longitude=profile.longitude),
                    config=config,
                    engine=self._ephemeris,
                    iana_timezone=profile.iana_timezone,
                    dst_ambiguity_policy=DstAmbiguityPolicy(profile.dst_ambiguity_policy),
                )
            ),
        )

    async def compute_jaimini(
        self,
        *,
        profile_id: UUID,
        config: JaiminiConfig,
        include_antardasha: bool = True,
        owner_user_id: UUID | None = None,
    ) -> ChartComputationEnvelope:
        """Compute or retrieve a versioned Jaimini Sutras chart."""
        profile = await self._require_profile(profile_id, owner_user_id=owner_user_id)
        rule_fp = canonical_rule_fingerprint(
            "jaimini_api",
            {"cfg": config.fingerprint(), "antardasha": include_antardasha},
        )
        return await self._compute_or_load_profile_snapshot(
            profile=profile,
            chart_type="jaimini",
            ayanamsa=config.ayanamsa.value,
            house_system=_NONE_TOKEN,
            node_type=config.node_type.value,
            rule_fingerprint=rule_fp,
            compute_fn=lambda: serialize_astro_payload(
                compute_jaimini_chart(
                    local_date=profile.birth_date,
                    local_time=profile.birth_time,
                    location=GeoLocation(latitude=profile.latitude, longitude=profile.longitude),
                    config=config,
                    engine=self._ephemeris,
                    iana_timezone=profile.iana_timezone,
                    dst_ambiguity_policy=DstAmbiguityPolicy(profile.dst_ambiguity_policy),
                    include_antardasha=include_antardasha,
                )
            ),
        )

    async def compute_western(
        self,
        *,
        profile_id: UUID,
        config: WesternConfig,
        owner_user_id: UUID | None = None,
    ) -> ChartComputationEnvelope:
        """Compute or retrieve a versioned Western Tropical chart."""
        profile = await self._require_profile(profile_id, owner_user_id=owner_user_id)
        return await self._compute_or_load_profile_snapshot(
            profile=profile,
            chart_type="western",
            ayanamsa=Ayanamsa.TROPICAL.value,
            house_system=config.house_system.value,
            node_type=config.node_type.value,
            rule_fingerprint=config.fingerprint(),
            compute_fn=lambda: serialize_astro_payload(
                compute_western_chart(
                    local_date=profile.birth_date,
                    local_time=profile.birth_time,
                    location=GeoLocation(latitude=profile.latitude, longitude=profile.longitude),
                    config=config,
                    engine=self._ephemeris,
                    iana_timezone=profile.iana_timezone,
                    dst_ambiguity_policy=DstAmbiguityPolicy(profile.dst_ambiguity_policy),
                )
            ),
        )

    async def compute_numerology(
        self,
        *,
        profile_id: UUID,
        config: NumerologyConfig,
        target_date: date,
        full_name: str | None = None,
        owner_user_id: UUID | None = None,
    ) -> ChartComputationEnvelope:
        """Compute or retrieve a versioned Numerology profile for a BirthProfile."""
        profile = await self._require_profile(profile_id, owner_user_id=owner_user_id)
        effective_name = (full_name if full_name is not None else profile.name).strip()
        rule_fp = canonical_rule_fingerprint(
            "numerology_api",
            {
                "cfg": config.fingerprint(),
                "target_date": target_date.isoformat(),
                "name": effective_name.upper(),
            },
        )
        return await self._compute_or_load_profile_snapshot(
            profile=profile,
            chart_type="numerology",
            ayanamsa=_NONE_TOKEN,
            house_system=_NONE_TOKEN,
            node_type=_NONE_TOKEN,
            rule_fingerprint=rule_fp,
            compute_fn=lambda: serialize_astro_payload(
                calculate_numerology(
                    effective_name,
                    profile.birth_date,
                    target_date=target_date,
                    config=config,
                )
            ),
        )

    async def compute_panchang_for_profile(
        self,
        *,
        profile_id: UUID,
        ayanamsa: Ayanamsa,
        node_type: NodeType,
        sunrise_convention: Any,
        include_almanac: bool = True,
        owner_user_id: UUID | None = None,
    ) -> ChartComputationEnvelope:
        """Compute or retrieve sunrise-anchored Panchang tied to a BirthProfile."""
        if not ayanamsa.is_sidereal:
            raise InvalidAstroConfigError("Vedic Panchang requires a sidereal ayanamsa")
        profile = await self._require_profile(profile_id, owner_user_id=owner_user_id)
        rule_fp = canonical_rule_fingerprint(
            "panchang_api",
            {
                "sunrise_convention": sunrise_convention.value,
                "almanac": include_almanac,
            },
        )

        def _run() -> dict[str, Any]:
            loc = GeoLocation(latitude=profile.latitude, longitude=profile.longitude)
            localized = local_to_utc(
                profile.birth_date,
                profile.birth_time,
                profile.iana_timezone,
                ambiguity_policy=DstAmbiguityPolicy(profile.dst_ambiguity_policy),
            )
            jd_info = self._ephemeris.compute_julian_day_info(localized.utc_datetime)
            panchang = calculate_panchang(
                jd_info.jd_ut,
                loc,
                iana_timezone=localized.iana_timezone,
                ayanamsa=ayanamsa,
                node_type=node_type,
                sunrise_convention=sunrise_convention,
                engine=self._ephemeris,
                include_almanac=include_almanac,
            )
            return serialize_astro_payload(panchang)

        return await self._compute_or_load_profile_snapshot(
            profile=profile,
            chart_type="panchang",
            ayanamsa=ayanamsa.value,
            house_system=_NONE_TOKEN,
            node_type=node_type.value,
            rule_fingerprint=rule_fp,
            compute_fn=_run,
        )

    async def compute_panchang_adhoc(
        self,
        *,
        local_date: date,
        local_time: time,
        latitude: float,
        longitude: float,
        iana_timezone: str | None,
        dst_ambiguity_policy: DstAmbiguityPolicy,
        ayanamsa: Ayanamsa,
        node_type: NodeType,
        sunrise_convention: Any,
        include_almanac: bool = True,
    ) -> ChartComputationEnvelope:
        """Compute sunrise-anchored Panchang for an arbitrary date/location using Redis L1."""
        if not ayanamsa.is_sidereal:
            raise InvalidAstroConfigError("Vedic Panchang requires a sidereal ayanamsa")
        location = GeoLocation(latitude=latitude, longitude=longitude)
        zone = (
            iana_timezone.strip()
            if iana_timezone is not None and iana_timezone.strip()
            else await asyncio.to_thread(
                resolve_iana_timezone,
                location.latitude,
                location.longitude,
            )
        )
        rule_fp = canonical_rule_fingerprint(
            "panchang_adhoc",
            {
                "date": local_date.isoformat(),
                "time": local_time.isoformat(),
                "lat": round(location.latitude, 6),
                "lon": round(location.longitude, 6),
                "tz": zone,
                "dst": dst_ambiguity_policy.value,
                "aya": ayanamsa.value,
                "node": node_type.value,
                "sunrise": sunrise_convention.value,
                "almanac": include_almanac,
            },
        )
        cache_key = f"taravya:panchang:v1:{ENGINE_VERSION}:{rule_fp}"

        def _run() -> dict[str, Any]:
            localized = local_to_utc(
                local_date,
                local_time,
                zone,
                ambiguity_policy=dst_ambiguity_policy,
            )
            jd_info = self._ephemeris.compute_julian_day_info(localized.utc_datetime)
            res = calculate_panchang(
                jd_info.jd_ut,
                location,
                iana_timezone=localized.iana_timezone,
                ayanamsa=ayanamsa,
                node_type=node_type,
                sunrise_convention=sunrise_convention,
                engine=self._ephemeris,
                include_almanac=include_almanac,
            )
            return serialize_astro_payload(res)

        return await self._compute_with_redis_l1(
            cache_key=cache_key,
            chart_type="panchang",
            ayanamsa=ayanamsa.value,
            house_system=_NONE_TOKEN,
            node_type=node_type.value,
            rule_fingerprint=rule_fp,
            compute_fn=_run,
        )

    async def compute_matchmaking(
        self,
        *,
        bride_profile_id: UUID,
        groom_profile_id: UUID,
        ayanamsa: Ayanamsa,
        node_type: NodeType,
        manglik_config: ManglikConfig,
        owner_user_id: UUID | None = None,
    ) -> ChartComputationEnvelope:
        """Compute 36-point Ashtakoota + bilateral Manglik assessment for two profiles."""
        if not ayanamsa.is_sidereal:
            raise InvalidAstroConfigError("Vedic matchmaking requires a sidereal ayanamsa")

        bride = await self._require_profile(bride_profile_id, owner_user_id=owner_user_id)
        groom = await self._require_profile(groom_profile_id, owner_user_id=owner_user_id)
        reference_cfg = VedicConfig.parashari_reference(
            ayanamsa=ayanamsa,
            house_system=HouseSystem.WHOLE_SIGN,
            node_type=node_type,
        )

        rule_fp = canonical_rule_fingerprint(
            "matchmaking",
            {
                "bride": str(bride_profile_id),
                "groom": str(groom_profile_id),
                "aya": ayanamsa.value,
                "node": node_type.value,
                "h2": manglik_config.include_house_2,
                "moon": manglik_config.from_moon,
                "venus": manglik_config.from_venus,
                "cancel": manglik_config.apply_cancellations,
            },
        )
        cache_key = f"taravya:matchmaking:v1:{ENGINE_VERSION}:{rule_fp}"

        def _run() -> dict[str, Any]:
            def _planets_for(p: BirthProfile) -> tuple[Any, dict[PlanetBody, Any]]:
                loc = GeoLocation(latitude=p.latitude, longitude=p.longitude)
                loc_ts = local_to_utc(
                    p.birth_date,
                    p.birth_time,
                    p.iana_timezone,
                    ambiguity_policy=DstAmbiguityPolicy(p.dst_ambiguity_policy),
                )
                jd_info = self._ephemeris.compute_julian_day_info(loc_ts.utc_datetime)
                lagna_lon, _bounds, states = calculate_vedic_planets(
                    jd_info.jd_ut,
                    loc,
                    ayanamsa=ayanamsa,
                    node_type=node_type,
                    bhava_system=reference_cfg.bhava_system,
                    combustion_orbs=reference_cfg.combustion_orbs,
                    stationary_thresholds=reference_cfg.stationary_thresholds,
                    graha_yuddha_orb_deg=reference_cfg.graha_yuddha_orb_deg,
                    engine=self._ephemeris,
                )
                return rashi_from_longitude(lagna_lon), states

            bride_lagna, bride_states = _planets_for(bride)
            groom_lagna, groom_states = _planets_for(groom)
            ashtakoota = calculate_ashtakoota(
                bride_states[PlanetBody.MOON].longitude,
                groom_states[PlanetBody.MOON].longitude,
            )
            bride_manglik = evaluate_manglik_dosha(bride_lagna, bride_states, config=manglik_config)
            groom_manglik = evaluate_manglik_dosha(groom_lagna, groom_states, config=manglik_config)
            return serialize_astro_payload(
                {
                    "bride_profile_id": str(bride_profile_id),
                    "groom_profile_id": str(groom_profile_id),
                    "ashtakoota": ashtakoota,
                    "bride_manglik": bride_manglik,
                    "groom_manglik": groom_manglik,
                }
            )

        return await self._compute_with_redis_l1(
            cache_key=cache_key,
            chart_type="matchmaking",
            ayanamsa=ayanamsa.value,
            house_system=_NONE_TOKEN,
            node_type=node_type.value,
            rule_fingerprint=rule_fp,
            compute_fn=_run,
        )

    async def _require_profile(
        self,
        profile_id: UUID,
        *,
        owner_user_id: UUID | None = None,
    ) -> BirthProfile:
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
        return profile

    @staticmethod
    def _build_etag(
        *,
        chart_type: str,
        ayanamsa: str,
        house_system: str,
        node_type: str,
        rule_fingerprint: str,
    ) -> str:
        digest = hashlib.sha256(
            f"{ENGINE_VERSION}:{chart_type}:{ayanamsa}:{house_system}:{node_type}:{rule_fingerprint}".encode()
        ).hexdigest()[:24]
        return f'"{digest}"'

    async def _safe_redis_get(self, key: str) -> dict[str, Any] | None:
        try:
            raw = await self._redis.get(key)
        except RedisError as exc:
            logger.warning("Redis L1 GET failed cleanly; falling back to PostgreSQL: %s", exc)
            return None
        if not raw:
            return None
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if not isinstance(parsed, dict):
            return None
        return parsed

    async def _safe_redis_set(self, key: str, envelope_dict: dict[str, Any]) -> None:
        try:
            await self._redis.set(
                key,
                json.dumps(envelope_dict, separators=(",", ":")),
                ex=self._settings.chart_cache_ttl_seconds,
            )
        except RedisError as exc:
            logger.warning(
                "Redis L1 SET failed cleanly; response still persisted/returned: %s", exc
            )

    async def _safe_acquire_lock(self, lock_key: str) -> tuple[bool, str | None, bool]:
        """Return ``(acquired, token, redis_degraded)``."""
        token = uuid4().hex
        try:
            ok = await self._redis.set(
                lock_key,
                token,
                nx=True,
                ex=self._settings.chart_lock_ttl_seconds,
            )
        except RedisError as exc:
            logger.warning("Redis single-flight lock unavailable; proceeding without lock: %s", exc)
            return False, None, True
        return bool(ok), (token if ok else None), False

    async def _safe_release_lock(self, lock_key: str, token: str | None) -> None:
        if token is None:
            return
        try:
            await cast(Any, self._redis.eval(_UNLOCK_LUA, 1, lock_key, token))
        except RedisError as exc:
            logger.warning("Redis single-flight lock release failed: %s", exc)

    async def _run_offloaded(self, compute_fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        async with self._semaphore:
            return await asyncio.to_thread(compute_fn)

    async def _compute_or_load_profile_snapshot(
        self,
        *,
        profile: BirthProfile,
        chart_type: str,
        ayanamsa: str,
        house_system: str,
        node_type: str,
        rule_fingerprint: str,
        compute_fn: Callable[[], dict[str, Any]],
    ) -> ChartComputationEnvelope:
        cache_key = (
            f"taravya:snapshot:v1:{chart_type}:{profile.id}:"
            f"{ENGINE_VERSION}:{ayanamsa}:{house_system}:{node_type}:{rule_fingerprint}"
        )
        lock_key = f"taravya:lock:v1:{hashlib.sha256(cache_key.encode()).hexdigest()[:32]}"
        etag = self._build_etag(
            chart_type=chart_type,
            ayanamsa=ayanamsa,
            house_system=house_system,
            node_type=node_type,
            rule_fingerprint=rule_fingerprint,
        )

        # Tier 1: Redis L1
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
                snapshot_id=UUID(str(cached["snapshot_id"])) if cached.get("snapshot_id") else None,
                birth_profile_id=profile.id,
            )

        # Tier 2: PostgreSQL L2
        existing = await self._snapshot_repo.get_by_version_key(
            birth_profile_id=profile.id,
            chart_type=chart_type,
            engine_version=ENGINE_VERSION,
            ayanamsa=ayanamsa,
            house_system=house_system,
            node_type=node_type,
            rule_fingerprint=rule_fingerprint,
        )
        if existing is not None:
            await self._safe_redis_set(
                cache_key,
                {
                    "snapshot_id": str(existing.id),
                    "computed_at": existing.computed_at.isoformat(),
                    "payload": existing.payload,
                },
            )
            return ChartComputationEnvelope(
                chart_type=chart_type,
                engine_version=existing.engine_version,
                ayanamsa=existing.ayanamsa,
                house_system=existing.house_system,
                node_type=existing.node_type,
                rule_fingerprint=existing.rule_fingerprint,
                cache_status="postgres_hit",
                etag=etag,
                computed_at=existing.computed_at,
                payload=existing.payload,
                snapshot_id=existing.id,
                birth_profile_id=profile.id,
            )

        # Tier 3: Bounded single-flight Redis lock + re-check + offloaded compute + PG upsert
        acquired, token, degraded = await self._safe_acquire_lock(lock_key)
        if not acquired and not degraded:
            deadline = monotonic_time.monotonic() + self._settings.chart_lock_wait_timeout_seconds
            while monotonic_time.monotonic() < deadline:
                await asyncio.sleep(0.05)
                waited_cached = await self._safe_redis_get(cache_key)
                if waited_cached is not None and isinstance(waited_cached.get("payload"), dict):
                    return ChartComputationEnvelope(
                        chart_type=chart_type,
                        engine_version=ENGINE_VERSION,
                        ayanamsa=ayanamsa,
                        house_system=house_system,
                        node_type=node_type,
                        rule_fingerprint=rule_fingerprint,
                        cache_status="redis_hit",
                        etag=etag,
                        computed_at=datetime.fromisoformat(str(waited_cached["computed_at"])),
                        payload=waited_cached["payload"],
                        snapshot_id=(
                            UUID(str(waited_cached["snapshot_id"]))
                            if waited_cached.get("snapshot_id")
                            else None
                        ),
                        birth_profile_id=profile.id,
                    )
            acquired, token, _ = await self._safe_acquire_lock(lock_key)

        try:
            # Double-check L2 before computing
            existing_after = await self._snapshot_repo.get_by_version_key(
                birth_profile_id=profile.id,
                chart_type=chart_type,
                engine_version=ENGINE_VERSION,
                ayanamsa=ayanamsa,
                house_system=house_system,
                node_type=node_type,
                rule_fingerprint=rule_fingerprint,
            )
            if existing_after is not None:
                await self._safe_redis_set(
                    cache_key,
                    {
                        "snapshot_id": str(existing_after.id),
                        "computed_at": existing_after.computed_at.isoformat(),
                        "payload": existing_after.payload,
                    },
                )
                return ChartComputationEnvelope(
                    chart_type=chart_type,
                    engine_version=existing_after.engine_version,
                    ayanamsa=existing_after.ayanamsa,
                    house_system=existing_after.house_system,
                    node_type=existing_after.node_type,
                    rule_fingerprint=existing_after.rule_fingerprint,
                    cache_status="postgres_hit",
                    etag=etag,
                    computed_at=existing_after.computed_at,
                    payload=existing_after.payload,
                    snapshot_id=existing_after.id,
                    birth_profile_id=profile.id,
                )

            payload = await self._run_offloaded(compute_fn)
            snapshot, created = await self._snapshot_repo.get_or_create_snapshot(
                birth_profile_id=profile.id,
                chart_type=chart_type,
                engine_version=ENGINE_VERSION,
                ayanamsa=ayanamsa,
                house_system=house_system,
                node_type=node_type,
                rule_fingerprint=rule_fingerprint,
                payload=payload,
            )
            await self._session.commit()
            await self._safe_redis_set(
                cache_key,
                {
                    "snapshot_id": str(snapshot.id),
                    "computed_at": snapshot.computed_at.isoformat(),
                    "payload": snapshot.payload,
                },
            )
            return ChartComputationEnvelope(
                chart_type=chart_type,
                engine_version=snapshot.engine_version,
                ayanamsa=snapshot.ayanamsa,
                house_system=snapshot.house_system,
                node_type=snapshot.node_type,
                rule_fingerprint=snapshot.rule_fingerprint,
                cache_status="computed" if created else "postgres_hit",
                etag=etag,
                computed_at=snapshot.computed_at,
                payload=snapshot.payload,
                snapshot_id=snapshot.id,
                birth_profile_id=profile.id,
            )
        finally:
            await self._safe_release_lock(lock_key, token)

    async def _compute_with_redis_l1(
        self,
        *,
        cache_key: str,
        chart_type: str,
        ayanamsa: str,
        house_system: str,
        node_type: str,
        rule_fingerprint: str,
        compute_fn: Callable[[], dict[str, Any]],
    ) -> ChartComputationEnvelope:
        etag = self._build_etag(
            chart_type=chart_type,
            ayanamsa=ayanamsa,
            house_system=house_system,
            node_type=node_type,
            rule_fingerprint=rule_fingerprint,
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
            )

        payload = await self._run_offloaded(compute_fn)
        now = datetime.now(UTC)
        await self._safe_redis_set(
            cache_key,
            {
                "computed_at": now.isoformat(),
                "payload": payload,
            },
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
        )
