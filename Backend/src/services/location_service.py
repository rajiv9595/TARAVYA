"""Server-side proxy for Geoapify Address Autocomplete with Redis L1 cache & TimezoneFinder fallback."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Final
from zoneinfo import available_timezones

import httpx
from redis.asyncio import Redis
from redis.exceptions import RedisError
from timezonefinder import TimezoneFinder

from src.api.schemas.locations import (
    LocationAutocompleteRequest,
    LocationAutocompleteResponse,
    LocationSuggestion,
)
from src.core.config import Settings
from src.core.exceptions import ExternalServiceError, ValidationDomainError

logger = logging.getLogger("taravya.locations")

# Suppress httpx/httpcore INFO logging so Geoapify ?apiKey=... query params are never logged.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

_GEOAPIFY_AUTOCOMPLETE_URL: Final[str] = "https://api.geoapify.com/v1/geocode/autocomplete"
_CACHE_KEY_PREFIX: Final[str] = "taravya:loc:geoapify:v1"
_AVAILABLE_TIMEZONES: Final[frozenset[str]] = frozenset(available_timezones())

_LOCALITY_KEYS: Final[tuple[str, ...]] = (
    "city",
    "town",
    "village",
    "hamlet",
    "suburb",
    "municipality",
    "district",
    "county",
)


def normalize_location_query(query: str) -> str:
    """Trim outer whitespace, lowercase, and collapse repeated internal spaces."""
    return " ".join(query.strip().lower().split())


def build_geoapify_cache_key(
    *,
    query: str,
    limit: int,
    language_code: str,
    country_code: str | None,
) -> str:
    """Build deterministic Redis L1 cache key for normalized Geoapify autocomplete parameters."""
    normalized_query = normalize_location_query(query)
    normalized_lang = language_code.strip().lower() or "en"
    normalized_country = country_code.strip().lower() if country_code else ""
    seed = f"q={normalized_query}|l={normalized_lang}|c={normalized_country}|n={limit}"
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    return f"{_CACHE_KEY_PREFIX}:{digest}"


def _first_clean_str(item: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        val = item.get(key)
        if isinstance(val, str):
            stripped = val.strip()
            if stripped:
                return stripped
    return ""


def build_concise_place_name(item: dict[str, Any]) -> str:
    """Construct concise ``Locality, State, Country`` name with formatted fallback."""
    locality = _first_clean_str(item, _LOCALITY_KEYS)
    state = _first_clean_str(item, ("state", "state_district", "region"))
    country = _first_clean_str(item, ("country",))

    parts: list[str] = []
    seen_lower: set[str] = set()
    for part in (locality, state, country):
        if part and part.lower() not in seen_lower:
            seen_lower.add(part.lower())
            parts.append(part)

    if parts:
        return ", ".join(parts)

    formatted = _first_clean_str(item, ("formatted", "address_line1"))
    return formatted


class GeoapifyLocationService:
    """Live Geoapify Address Autocomplete client backed by Redis caching & TimezoneFinder."""

    def __init__(
        self,
        *,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
        redis_client: Redis | None = None,
        timezone_finder: TimezoneFinder | None = None,
        timezone_lock: threading.Lock | None = None,
    ) -> None:
        self._settings = settings
        self._http_client = http_client
        self._redis_client = redis_client
        self._timezone_finder = timezone_finder
        self._timezone_lock = timezone_lock or threading.Lock()
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)

    def _require_api_key(self) -> str:
        key = (self._settings.geoapify_api_key or "").strip()
        if not key:
            raise ExternalServiceError(
                "Location search is not configured on this server; enter coordinates manually.",
                code="LOCATION_SEARCH_NOT_CONFIGURED",
                status_code=503,
                is_transient=False,
            )
        return key

    @asynccontextmanager
    async def _borrow_http_client(self) -> AsyncIterator[httpx.AsyncClient]:
        if self._http_client is not None:
            yield self._http_client
            return
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(self._settings.geoapify_timeout_seconds),
            follow_redirects=False,
        ) as temp_client:
            yield temp_client

    def _resolve_iana_timezone_sync(self, *, latitude: float, longitude: float) -> tuple[str, bool]:
        finder = self._timezone_finder
        if finder is None:
            finder = TimezoneFinder(in_memory=False)
            self._timezone_finder = finder

        with self._timezone_lock:
            zone: Any = finder.timezone_at_land(lng=longitude, lat=latitude)
            if isinstance(zone, str) and zone in _AVAILABLE_TIMEZONES:
                return zone, False
            ocean_zone: Any = finder.timezone_at(lng=longitude, lat=latitude)
            if isinstance(ocean_zone, str) and ocean_zone in _AVAILABLE_TIMEZONES:
                return ocean_zone, False

        logger.warning(
            "TimezoneFinder fell back to UTC for unmapped coordinates (%.4f, %.4f)",
            latitude,
            longitude,
        )
        return "UTC", True

    async def _resolve_timezone_for_item(
        self,
        item: dict[str, Any],
        *,
        latitude: float,
        longitude: float,
    ) -> tuple[str, bool]:
        tz_obj = item.get("timezone")
        if isinstance(tz_obj, dict):
            raw_name = tz_obj.get("name")
            if isinstance(raw_name, str):
                candidate = raw_name.strip()
                if candidate in _AVAILABLE_TIMEZONES:
                    return candidate, False

        return await asyncio.to_thread(
            self._resolve_iana_timezone_sync,
            latitude=latitude,
            longitude=longitude,
        )

    def _raise_for_upstream_status(self, response: httpx.Response) -> None:
        if response.is_success:
            return
        status_code = response.status_code
        # Log status only — never log full URL or query params containing apiKey.
        logger.warning("Geoapify upstream responded with HTTP status=%d", status_code)

        if status_code == 400:
            raise ValidationDomainError(
                "Location query parameters were rejected.",
                code="INVALID_LOCATION_REQUEST",
            )
        if status_code in (401, 403):
            raise ExternalServiceError(
                "Geoapify API rejected server credentials; enter coordinates manually.",
                code="LOCATION_UPSTREAM_PERMISSION_DENIED",
                status_code=502,
                is_transient=False,
            )
        if status_code == 429:
            raise ExternalServiceError(
                "Location lookup quota reached; retry shortly or enter coordinates manually.",
                code="LOCATION_UPSTREAM_RATE_LIMIT",
                status_code=429,
                is_transient=True,
            )
        raise ExternalServiceError(
            "Location lookup service returned an upstream error.",
            code="LOCATION_UPSTREAM_ERROR",
            status_code=502,
            is_transient=(status_code >= 500),
        )

    async def _read_cache(self, cache_key: str) -> list[LocationSuggestion] | None:
        if self._redis_client is None:
            return None
        try:
            raw_payload = await self._redis_client.get(cache_key)
        except RedisError as exc:
            logger.warning("Redis read bypassed for location cache (%s)", type(exc).__name__)
            return None

        if not raw_payload:
            return None

        try:
            parsed = json.loads(raw_payload)
            if not isinstance(parsed, list):
                return None
            return [LocationSuggestion.model_validate(item) for item in parsed]
        except (ValueError, TypeError) as exc:
            logger.warning("Corrupt Redis location cache entry ignored (%s)", type(exc).__name__)
            return None

    async def _write_cache(self, cache_key: str, suggestions: list[LocationSuggestion]) -> None:
        if self._redis_client is None or not suggestions:
            return
        serialized = json.dumps(
            [item.model_dump(mode="json") for item in suggestions],
            separators=(",", ":"),
        )
        try:
            await self._redis_client.set(
                cache_key,
                serialized,
                ex=self._settings.geoapify_cache_ttl_seconds,
            )
        except RedisError as exc:
            logger.warning("Redis write skipped for location cache (%s)", type(exc).__name__)

    async def _parse_results(
        self,
        raw_results: Any,
        *,
        limit: int,
    ) -> list[LocationSuggestion]:
        if not isinstance(raw_results, list):
            return []

        suggestions: list[LocationSuggestion] = []
        seen_signatures: set[str] = set()

        for item in raw_results:
            if not isinstance(item, dict):
                continue

            lat_raw = item.get("lat")
            lon_raw = item.get("lon")
            try:
                lat = round(float(lat_raw), 6)  # type: ignore[arg-type]
                lon = round(float(lon_raw), 6)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                continue

            if (
                not math.isfinite(lat)
                or not math.isfinite(lon)
                or not (-90.0 <= lat <= 90.0)
                or not (-180.0 <= lon <= 180.0)
            ):
                continue

            formatted_address = _first_clean_str(item, ("formatted",))
            place_name = build_concise_place_name(item) or f"{lat:.4f}, {lon:.4f}"
            main_text = (
                _first_clean_str(
                    item,
                    ("address_line1", *_LOCALITY_KEYS, "state", "formatted"),
                )
                or place_name
            )
            secondary_text = _first_clean_str(item, ("address_line2",))
            if not secondary_text:
                state = _first_clean_str(item, ("state", "region"))
                country = _first_clean_str(item, ("country",))
                sec_parts = [
                    part for part in (state, country) if part and part.lower() != main_text.lower()
                ]
                secondary_text = ", ".join(sec_parts)

            if not formatted_address:
                formatted_address = (
                    f"{main_text}, {secondary_text}" if secondary_text else place_name
                )

            dedup_sig = f"{round(lat, 5):.5f},{round(lon, 5):.5f}|{main_text.lower()}|{secondary_text.lower()}"
            if dedup_sig in seen_signatures:
                continue
            seen_signatures.add(dedup_sig)

            place_id = _first_clean_str(item, ("place_id",))
            if not place_id:
                place_id = hashlib.sha256(
                    f"{lat:.6f},{lon:.6f}|{formatted_address}".encode()
                ).hexdigest()[:32]

            iana_timezone, fallback_warning = await self._resolve_timezone_for_item(
                item,
                latitude=lat,
                longitude=lon,
            )
            result_type = _first_clean_str(item, ("result_type",)) or None

            suggestions.append(
                LocationSuggestion(
                    place_id=place_id,
                    main_text=main_text,
                    secondary_text=secondary_text,
                    place_name=place_name,
                    formatted_address=formatted_address,
                    latitude=lat,
                    longitude=lon,
                    iana_timezone=iana_timezone,
                    timezone_fallback_warning=fallback_warning,
                    result_type=result_type,
                )
            )
            if len(suggestions) >= limit:
                break

        return suggestions

    async def autocomplete(
        self,
        payload: LocationAutocompleteRequest,
    ) -> LocationAutocompleteResponse:
        """Query Geoapify Address Autocomplete with fail-open Redis L1 query caching."""
        api_key = self._require_api_key()
        cache_key = build_geoapify_cache_key(
            query=payload.query,
            limit=payload.limit,
            language_code=payload.language_code,
            country_code=payload.country_code,
        )

        cached = await self._read_cache(cache_key)
        if cached is not None:
            return LocationAutocompleteResponse(
                suggestions=cached,
                cache_status="redis_hit",
            )

        params: dict[str, str | int] = {
            "text": payload.query,
            "type": "locality",
            "limit": payload.limit,
            "lang": payload.language_code,
            "format": "json",
            "apiKey": api_key,
        }
        if payload.country_code:
            params["filter"] = f"countrycode:{payload.country_code.lower()}"

        try:
            async with self._borrow_http_client() as client:
                response = await client.get(_GEOAPIFY_AUTOCOMPLETE_URL, params=params)
        except httpx.TimeoutException as exc:
            logger.warning("Geoapify autocomplete request timed out (%s)", type(exc).__name__)
            raise ExternalServiceError(
                "Location autocomplete request timed out.",
                code="LOCATION_UPSTREAM_TIMEOUT",
                status_code=504,
                is_transient=True,
            ) from exc
        except httpx.RequestError as exc:
            # Never log str(exc) because httpx RequestError may embed URL query parameters (apiKey).
            logger.warning("Geoapify autocomplete transport failure (%s)", type(exc).__name__)
            raise ExternalServiceError(
                "Unable to reach location lookup service.",
                code="LOCATION_UPSTREAM_ERROR",
                status_code=502,
                is_transient=True,
            ) from exc

        self._raise_for_upstream_status(response)

        try:
            raw_json = response.json()
        except ValueError as exc:
            raise ExternalServiceError(
                "Location lookup returned an invalid JSON payload.",
                code="LOCATION_UPSTREAM_ERROR",
                status_code=502,
                is_transient=False,
            ) from exc

        if not isinstance(raw_json, dict):
            raise ExternalServiceError(
                "Location lookup returned an unexpected response shape.",
                code="LOCATION_UPSTREAM_ERROR",
                status_code=502,
                is_transient=False,
            )

        suggestions = await self._parse_results(
            raw_json.get("results"),
            limit=payload.limit,
        )
        if suggestions:
            await self._write_cache(cache_key, suggestions)

        return LocationAutocompleteResponse(
            suggestions=suggestions,
            cache_status="computed",
        )
