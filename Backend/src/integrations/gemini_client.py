"""Provider-agnostic embeddings & LLM rule extraction (Gemini + offline deterministic fallbacks)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from threading import Lock
from time import monotonic
from typing import Any, Final, Literal, Protocol

import httpx

from src.core.config import Settings
from src.core.exceptions import ExternalServiceError, ValidationDomainError
from src.integrations.llm_usage import (
    record_http_attempt,
    record_http_failure,
    record_http_response,
)
from src.models.ai_knowledge import ASTRO_DOMAINS, ASTRO_SYSTEMS, EMBEDDING_VECTOR_DIM
from src.services.kb_rule_schema import (
    VALID_SUB_SYSTEMS,
    sanitize_unverified_reference,
)

logger = logging.getLogger("taravya.ai.gemini")

# Opt-in, best-effort in-process Gemini chat cooldown. Exact model + key digest
# are isolated; raw keys are never held by the guard. Multiple workers require
# a future distributed shared-budget implementation.
_CHAT_QUOTA_COOLDOWNS: dict[tuple[bytes, str], float] = {}
_CHAT_QUOTA_LOCK = Lock()


def _chat_cooldown_key(*, api_key: str, model_name: str) -> tuple[bytes, str]:
    return hashlib.sha256(api_key.encode("utf-8")).digest(), model_name


def _chat_quota_remaining(*, api_key: str, model_name: str) -> float:
    key = _chat_cooldown_key(api_key=api_key, model_name=model_name)
    with _CHAT_QUOTA_LOCK:
        until = _CHAT_QUOTA_COOLDOWNS.get(key, 0.0)
        remaining = until - monotonic()
        if remaining <= 0:
            _CHAT_QUOTA_COOLDOWNS.pop(key, None)
            return 0.0
        return remaining


def _mark_chat_quota_cooldown(*, api_key: str, model_name: str, seconds: float) -> None:
    if seconds <= 0:
        return
    key = _chat_cooldown_key(api_key=api_key, model_name=model_name)
    now = monotonic()
    with _CHAT_QUOTA_LOCK:
        # Strict bound prevents unbounded memory use with many API keys.
        if len(_CHAT_QUOTA_COOLDOWNS) >= 512:
            expired = [k for k, until in _CHAT_QUOTA_COOLDOWNS.items() if until <= now]
            for expired_key in expired:
                _CHAT_QUOTA_COOLDOWNS.pop(expired_key, None)
        if len(_CHAT_QUOTA_COOLDOWNS) >= 512 and key not in _CHAT_QUOTA_COOLDOWNS:
            earliest = min(_CHAT_QUOTA_COOLDOWNS, key=_CHAT_QUOTA_COOLDOWNS.__getitem__)
            _CHAT_QUOTA_COOLDOWNS.pop(earliest, None)
        _CHAT_QUOTA_COOLDOWNS[key] = max(_CHAT_QUOTA_COOLDOWNS.get(key, 0.0), now + seconds)


def _chat_cooldown_duration(*, configured_seconds: float, retry_after: str | None) -> float:
    """Honor numeric Retry-After without unbounded server-directed sleep."""
    if retry_after:
        try:
            header_seconds = float(retry_after)
            if math.isfinite(header_seconds) and header_seconds >= 0:
                return max(configured_seconds, min(header_seconds, 300.0))
        except ValueError:
            pass
    return configured_seconds


# Prevent httpx/httpcore INFO logging of external HTTP metadata.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

_GEMINI_API_BASE: Final[str] = "https://generativelanguage.googleapis.com/v1beta"
_DEFAULT_GEMINI_FLASH_MODEL: Final[str] = "gemini-3.5-flash-lite"
_VALID_MODEL_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9._-]+$")
_VALID_ACTION_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9_]+$")
_WORD_RE: Final[re.Pattern[str]] = re.compile(r"[a-z0-9_]{2,}")

_DOMAIN_KEYWORDS: Final[dict[str, tuple[str, ...]]] = {
    "career": (
        "career",
        "profession",
        "10th",
        "tenth",
        "karma",
        "authority",
        "job",
        "office",
        "status",
    ),
    "relationships": (
        "marriage",
        "spouse",
        "7th",
        "seventh",
        "relationship",
        "partner",
        "venus",
        "navamsha",
    ),
    "wealth": (
        "wealth",
        "dhana",
        "money",
        "2nd",
        "11th",
        "income",
        "prosperity",
        "finance",
        "lakshmi",
    ),
    "health": (
        "health",
        "disease",
        "6th",
        "8th",
        "illness",
        "longevity",
        "vitality",
        "maraka",
        "rogo",
    ),
    "timing": (
        "dasha",
        "antardasha",
        "transit",
        "gochar",
        "varshaphal",
        "mudda",
        "timing",
        "sade sati",
    ),
    "dosha": (
        "dosha",
        "kaal sarp",
        "pitru",
        "shrapit",
        "chandal",
        "kemadruma",
        "affliction",
        "cancellation",
    ),
    "remedies": (
        "remedy",
        "gemstone",
        "mantra",
        "daan",
        "charity",
        "ratna",
        "puja",
        "propitiation",
    ),
    "spirituality": (
        "moksha",
        "12th",
        "9th",
        "dharma",
        "spirituality",
        "ketu",
        "meditation",
        "pilgrimage",
    ),
}

_PLANETS: Final[tuple[str, ...]] = (
    "sun",
    "moon",
    "mars",
    "mercury",
    "jupiter",
    "venus",
    "saturn",
    "rahu",
    "ketu",
    "lagna",
    "ascendant",
)

_HOUSE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:1[0-2]|[1-9])(?:st|nd|rd|th)?\s+house\b", re.IGNORECASE
)


@dataclass(frozen=True, slots=True)
class ExtractedRuleCandidate:
    """Structured candidate rule produced by Gemini or offline deterministic extractor."""

    rule_code_hint: str
    system: str
    domain: str
    title: str
    condition_json: dict[str, Any]
    effect_text: str
    source_reference: str
    confidence: float


class EmbeddingProvider(Protocol):
    """Abstract text embedding backend yielding normalized fixed-dimension float vectors."""

    @property
    def model_name(self) -> str:
        """Identifier of the backing embedding model."""

    @property
    def dimension(self) -> int:
        """Output vector dimensionality."""

    async def embed_text(
        self,
        text: str,
        *,
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[float]:
        """Compute an L2-normalized embedding vector for a single string."""

    async def embed_batch(
        self,
        texts: list[str],
        *,
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[list[float]]:
        """Compute L2-normalized embedding vectors for a batch of strings."""


class RuleExtractor(Protocol):
    """Abstract structured rule extractor converting source prose into candidate rules."""

    @property
    def extractor_name(self) -> str:
        """Identifier of the active extractor implementation."""

    async def extract_rules(
        self,
        *,
        text: str,
        system: str,
        default_domain: str,
        source_book: str,
        source_title: str,
    ) -> list[ExtractedRuleCandidate]:
        """Extract normalized candidate astrological rules from cleaned text."""


def l2_normalize_vector(values: Sequence[float]) -> list[float]:
    """Normalize a non-zero embedding vector to unit L2 length for cosine HNSW accuracy."""
    if not values:
        raise ValidationDomainError(
            "Embedding vector cannot be empty.",
            code="EMPTY_EMBEDDING",
        )
    cleaned = [float(v) for v in values]
    norm = math.sqrt(sum(v * v for v in cleaned))
    if not math.isfinite(norm) or norm <= 0.0:
        raise ValidationDomainError(
            "Embedding vector has zero or non-finite L2 norm.",
            code="INVALID_EMBEDDING_NORM",
        )
    return [v / norm for v in cleaned]


def normalize_gemini_model_id(model: str) -> str:
    """Strip whitespace, quotes, and leading/repeated 'models/' prefixes and validate."""
    cleaned = model.strip().strip("\"'").lstrip("/")
    while cleaned.startswith("models/"):
        cleaned = cleaned.removeprefix("models/").lstrip("/")
    if not cleaned or not _VALID_MODEL_RE.fullmatch(cleaned):
        raise ValidationDomainError(
            "Invalid Gemini model identifier configured.",
            code="INVALID_GEMINI_MODEL",
        )
    return cleaned


def _validate_model_id(model: str) -> str:
    return normalize_gemini_model_id(model)


def build_gemini_endpoint_url(model: str, action: str) -> str:
    """Build v1beta Gemini REST URL without duplicating the 'models/' prefix."""
    normalized_model = normalize_gemini_model_id(model)
    cleaned_action = action.strip().lstrip(":/")
    if not cleaned_action or not _VALID_ACTION_RE.fullmatch(cleaned_action):
        raise ValidationDomainError(
            "Invalid Gemini API action configured.",
            code="INVALID_GEMINI_ACTION",
        )
    return f"{_GEMINI_API_BASE}/models/{normalized_model}:{cleaned_action}"


def _sanitize_error_text(raw: str, *, api_key: str, max_len: int = 300) -> str:
    """Collapse whitespace, scrub any secret key occurrence, and bound length."""
    collapsed = " ".join(raw.split())
    if api_key and api_key in collapsed:
        collapsed = collapsed.replace(api_key, "[REDACTED]")
    collapsed = re.sub(r"([?&]key=)[^&\s\"']+", r"\1[REDACTED]", collapsed)
    if len(collapsed) > max_len:
        return collapsed[: max_len - 3] + "..."
    return collapsed


def _parse_gemini_error_response(
    response: httpx.Response, *, api_key: str
) -> tuple[str | None, str | None]:
    """Extract (upstream_error_status, sanitized_upstream_message) without exposing secrets."""
    upstream_status_label: str | None = None
    raw_message = ""
    try:
        body = response.json()
    except Exception:
        body = None

    if isinstance(body, dict):
        err_obj = body.get("error")
        if isinstance(err_obj, dict):
            status_val = err_obj.get("status")
            if isinstance(status_val, str) and status_val.strip():
                upstream_status_label = _sanitize_error_text(
                    status_val, api_key=api_key, max_len=64
                )
            msg_val = err_obj.get("message")
            if isinstance(msg_val, str) and msg_val.strip():
                raw_message = msg_val
        elif isinstance(err_obj, str) and err_obj.strip():
            raw_message = err_obj

    if not raw_message:
        raw_message = response.text or ""

    sanitized_msg = (
        _sanitize_error_text(raw_message, api_key=api_key) if raw_message.strip() else None
    )
    return upstream_status_label, sanitized_msg


def _build_candidate_model_chain(
    primary: str,
    fallback_models: Sequence[str] = (),
) -> tuple[str, ...]:
    """Return deduplicated ordered model tuple starting with normalized primary."""
    ordered: list[str] = [normalize_gemini_model_id(primary)]
    for raw_candidate in fallback_models:
        if not str(raw_candidate).strip():
            continue
        norm = normalize_gemini_model_id(str(raw_candidate))
        if norm not in ordered:
            ordered.append(norm)
    return tuple(ordered)


def _build_gemini_http_error(
    *,
    response: httpx.Response,
    operation: str,
    error_code: str,
    model_name: str,
    api_key: str,
) -> ExternalServiceError:
    """Log sanitized upstream diagnostics (never API keys) and build ExternalServiceError."""
    status_code = response.status_code
    is_transient = status_code in {408, 429, 500, 502, 503, 504}
    upstream_err_status, upstream_msg = _parse_gemini_error_response(response, api_key=api_key)
    logger.warning(
        "Gemini %s API returned HTTP %s for model=%s (upstream_error_status=%s): %s",
        operation,
        status_code,
        model_name,
        upstream_err_status or "UNKNOWN",
        upstream_msg or "no upstream error message",
    )
    details: dict[str, Any] = {
        "upstream_status": status_code,
        "model": model_name,
    }
    if upstream_err_status:
        details["upstream_error_status"] = upstream_err_status
    if upstream_msg:
        details["upstream_message"] = upstream_msg
    detail_suffix = (
        f" (model={model_name}, reason={upstream_msg})"
        if upstream_msg
        else f" (model={model_name})"
    )
    return ExternalServiceError(
        f"Gemini {operation} API returned status {status_code}{detail_suffix}.",
        code=error_code,
        status_code=503,
        details=details,
        is_transient=is_transient,
    )


async def _post_gemini_json(
    *,
    candidate_models: Sequence[str],
    action: str,
    payload: dict[str, Any] | Callable[[str], dict[str, Any]],
    api_key: str,
    request_timeout: httpx.Timeout,
    operation: str,
    error_code: str,
    http_client: httpx.AsyncClient | None,
    max_transient_retries: int = 0,
    retry_delay_seconds: float = 0.0,
    chat_quota_cooldown_seconds: float = 0.0,
) -> dict[str, Any]:
    """Post JSON to Gemini with ordered model failover and exponential transient backoff."""
    models = tuple(candidate_models)
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    }
    total_rounds = 1 + max(0, max_transient_retries)
    last_error: ExternalServiceError | None = None

    for round_idx in range(total_rounds):
        round_saw_transient = False

        for model_idx, model_name in enumerate(models):
            if chat_quota_cooldown_seconds > 0:
                remaining_quota_cooldown = _chat_quota_remaining(
                    api_key=api_key, model_name=model_name
                )
                if remaining_quota_cooldown > 0:
                    logger.info(
                        "gemini_chat_quota_cooldown_skip model=%s operation=%s remaining_s=%.1f",
                        model_name,
                        operation,
                        remaining_quota_cooldown,
                    )
                    last_error = ExternalServiceError(
                        "Gemini model is in a temporary local quota cooldown.",
                        code="GEMINI_QUOTA_COOLDOWN",
                        status_code=503,
                        is_transient=True,
                        details={"model": model_name},
                    )
                    continue
            url = build_gemini_endpoint_url(model_name, action)
            request_payload = payload(model_name) if callable(payload) else payload
            # Only actual Council chat calls use the per-turn LLM budget;
            # embeddings and knowledge ingestion are separate workloads.
            council_chat = operation == "council" and action == "generateContent"
            if council_chat:
                await record_http_attempt("gemini")
            try:
                if http_client is not None:
                    response = await http_client.post(
                        url,
                        json=request_payload,
                        headers=headers,
                        timeout=request_timeout,
                    )
                else:
                    async with httpx.AsyncClient(
                        timeout=request_timeout,
                        follow_redirects=False,
                    ) as client:
                        response = await client.post(url, json=request_payload, headers=headers)
            except httpx.TimeoutException:
                if council_chat:
                    await record_http_failure(was_timeout=True)
                logger.warning(
                    "Gemini %s request timed out for model=%s (round=%d/%d).",
                    operation,
                    model_name,
                    round_idx + 1,
                    total_rounds,
                )
                last_error = ExternalServiceError(
                    f"Gemini {operation} request timed out (model={model_name}).",
                    code="GEMINI_TIMEOUT",
                    status_code=503,
                    details={"model": model_name},
                    is_transient=True,
                )
                round_saw_transient = True
                continue
            except httpx.RequestError:
                if council_chat:
                    await record_http_failure(was_timeout=False)
                logger.warning(
                    "Gemini %s network error for model=%s (round=%d/%d).",
                    operation,
                    model_name,
                    round_idx + 1,
                    total_rounds,
                )
                last_error = ExternalServiceError(
                    f"Gemini {operation} network error (model={model_name}).",
                    code="GEMINI_NETWORK_ERROR",
                    status_code=503,
                    details={"model": model_name},
                    is_transient=True,
                )
                round_saw_transient = True
                continue

            if council_chat:
                try:
                    usage_body = response.json()
                except (ValueError, UnicodeDecodeError):
                    usage_body = None
                await record_http_response("gemini", status=response.status_code, body=usage_body)

            if response.status_code >= 400:
                if response.status_code == 429 and chat_quota_cooldown_seconds > 0:
                    cooldown_seconds = _chat_cooldown_duration(
                        configured_seconds=chat_quota_cooldown_seconds,
                        retry_after=response.headers.get("retry-after"),
                    )
                    _mark_chat_quota_cooldown(
                        api_key=api_key, model_name=model_name, seconds=cooldown_seconds
                    )
                err = _build_gemini_http_error(
                    response=response,
                    operation=operation,
                    error_code=error_code,
                    model_name=model_name,
                    api_key=api_key,
                )
                last_error = err
                if err.is_transient:
                    round_saw_transient = True
                    continue
                if response.status_code == 404 and model_idx + 1 < len(models):
                    continue
                raise err

            data = response.json()
            if not isinstance(data, dict):
                raise ExternalServiceError(
                    f"Unexpected response format from Gemini {operation} API.",
                    code="GEMINI_INVALID_RESPONSE",
                    status_code=503,
                    is_transient=False,
                )
            if round_idx > 0 or model_idx > 0:
                logger.info(
                    "Gemini %s succeeded on fallback/retry attempt %d using model=%s (primary=%s).",
                    operation,
                    round_idx + 1,
                    model_name,
                    models[0],
                )
            return data

        if round_saw_transient and round_idx + 1 < total_rounds:
            if retry_delay_seconds > 0:
                await asyncio.sleep(min(retry_delay_seconds * (2**round_idx), 10.0))
        else:
            break

    if last_error is not None:
        raise last_error
    raise ExternalServiceError(
        f"Gemini {operation} request failed with no candidate models available.",
        code=error_code,
        status_code=503,
        is_transient=True,
    )


class DeterministicStubEmbeddingProvider:
    """Offline development/test embedding provider generating repeatable unit-norm vectors."""

    def __init__(
        self,
        *,
        dimension: int = EMBEDDING_VECTOR_DIM,
        model_name: str = "stub-deterministic-hash-768",
    ) -> None:
        self._dimension = dimension
        self._model_name = model_name

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def _encode_one(self, text: str) -> list[float]:
        normalized_text = " ".join(text.strip().lower().split())
        if not normalized_text:
            raise ValidationDomainError(
                "Cannot embed blank text.",
                code="BLANK_EMBEDDING_INPUT",
            )

        vec = [0.0] * self._dimension
        tokens = _WORD_RE.findall(normalized_text)
        features: list[tuple[str, float]] = [(tok, 1.0) for tok in tokens]
        for idx in range(len(tokens) - 1):
            features.append((f"{tokens[idx]}::{tokens[idx + 1]}", 1.35))

        for feat, weight in features:
            digest = hashlib.sha256(feat.encode()).digest()
            slot = int.from_bytes(digest[:4], "big") % self._dimension
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[slot] += sign * weight
            slot2 = int.from_bytes(digest[8:12], "big") % self._dimension
            sign2 = 1.0 if (digest[12] & 1) == 0 else -1.0
            vec[slot2] += sign2 * (weight * 0.5)

        # Fallback seed so punctuation-only or non-ASCII inputs still yield deterministic non-zero unit vectors.
        base_digest = hashlib.sha256(normalized_text.encode()).digest()
        for idx in range(0, min(len(base_digest), 16), 2):
            slot = int.from_bytes(base_digest[idx : idx + 2], "big") % self._dimension
            vec[slot] += 0.25 if idx % 4 == 0 else -0.25

        return l2_normalize_vector(vec)

    async def embed_text(
        self,
        text: str,
        *,
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[float]:
        _ = task_type
        return self._encode_one(text)

    async def embed_batch(
        self,
        texts: list[str],
        *,
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[list[float]]:
        _ = task_type
        return [self._encode_one(item) for item in texts]


class GeminiEmbeddingProvider:
    """Async Gemini REST embedding client sending keys exclusively via x-goog-api-key header."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "gemini-embedding-001",
        dimension: int = EMBEDDING_VECTOR_DIM,
        timeout_seconds: float = 15.0,
        http_client: httpx.AsyncClient | None = None,
        max_transient_retries: int = 0,
        retry_delay_seconds: float = 1.0,
    ) -> None:
        cleaned_key = api_key.strip()
        if not cleaned_key:
            raise ExternalServiceError(
                "Gemini API key is required for GeminiEmbeddingProvider.",
                code="GEMINI_API_KEY_MISSING",
                status_code=503,
                is_transient=False,
            )
        self._api_key = cleaned_key
        self._model_name = _validate_model_id(model_name)
        self._dimension = dimension
        self._timeout = httpx.Timeout(timeout_seconds, connect=10.0)
        self._http_client = http_client
        self._max_transient_retries = max(0, max_transient_retries)
        self._retry_delay_seconds = max(0.0, retry_delay_seconds)

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    async def _post_json(self, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await _post_gemini_json(
            candidate_models=(self._model_name,),
            action=action,
            payload=payload,
            api_key=self._api_key,
            request_timeout=self._timeout,
            operation="embedding",
            error_code="GEMINI_EMBEDDING_ERROR",
            http_client=self._http_client,
            max_transient_retries=self._max_transient_retries,
            retry_delay_seconds=self._retry_delay_seconds,
        )

    def _validate_and_normalize(self, raw_values: Any) -> list[float]:
        if not isinstance(raw_values, list) or len(raw_values) != self._dimension:
            actual_len = len(raw_values) if isinstance(raw_values, list) else 0
            raise ExternalServiceError(
                f"Gemini embedding vector length mismatch: expected {self._dimension}, got {actual_len}.",
                code="GEMINI_DIMENSION_MISMATCH",
                status_code=503,
                is_transient=False,
            )
        return l2_normalize_vector([float(v) for v in raw_values])

    async def embed_text(
        self,
        text: str,
        *,
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[float]:
        cleaned = text.strip()
        if not cleaned:
            raise ValidationDomainError(
                "Cannot embed blank text.",
                code="BLANK_EMBEDDING_INPUT",
            )
        payload = {
            "model": f"models/{self._model_name}",
            "content": {"parts": [{"text": cleaned}]},
            "taskType": task_type,
            "outputDimensionality": self._dimension,
        }
        data = await self._post_json("embedContent", payload)
        embedding_obj = data.get("embedding")
        raw_values = embedding_obj.get("values") if isinstance(embedding_obj, dict) else None
        return self._validate_and_normalize(raw_values)

    async def embed_batch(
        self,
        texts: list[str],
        *,
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[list[float]]:
        if not texts:
            return []
        cleaned_texts = [t.strip() for t in texts]
        if any(not item for item in cleaned_texts):
            raise ValidationDomainError(
                "Batch embedding inputs cannot contain blank strings.",
                code="BLANK_EMBEDDING_INPUT",
            )

        results: list[list[float]] = []
        batch_size = 50
        for offset in range(0, len(cleaned_texts), batch_size):
            chunk = cleaned_texts[offset : offset + batch_size]
            payload = {
                "requests": [
                    {
                        "model": f"models/{self._model_name}",
                        "content": {"parts": [{"text": item}]},
                        "taskType": task_type,
                        "outputDimensionality": self._dimension,
                    }
                    for item in chunk
                ]
            }
            data = await self._post_json("batchEmbedContents", payload)
            embeddings = data.get("embeddings")
            if not isinstance(embeddings, list) or len(embeddings) != len(chunk):
                raise ExternalServiceError(
                    "Gemini batch embedding response count mismatch.",
                    code="GEMINI_BATCH_MISMATCH",
                    status_code=503,
                    is_transient=False,
                )
            for entry in embeddings:
                raw_values = entry.get("values") if isinstance(entry, dict) else None
                results.append(self._validate_and_normalize(raw_values))
        return results


def _infer_domain(text: str, default_domain: str) -> str:
    lower = text.lower()
    best_domain = default_domain if default_domain in ASTRO_DOMAINS else "general"
    best_hits = 0
    for domain, keywords in _DOMAIN_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in lower)
        if hits > best_hits:
            best_hits = hits
            best_domain = domain
    return best_domain


def _extract_condition_hints(text: str, system: str) -> dict[str, Any]:
    lower = text.lower()
    planets = [p.title() for p in _PLANETS if re.search(rf"\b{re.escape(p)}\b", lower)]
    houses = [match.group(0).strip() for match in _HOUSE_RE.finditer(text)]
    condition: dict[str, Any] = {"system": system}
    if planets:
        condition["planets"] = planets[:8]
    if houses:
        condition["houses"] = list(dict.fromkeys(houses))[:6]
    return condition


def _sanitize_slug(raw: str, *, fallback_prefix: str = "rule") -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", raw.lower()).strip("_")
    if not slug:
        slug = fallback_prefix
    return slug[:64]


class DeterministicRuleExtractor:
    """Offline fallback rule extractor parsing structured paragraphs & numbered aphorisms."""

    @property
    def extractor_name(self) -> str:
        return "deterministic-paragraph-extractor"

    async def extract_rules(
        self,
        *,
        text: str,
        system: str,
        default_domain: str,
        source_book: str,
        source_title: str,
    ) -> list[ExtractedRuleCandidate]:
        cleaned = text.replace("\x00", "").strip()
        if not cleaned:
            return []

        norm_system = system if system in ASTRO_SYSTEMS else "general"
        norm_domain = default_domain if default_domain in ASTRO_DOMAINS else "general"

        blocks = [
            re.sub(r"\s+", " ", part).strip()
            for part in re.split(r"(?:\r?\n){2,}|\r?\n(?=\s*(?:\d+[\.\)]|[-*•]|Rule\b))", cleaned)
            if part.strip()
        ]
        if not blocks:
            blocks = [re.sub(r"\s+", " ", cleaned)]

        candidates: list[ExtractedRuleCandidate] = []
        for idx, block in enumerate(blocks[:40], start=1):
            if len(block) < 20 and len(blocks) > 1:
                continue

            heading_split = re.split(r"(?<=[.:!?])\s+", block, maxsplit=1)
            raw_title = heading_split[0].strip()
            if ":" in raw_title and len(raw_title.split(":", 1)[0]) <= 80:
                title_part = raw_title.split(":", 1)[0].strip()
            else:
                title_part = raw_title[:120]
            title = re.sub(r"^(?:\d+[\.\)]\s*|[-*•]\s*)", "", title_part).strip()[:220]
            if not title:
                title = f"{source_title[:80]} Rule {idx}"

            domain = _infer_domain(block, norm_domain)
            triggers = _extract_condition_hints(block, norm_system)
            cancel_clauses = [
                sent.strip()
                for sent in re.split(r"(?<=[.;!?])\s+", block)
                if any(
                    kw in sent.lower()
                    for kw in ("cancel", "bhanga", "mitigat", "except", "neutraliz", "unless")
                )
            ][:3]
            condition = {
                "triggers": triggers,
                "sub_system": (
                    "parashari"
                    if norm_system == "vedic" and domain != "dosha"
                    else ("dosha" if domain == "dosha" else norm_system)
                ),
                "topic_tags": [domain, norm_system],
                "cancellations": cancel_clauses,
                "conflict_notes": "",
                "remedy_or_guidance": {
                    "tone": "non_alarmist",
                    "guidance": (
                        "Evaluate alongside full chart dignity, Dasha timing, and conservative Mantra/Daan practices."
                    ),
                    "safe_practices": [],
                    "gemstone_guardrail": "Apply TARAVYA D-1 Lagna safety checks before recommending gemstones.",
                },
                "provenance": {
                    "status": "classical_principle",
                    "tradition": f"Ingested {source_book}",
                },
            }
            safe_ref = sanitize_unverified_reference(
                f"{source_title} Section {idx}",
                default_label=f"{source_title[:120]} Excerpt",
            )
            code_digest = hashlib.sha1(block.encode(), usedforsecurity=False).hexdigest()[:8]
            code_hint = f"{_sanitize_slug(norm_system)}_{_sanitize_slug(title[:28])}_{code_digest}"

            candidates.append(
                ExtractedRuleCandidate(
                    rule_code_hint=code_hint[:88],
                    system=norm_system,
                    domain=domain,
                    title=title,
                    condition_json=condition,
                    effect_text=block,
                    source_reference=safe_ref,
                    confidence=0.72,
                )
            )

        return candidates


class GeminiRuleExtractor:
    """Structured LLM knowledge extractor using Gemini generateContent in JSON mode."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = _DEFAULT_GEMINI_FLASH_MODEL,
        fallback_models: Sequence[str] = (),
        timeout_seconds: float = 35.0,
        http_client: httpx.AsyncClient | None = None,
        max_transient_retries: int = 0,
        retry_delay_seconds: float = 1.0,
    ) -> None:
        cleaned_key = api_key.strip()
        if not cleaned_key:
            raise ExternalServiceError(
                "Gemini API key is required for GeminiRuleExtractor.",
                code="GEMINI_API_KEY_MISSING",
                status_code=503,
                is_transient=False,
            )
        self._api_key = cleaned_key
        self._candidate_models = _build_candidate_model_chain(model_name, fallback_models)
        self._model_name = self._candidate_models[0]
        self._timeout = httpx.Timeout(timeout_seconds, connect=10.0)
        self._http_client = http_client
        self._max_transient_retries = max(0, max_transient_retries)
        self._retry_delay_seconds = max(0.0, retry_delay_seconds)

    @property
    def extractor_name(self) -> str:
        return f"gemini:{self._model_name}"

    async def extract_rules(
        self,
        *,
        text: str,
        system: str,
        default_domain: str,
        source_book: str,
        source_title: str,
    ) -> list[ExtractedRuleCandidate]:
        cleaned = text.replace("\x00", "").strip()
        if not cleaned:
            return []

        norm_system = system if system in ASTRO_SYSTEMS else "general"
        norm_domain = default_domain if default_domain in ASTRO_DOMAINS else "general"
        allowed_systems = ", ".join(ASTRO_SYSTEMS)
        allowed_domains = ", ".join(ASTRO_DOMAINS)

        allowed_sub_systems = ", ".join(VALID_SUB_SYSTEMS)
        prompt = (
            "You are a classical astrological knowledge curator for TARAVYA. "
            "Extract atomic, standalone astrological Rule Cards from the excerpt below. "
            "CRITICAL PROVENANCE RULE: NEVER invent chapter, verse, or shloka numbers. Set "
            "`provenance.status` to `'verified_text'` ONLY if an explicit chapter/verse/page reference "
            "appears verbatim in the excerpt; otherwise use `'classical_principle'` or `'regional_convention'` "
            "with a descriptive non-numbered `source_reference`. Keep all guidance strictly non-alarmist.\n"
            "Return strictly a JSON array of objects, each with keys: "
            "`title` (concise string <= 180 chars), "
            f"`system` (one of: {allowed_systems}; default '{norm_system}'), "
            f"`sub_system` (one of: {allowed_sub_systems}), "
            f"`domain` (one of: {allowed_domains}; default '{norm_domain}'), "
            "`topic_tags` (list of short lowercase tags), "
            "`condition_json` (JSON object capturing astrological triggers like planets, houses, signs, yogas), "
            "`effect_text` (clear classical synthesis), "
            "`cancellations` (list of cancellation/Bhanga or exception strings), "
            "`conflict_notes` (short string explaining reconciliation with other chart factors), "
            "`remedy_or_guidance` (object with `tone`: 'non_alarmist', `guidance`, `safe_practices` list, `gemstone_guardrail`), "
            "`provenance` (object with `status`, `tradition`), "
            "`source_reference` (verbatim reference only if present in excerpt, else descriptive topic label), "
            "`confidence` (float 0.5 to 0.99).\n"
            f"Source Book: {source_book}\nSource Section: {source_title}\n\n"
            f"Excerpt:\n{cleaned[:12000]}"
        )

        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }

        body = await _post_gemini_json(
            candidate_models=self._candidate_models,
            action="generateContent",
            payload=payload,
            api_key=self._api_key,
            request_timeout=self._timeout,
            operation="extraction",
            error_code="GEMINI_EXTRACTION_ERROR",
            http_client=self._http_client,
            max_transient_retries=self._max_transient_retries,
            retry_delay_seconds=self._retry_delay_seconds,
        )
        raw_json_text = _extract_candidate_text(body)
        if not raw_json_text:
            return []

        try:
            parsed = json.loads(raw_json_text)
        except json.JSONDecodeError as exc:
            raise ExternalServiceError(
                "Gemini extraction returned invalid JSON.",
                code="GEMINI_INVALID_JSON",
                status_code=503,
                is_transient=False,
            ) from exc

        if isinstance(parsed, dict) and isinstance(parsed.get("rules"), list):
            items = parsed["rules"]
        elif isinstance(parsed, list):
            items = parsed
        else:
            items = []

        candidates: list[ExtractedRuleCandidate] = []
        for idx, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").replace("\x00", "").strip()[:240]
            effect = str(item.get("effect_text") or "").replace("\x00", "").strip()
            if not title or not effect:
                continue
            item_system = str(item.get("system") or norm_system).strip().lower()
            if item_system not in ASTRO_SYSTEMS:
                item_system = norm_system
            item_domain = str(item.get("domain") or norm_domain).strip().lower()
            if item_domain not in ASTRO_DOMAINS:
                item_domain = norm_domain
            cond = item.get("condition_json")
            triggers = dict(cond) if isinstance(cond, dict) else {}

            raw_sub = str(item.get("sub_system") or "").strip().lower()
            if raw_sub not in VALID_SUB_SYSTEMS:
                raw_sub = (
                    "dosha"
                    if item_domain == "dosha"
                    else ("parashari" if item_system == "vedic" else item_system)
                )
            raw_tags = item.get("topic_tags")
            topic_tags = (
                [str(t).strip().lower() for t in raw_tags[:10] if str(t).strip()]
                if isinstance(raw_tags, list)
                else [item_domain, item_system]
            )
            raw_cancels = item.get("cancellations")
            cancellations = (
                [str(c).strip() for c in raw_cancels[:8] if str(c).strip()]
                if isinstance(raw_cancels, list)
                else []
            )
            conflict_notes = str(item.get("conflict_notes") or "").replace("\x00", "").strip()[:500]
            raw_remedy = item.get("remedy_or_guidance")
            if isinstance(raw_remedy, dict):
                remedy_obj = {
                    "tone": "non_alarmist",
                    "guidance": str(
                        raw_remedy.get("guidance")
                        or "Synthesize with full natal chart context and Mantra/Daan guidance."
                    ).strip()[:500],
                    "safe_practices": [
                        str(p).strip()[:160]
                        for p in (raw_remedy.get("safe_practices") or [])[:6]
                        if str(p).strip()
                    ],
                    "gemstone_guardrail": str(
                        raw_remedy.get("gemstone_guardrail")
                        or "Enforce TARAVYA D-1 Lagna safety rules before suggesting gemstones."
                    ).strip()[:300],
                }
            else:
                remedy_obj = {
                    "tone": "non_alarmist",
                    "guidance": "Synthesize with full natal chart context and Mantra/Daan guidance.",
                    "safe_practices": [],
                    "gemstone_guardrail": "Enforce TARAVYA D-1 Lagna safety rules before suggesting gemstones.",
                }

            raw_prov = item.get("provenance")
            prov_status = (
                str(raw_prov.get("status") or "").strip().lower()
                if isinstance(raw_prov, dict)
                else "classical_principle"
            )
            if prov_status not in {"verified_text", "classical_principle", "regional_convention"}:
                prov_status = "classical_principle"
            prov_tradition = (
                str(raw_prov.get("tradition") or "").strip()[:140]
                if isinstance(raw_prov, dict)
                else ""
            ) or f"{source_book[:100]} Tradition"

            raw_ref = (
                str(item.get("source_reference") or source_title).replace("\x00", "").strip()[:180]
            )
            ref = (
                raw_ref
                if prov_status == "verified_text"
                else sanitize_unverified_reference(raw_ref, default_label=source_title[:140])
            )
            cond_dict = {
                "triggers": triggers,
                "sub_system": raw_sub,
                "topic_tags": topic_tags,
                "cancellations": cancellations,
                "conflict_notes": conflict_notes,
                "remedy_or_guidance": remedy_obj,
                "provenance": {
                    "status": prov_status,
                    "tradition": prov_tradition,
                },
            }
            try:
                conf = float(item.get("confidence", 0.85))
            except (TypeError, ValueError):
                conf = 0.85
            conf = max(0.0, min(1.0, conf))

            digest = hashlib.sha1(f"{title}:{effect}".encode(), usedforsecurity=False).hexdigest()[
                :8
            ]
            code_hint = f"{_sanitize_slug(item_system)}_{_sanitize_slug(title[:28])}_{digest}_{idx}"
            candidates.append(
                ExtractedRuleCandidate(
                    rule_code_hint=code_hint[:88],
                    system=item_system,
                    domain=item_domain,
                    title=title,
                    condition_json=cond_dict,
                    effect_text=effect,
                    source_reference=ref,
                    confidence=conf,
                )
            )
        return candidates


def _extract_candidate_text(response_body: dict[str, Any]) -> str:
    """Extract concatenated non-thought text across all response parts of candidate[0]."""
    candidates = response_body.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return ""
    first = candidates[0]
    if not isinstance(first, dict):
        return ""
    content = first.get("content")
    if not isinstance(content, dict):
        return ""
    parts = content.get("parts")
    if not isinstance(parts, list) or not parts:
        return ""

    segments: list[str] = []
    for part in parts:
        if not isinstance(part, dict):
            continue
        if part.get("thought") is True:
            continue
        text_val = part.get("text")
        if not isinstance(text_val, str) or not text_val:
            continue
        if (
            segments
            and not segments[-1][-1].isspace()
            and not text_val[0].isspace()
            and text_val[0] not in ".,;:!?)]}"
        ):
            segments.append("\n")
        segments.append(text_val)

    return "".join(segments).strip()


def _extract_candidate_diagnostics(
    response_body: dict[str, Any],
) -> tuple[str | None, int | None, int | None]:
    """Extract (finishReason, thoughtsTokenCount, candidatesTokenCount) safely."""
    finish_reason: str | None = None
    candidates = response_body.get("candidates")
    if isinstance(candidates, list) and candidates and isinstance(candidates[0], dict):
        raw_finish = candidates[0].get("finishReason")
        if isinstance(raw_finish, str) and raw_finish.strip():
            finish_reason = raw_finish.strip()

    thoughts_tokens: int | None = None
    candidates_tokens: int | None = None
    usage = response_body.get("usageMetadata")
    if isinstance(usage, dict):
        raw_thoughts = usage.get("thoughtsTokenCount")
        if isinstance(raw_thoughts, int):
            thoughts_tokens = raw_thoughts
        raw_cand = usage.get("candidatesTokenCount")
        if isinstance(raw_cand, int):
            candidates_tokens = raw_cand
    return finish_reason, thoughts_tokens, candidates_tokens


def _resolve_retry_delay(settings: Settings) -> float:
    return 0.0 if settings.env == "test" else settings.gemini_transient_retry_delay_seconds


def build_embedding_provider(
    settings: Settings,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> EmbeddingProvider:
    """Resolve the active EmbeddingProvider enforcing non-dev secret requirements."""
    api_key = (settings.gemini_api_key or "").strip()
    if api_key:
        return GeminiEmbeddingProvider(
            api_key=api_key,
            model_name=settings.gemini_embedding_model,
            dimension=settings.embedding_dimension,
            timeout_seconds=settings.gemini_timeout_seconds,
            http_client=http_client,
            max_transient_retries=settings.gemini_transient_retry_attempts,
            retry_delay_seconds=_resolve_retry_delay(settings),
        )
    if settings.env in ("development", "test"):
        return DeterministicStubEmbeddingProvider(dimension=settings.embedding_dimension)
    raise ExternalServiceError(
        "TARAVYA_GEMINI_API_KEY is required when env is not development/test.",
        code="GEMINI_API_KEY_MISSING",
        status_code=503,
        is_transient=False,
    )


def build_rule_extractor(
    settings: Settings,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> RuleExtractor:
    """Resolve the active RuleExtractor enforcing non-dev secret requirements."""
    api_key = (settings.gemini_api_key or "").strip()
    if api_key:
        return GeminiRuleExtractor(
            api_key=api_key,
            model_name=settings.gemini_extraction_model,
            fallback_models=settings.gemini_fallback_models,
            timeout_seconds=settings.gemini_timeout_seconds,
            http_client=http_client,
            max_transient_retries=settings.gemini_transient_retry_attempts,
            retry_delay_seconds=_resolve_retry_delay(settings),
        )
    if settings.env in ("development", "test"):
        return DeterministicRuleExtractor()
    raise ExternalServiceError(
        "TARAVYA_GEMINI_API_KEY is required when env is not development/test.",
        code="GEMINI_API_KEY_MISSING",
        status_code=503,
        is_transient=False,
    )


class LLMProvider(Protocol):
    """Abstract async text/JSON generation backend for Multi-Agent Council nodes."""

    @property
    def model_name(self) -> str:
        """Identifier of the backing chat model."""

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.15,
        max_output_tokens: int | None = None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None = None,
    ) -> dict[str, Any]:
        """Generate structured JSON output constrained by prompt schema."""

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.25,
        max_output_tokens: int | None = None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None = None,
        min_output_chars: int | None = None,
    ) -> str:
        """Generate grounded archival prose response."""


class GeminiLLMProvider:
    """Async Gemini generateContent client sending keys exclusively in x-goog-api-key header."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = _DEFAULT_GEMINI_FLASH_MODEL,
        fallback_models: Sequence[str] = (),
        timeout_seconds: float = 45.0,
        http_client: httpx.AsyncClient | None = None,
        max_transient_retries: int = 0,
        retry_delay_seconds: float = 1.0,
        chat_quota_cooldown_seconds: float = 0.0,
    ) -> None:
        cleaned_key = api_key.strip()
        if not cleaned_key:
            raise ExternalServiceError(
                "Gemini API key is required for GeminiLLMProvider.",
                code="GEMINI_API_KEY_MISSING",
                status_code=503,
                is_transient=False,
            )
        self._api_key = cleaned_key
        self._candidate_models = _build_candidate_model_chain(model_name, fallback_models)
        self._model_name = self._candidate_models[0]
        self._timeout = httpx.Timeout(timeout_seconds, connect=10.0)
        self._http_client = http_client
        self._max_transient_retries = max(0, max_transient_retries)
        self._retry_delay_seconds = max(0.0, retry_delay_seconds)
        self._chat_quota_cooldown_seconds = max(0.0, chat_quota_cooldown_seconds)

    @property
    def model_name(self) -> str:
        return self._model_name

    def _build_generation_payload(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        json_mode: bool,
        max_output_tokens: int | None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None,
        include_thinking: bool,
    ) -> dict[str, Any]:
        generation_config: dict[str, Any] = {"temperature": temperature}
        if json_mode:
            generation_config["responseMimeType"] = "application/json"
        if max_output_tokens is not None:
            generation_config["maxOutputTokens"] = max_output_tokens
        if thinking_level is not None and include_thinking:
            generation_config["thinkingConfig"] = {"thinkingLevel": thinking_level}
        return {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
        }

    async def _post_with_thinking_fallback(
        self,
        *,
        candidate_models: Sequence[str],
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        json_mode: bool,
        max_output_tokens: int | None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None,
    ) -> dict[str, Any]:
        payload = self._build_generation_payload(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=json_mode,
            max_output_tokens=max_output_tokens,
            thinking_level=thinking_level,
            include_thinking=True,
        )
        try:
            return await _post_gemini_json(
                candidate_models=candidate_models,
                action="generateContent",
                payload=payload,
                api_key=self._api_key,
                request_timeout=self._timeout,
                operation="council",
                error_code="GEMINI_CHAT_ERROR",
                http_client=self._http_client,
                max_transient_retries=self._max_transient_retries,
                retry_delay_seconds=self._retry_delay_seconds,
                chat_quota_cooldown_seconds=self._chat_quota_cooldown_seconds,
            )
        except ExternalServiceError as exc:
            upstream_status = exc.details.get("upstream_status")
            upstream_msg = str(exc.details.get("upstream_message") or "").lower()
            upstream_err_status = str(exc.details.get("upstream_error_status") or "").upper()
            thinking_rejected = (
                thinking_level is not None
                and upstream_status == 400
                and ("thinking" in upstream_msg or upstream_err_status == "INVALID_ARGUMENT")
            )
            if not thinking_rejected:
                raise
            logger.warning(
                "Gemini model=%s rejected thinkingConfig (level=%s); retrying without thinkingConfig.",
                exc.details.get("model", candidate_models[0]),
                thinking_level,
            )
            stripped_payload = self._build_generation_payload(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                json_mode=json_mode,
                max_output_tokens=max_output_tokens,
                thinking_level=None,
                include_thinking=False,
            )
            return await _post_gemini_json(
                candidate_models=candidate_models,
                action="generateContent",
                payload=stripped_payload,
                api_key=self._api_key,
                request_timeout=self._timeout,
                operation="council",
                error_code="GEMINI_CHAT_ERROR",
                http_client=self._http_client,
                max_transient_retries=self._max_transient_retries,
                retry_delay_seconds=self._retry_delay_seconds,
                chat_quota_cooldown_seconds=self._chat_quota_cooldown_seconds,
            )

    async def _invoke_once(
        self,
        *,
        candidate_models: Sequence[str],
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        json_mode: bool,
        max_output_tokens: int | None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None,
    ) -> tuple[str, str | None]:
        data = await self._post_with_thinking_fallback(
            candidate_models=candidate_models,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=json_mode,
            max_output_tokens=max_output_tokens,
            thinking_level=thinking_level,
        )
        text_out = _extract_candidate_text(data)
        finish_reason, thoughts_tokens, candidates_tokens = _extract_candidate_diagnostics(data)
        if finish_reason == "MAX_TOKENS" or (
            finish_reason is not None and finish_reason not in {"STOP", "FINISH_REASON_UNSPECIFIED"}
        ):
            logger.warning(
                "Gemini council response non-STOP finish_reason=%s "
                "(model=%s, json_mode=%s, thoughts_tokens=%s, candidates_tokens=%s, output_chars=%d).",
                finish_reason,
                candidate_models[0],
                json_mode,
                thoughts_tokens,
                candidates_tokens,
                len(text_out),
            )
        else:
            logger.info(
                "Gemini council response received "
                "(model=%s, json_mode=%s, finish_reason=%s, thoughts_tokens=%s, candidates_tokens=%s, output_chars=%d).",
                candidate_models[0],
                json_mode,
                finish_reason or "UNSPECIFIED",
                thoughts_tokens,
                candidates_tokens,
                len(text_out),
            )
        return text_out, finish_reason

    async def _invoke(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        json_mode: bool,
        max_output_tokens: int | None = None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None = None,
        min_output_chars: int | None = None,
    ) -> str:
        text_out, finish_reason = await self._invoke_once(
            candidate_models=self._candidate_models,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=json_mode,
            max_output_tokens=max_output_tokens,
            thinking_level=thinking_level,
        )

        needs_truncation_retry = (finish_reason == "MAX_TOKENS") or (
            min_output_chars is not None and len(text_out) < min_output_chars
        )
        if needs_truncation_retry:
            logger.warning(
                "Retrying Gemini council request once after truncated/short output "
                "(finish_reason=%s, output_chars=%d, min_output_chars=%s).",
                finish_reason,
                len(text_out),
                min_output_chars,
            )
            retry_models = (
                self._candidate_models[1:]
                if thinking_level == "LOW" and len(self._candidate_models) > 1
                else self._candidate_models
            )
            retry_text, retry_finish = await self._invoke_once(
                candidate_models=retry_models,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                json_mode=json_mode,
                max_output_tokens=max(max_output_tokens or 0, 8192),
                thinking_level="LOW",
            )
            if retry_text and (
                not text_out
                or (finish_reason == "MAX_TOKENS" and retry_finish != "MAX_TOKENS")
                or len(retry_text) > len(text_out)
            ):
                text_out = retry_text

        if not text_out:
            raise ExternalServiceError(
                "Gemini council returned an empty response.",
                code="GEMINI_EMPTY_RESPONSE",
                status_code=503,
                is_transient=True,
            )
        return text_out

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.15,
        max_output_tokens: int | None = None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None = None,
    ) -> dict[str, Any]:
        raw = await self._invoke(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=True,
            max_output_tokens=max_output_tokens,
            thinking_level=thinking_level,
        )
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise ExternalServiceError(
                "Gemini council returned malformed JSON output.",
                code="GEMINI_INVALID_JSON",
                status_code=503,
                is_transient=False,
            ) from exc
        if not isinstance(parsed, dict):
            raise ExternalServiceError(
                "Gemini council JSON output must be an object.",
                code="GEMINI_INVALID_JSON",
                status_code=503,
                is_transient=False,
            )
        return parsed

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.25,
        max_output_tokens: int | None = None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None = None,
        min_output_chars: int | None = None,
    ) -> str:
        return await self._invoke(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=False,
            max_output_tokens=max_output_tokens,
            thinking_level=thinking_level,
            min_output_chars=min_output_chars,
        )


def _extract_embedded_json(marker: str, text: str) -> dict[str, Any]:
    pattern = re.compile(
        rf"<{re.escape(marker)}>\s*(\{{.*?\}})\s*</{re.escape(marker)}>", re.DOTALL
    )
    match = pattern.search(text)
    if not match:
        return {}
    try:
        parsed = json.loads(match.group(1))
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


class DeterministicStubLLMProvider:
    """Offline development/test LLM provider synthesizing responses strictly from prompt Fact-Pack."""

    def __init__(self, *, model_name: str = "stub-neuro-symbolic-council-v1") -> None:
        self._model_name = model_name

    @property
    def model_name(self) -> str:
        return self._model_name

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.15,
        max_output_tokens: int | None = None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None = None,
    ) -> dict[str, Any]:
        _ = (temperature, max_output_tokens, thinking_level)
        sys_upper = system_prompt.upper()
        payload = _extract_embedded_json("COUNCIL_INPUT", user_prompt)
        fact_pack = payload.get("fact_pack", {}) if isinstance(payload, dict) else {}
        if not isinstance(fact_pack, dict):
            fact_pack = {}

        if "NODE0_ROUTER" in sys_upper:
            msg = str(payload.get("user_message") or user_prompt).lower()
            if any(
                k in msg
                for k in (
                    "kill myself",
                    "end my life",
                    "suicide",
                    "self harm",
                    "self-harm",
                    "want to die",
                    "no reason to live",
                )
            ):
                emotion = "severe_distress"
            elif any(
                k in msg
                for k in ("fake", "nonsense", "scam", "prove", "garbage", "bs", "skeptic", "angry")
            ):
                emotion = "angry_skeptical"
            elif any(
                k in msg
                for k in ("urgent", "today", "tomorrow", "right now", "deadline", "offer", "accept")
            ):
                emotion = "urgent_decision"
            elif any(
                k in msg
                for k in (
                    "worried",
                    "anxious",
                    "scared",
                    "afraid",
                    "stress",
                    "suffering",
                    "pain",
                    "stuck",
                )
            ):
                emotion = "worried_anxious"
            else:
                emotion = "calm_curious"

            domain = "general"
            if any(
                kw in msg
                for kw in (
                    "muhurta",
                    "sumuhurtam",
                    "patrika",
                    "uttama",
                    "shubha",
                    "griha pravesh",
                    "auspicious date",
                )
            ):
                domain = "timing"
            else:
                for cand, kws in (
                    (
                        "marriage",
                        ("marriage", "spouse", "partner", "relationship", "love", "wedding"),
                    ),
                    (
                        "dosha",
                        ("dosha", "kaal sarp", "pitru", "shrapit", "kemadruma", "manglik"),
                    ),
                    (
                        "remedies",
                        (
                            "remedy",
                            "remedies",
                            "gemstone",
                            "ratna",
                            "mantra",
                            "puja",
                            "daan",
                            "pukhraj",
                            "neelam",
                            "moonga",
                            "panna",
                            "manikya",
                            "gomed",
                            "sapphire",
                            "emerald",
                            "coral",
                        ),
                    ),
                    (
                        "career",
                        (
                            "career",
                            "job",
                            "promotion",
                            "work",
                            "profession",
                            "business",
                            "education",
                            "exam",
                            "exams",
                            "study",
                            "studies",
                            "degree",
                            "college",
                            "university",
                            "academic",
                            "scholarship",
                        ),
                    ),
                    ("finance", ("money", "wealth", "finance", "income", "debt", "investment")),
                    ("health", ("health", "illness", "medical", "recovery", "disease", "vitality")),
                    (
                        "timing",
                        ("when", "dasha", "transit", "gochar", "timing", "year", "varshaphal"),
                    ),
                ):
                    if any(kw in msg for kw in kws):
                        domain = cand
                        break
            return {"emotion_state": emotion, "domain": domain}

        parashari = fact_pack.get("parashari", {})
        kp = fact_pack.get("kp", {})
        jaimini = fact_pack.get("jaimini", {})
        gochar = fact_pack.get("gochar", {})
        varshaphal = fact_pack.get("varshaphal", {})
        dasha = parashari.get("active_dasha", {})
        lagna = parashari.get("lagna_rashi", "Unknown")
        moon = parashari.get("moon_rashi", "Unknown")
        md = dasha.get("mahadasha", "Unknown")
        ad = dasha.get("antardasha", "Unknown")
        rules = payload.get("cited_rules", [])
        cited_rule_ids = [
            str(r.get("rule_code"))
            for r in (rules if isinstance(rules, list) else [])
            if isinstance(r, dict) and r.get("rule_code")
        ][:3]

        if "SPECIALIST_PARASHARI" in sys_upper:
            yogas = parashari.get("key_yogas", [])
            top_yoga = (
                yogas[0]["name"] if isinstance(yogas, list) and yogas else "natal dignity balance"
            )
            sav_total = parashari.get("ashtakavarga", {}).get("sav_total", 337)
            cancellations: list[str] = []
            planets_map = parashari.get("planets", {})
            if isinstance(planets_map, dict):
                for p_key, p_val in planets_map.items():
                    if isinstance(p_val, dict):
                        nb = p_val.get("neecha_bhanga", {})
                        if isinstance(nb, dict) and nb.get("is_cancelled") is True:
                            cancellations.append(f"{p_key.title()} Neecha Bhanga active")
                        if p_val.get("is_vargottama") is True:
                            cancellations.append(f"{p_key.title()} Vargottama D-9 stability")
            doshas_raw = fact_pack.get("doshas", [])
            if isinstance(doshas_raw, list):
                for d_item in doshas_raw:
                    if (
                        isinstance(d_item, dict)
                        and d_item.get("is_present")
                        and not d_item.get("is_effective")
                    ):
                        cancellations.append(f"{d_item.get('name', d_item.get('code'))} cancelled")
            return {
                "system": "parashari",
                "stance": "favorable" if isinstance(yogas, list) and yogas else "mixed",
                "key_findings": (
                    f"{lagna} Lagna with {moon} Moon; active Vimshottari {md}-{ad} period; "
                    f"notable yoga focus on {top_yoga} (SAV total {sav_total})."
                ),
                "timing_window": f"Vimshottari {md} MD / {ad} AD (ends {dasha.get('antardasha_end_utc', 'current cycle')})",
                "cited_facts": [
                    f"Lagna: {lagna}",
                    f"Moon: {moon}",
                    f"Active Dasha: {md}-{ad}",
                ],
                "cited_rule_ids": cited_rule_ids,
                "cancellations_applied": cancellations[:4],
                "tensions_and_caveats": [
                    f"Monitor {ad} Antardasha transition toward {dasha.get('next_antardasha', {}).get('lord', 'next period')}"
                    if isinstance(dasha.get("next_antardasha"), dict)
                    else "Verify D-9 and D-10 pacing alongside D-1 promise"
                ],
                "confidence": 0.86,
            }

        if "SPECIALIST_KP" in sys_upper:
            cusps = kp.get("cusp_sub_lords", {})
            c10 = cusps.get("10", {}) if isinstance(cusps, dict) else {}
            c7 = cusps.get("7", {}) if isinstance(cusps, dict) else {}
            sigs = kp.get("house_significators", {})
            s10 = sigs.get("10", []) if isinstance(sigs, dict) else []
            return {
                "system": "kp",
                "stance": "favorable" if s10 else "mixed",
                "key_findings": (
                    f"10th cusp sub-lord {c10.get('sub_lord', 'n/a')} and 7th cusp sub-lord "
                    f"{c7.get('sub_lord', 'n/a')} govern current promise via A-D significators."
                ),
                "timing_window": f"DBA aligned with {md}-{ad} Star/Sub lords",
                "cited_facts": [
                    f"10th Sub-Lord: {c10.get('sub_lord', 'n/a')}",
                    f"7th Sub-Lord: {c7.get('sub_lord', 'n/a')}",
                ],
                "cited_rule_ids": cited_rule_ids,
                "cancellations_applied": [
                    "Level A/B significators take priority over weaker D-1 appearances"
                ],
                "tensions_and_caveats": [
                    "Sub-lord linkage to 6/8/12 moderates pace until supportive Bhukti/Antara"
                ],
                "confidence": 0.84,
            }

        if "SPECIALIST_JAIMINI" in sys_upper:
            ak = jaimini.get("atmakaraka", "n/a")
            karakamsha = jaimini.get("karakamsha_rashi", "n/a")
            chara = jaimini.get("active_chara_dasha", {})
            return {
                "system": "jaimini",
                "stance": "favorable",
                "key_findings": (
                    f"Atmakaraka {ak} with Karakamsha in {karakamsha}, Arudha Lagna in "
                    f"{jaimini.get('arudha_lagna_rashi', 'n/a')}, running Chara Dasha "
                    f"{chara.get('mahadasha_rashi', 'n/a')}-{chara.get('antardasha_rashi', 'n/a')}."
                ),
                "timing_window": f"Chara Dasha {chara.get('mahadasha_rashi', 'n/a')}-{chara.get('antardasha_rashi', 'n/a')}",
                "cited_facts": [
                    f"Atmakaraka: {ak}",
                    f"Karakamsha: {karakamsha}",
                    f"Arudha Lagna: {jaimini.get('arudha_lagna_rashi', 'n/a')}",
                ],
                "cited_rule_ids": cited_rule_ids,
                "cancellations_applied": [
                    "Rashi Drishti onto Karakamsha and Arudha Lagna provides structural support"
                ],
                "tensions_and_caveats": [
                    "Balance internal Atmakaraka lessons with external Arudha Lagna standing"
                ],
                "confidence": 0.80,
            }

        if "SPECIALIST_GOCHAR_VARSHAPHAL" in sys_upper:
            ss = gochar.get("sade_sati", {})
            active_mudda = varshaphal.get("active_mudda_dasha", {})
            muhurta = (
                fact_pack.get("muhurta") if isinstance(fact_pack.get("muhurta"), dict) else None
            )
            muhurta_note = ""
            if muhurta:
                verdict = str(muhurta.get("date_verdict") or "").strip().lower()
                avoid_reasons = [
                    str(item).strip()
                    for item in (muhurta.get("avoid_reasons_plain") or [])
                    if str(item).strip()
                ]
                m_lagna = str(muhurta.get("muhurta_lagna") or "").strip()
                if verdict == "avoid":
                    reasons_text = (
                        "; ".join(avoid_reasons[:3])
                        if avoid_reasons
                        else "classical Panchanga restrictions"
                    )
                    muhurta_note = (
                        f" Sumuhurtam ({muhurta.get('event_type', 'general')}): "
                        f"Date advised to reschedule calmly due to {reasons_text}."
                    )
                else:
                    tier_str = str(muhurta.get("priest_tier") or verdict or "shubha").title()
                    lagna_str = f", Muhurta Lagna {m_lagna}" if m_lagna else ""
                    muhurta_note = (
                        f" Sumuhurtam ({muhurta.get('event_type', 'general')}): "
                        f"{tier_str}{lagna_str}."
                    )
            return {
                "system": "gochar_varshaphal",
                "stance": "mixed" if ss.get("is_active") else "favorable",
                "key_findings": (
                    f"Sade Sati is {'active (' + str(ss.get('phase')) + ')' if ss.get('is_active') else 'inactive'}; "
                    f"Annual Varsheshwar is {varshaphal.get('varsheshwar', 'n/a')} with Muntha in "
                    f"house {varshaphal.get('muntha_house', 'n/a')} and Mudda Dasha "
                    f"{active_mudda.get('lord', 'n/a')}.{muhurta_note}"
                ),
                "timing_window": f"Mudda {active_mudda.get('lord', 'current')} period / live Gochar",
                "cited_facts": [
                    f"Sade Sati Active: {bool(ss.get('is_active'))}",
                    f"Varsheshwar: {varshaphal.get('varsheshwar', 'n/a')}",
                ],
                "cited_rule_ids": cited_rule_ids,
                "cancellations_applied": [
                    "Ashtakavarga BAV/SAV bindus cushion Saturn transit pressure"
                ],
                "tensions_and_caveats": [
                    "Verify Vedha obstructions across fast-moving inner transits"
                ],
                "confidence": 0.85,
            }

        if "DEEP_RETHINK_CRITIQUE" in sys_upper:
            return {
                "critique_notes": (
                    f"Verified alignment across {lagna} Lagna, {moon} Moon, Vimshottari {md}-{ad}, "
                    f"Sade Sati active={bool(gochar.get('sade_sati', {}).get('is_active'))}, and safe remedies only."
                ),
                "confidence_adjustment": 0.02,
            }

        return {"status": "ok"}

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.25,
        max_output_tokens: int | None = None,
        thinking_level: Literal["LOW", "MEDIUM", "HIGH"] | None = None,
        min_output_chars: int | None = None,
    ) -> str:
        _ = (system_prompt, temperature, max_output_tokens, thinking_level, min_output_chars)
        payload = _extract_embedded_json("COUNCIL_INPUT", user_prompt)
        fact_pack = payload.get("fact_pack", {}) if isinstance(payload, dict) else {}
        if not isinstance(fact_pack, dict):
            fact_pack = {}
        parashari = fact_pack.get("parashari", {})
        gochar = fact_pack.get("gochar", {})
        varshaphal = fact_pack.get("varshaphal", {})
        remedies = fact_pack.get("doshas_and_remedies", {}).get("remedies", {})
        dasha = parashari.get("active_dasha", {})

        lagna = parashari.get("lagna_rashi", "Unknown")
        moon = parashari.get("moon_rashi", "Unknown")
        md = dasha.get("mahadasha", "Unknown")
        ad = dasha.get("antardasha", "Unknown")
        ss_active = bool(gochar.get("sade_sati", {}).get("is_active", False))
        ss_text = (
            f"Sade Sati is currently active ({gochar.get('sade_sati', {}).get('phase', 'active')})"
            if ss_active
            else "Sade Sati is not active"
        )

        safe_gems = [
            f"{item.get('gemstone_name')} ({item.get('planet')})"
            for item in remedies.get("trikona_gemstones", [])
            if isinstance(item, dict) and item.get("is_safe_to_recommend")
        ]
        planet_rems = remedies.get("planet_remedies", {})
        md_key = str(md).lower()
        md_remedy = planet_rems.get(md_key, {}) if isinstance(planet_rems, dict) else {}
        mantra = md_remedy.get("mantra", "Om Shanti")
        daan = md_remedy.get("daan_item", "charitable service")

        domain = str(payload.get("domain", "general"))
        deep_rethink = bool(payload.get("deep_rethink_mode", False))
        compassionate = bool(payload.get("compassionate_remedy_mode", False))
        opinions = payload.get("specialist_opinions", [])
        cited_rules = payload.get("cited_rules", [])

        lines: list[str] = []
        if compassionate:
            lines.append(
                "Take heart—challenging planetary periods are passing chapters rather than permanent verdicts, "
                "and your natal and transit chart already points toward steadier relief."
            )
        elif deep_rethink:
            lines.append(
                "### Multi-System Jyotish Assessment\n\n"
                "Below is a close reading synthesized across Parashari, KP, Jaimini, and Gochar placements."
            )

        lines.append(
            f"### {domain.title()} Outlook & Active Timing\n\n"
            f"With **{lagna}** Lagna and **{moon}** Moon, you are currently walking through "
            f"**{md} Mahadasha** and **{ad} Antardasha**. In current transits, {ss_text}, "
            f"while your annual Varshaphal chart is led by **{varshaphal.get('varsheshwar', 'n/a')}**."
        )

        muhurta_ctx = (
            fact_pack.get("muhurta") if isinstance(fact_pack.get("muhurta"), dict) else None
        )
        if muhurta_ctx:
            event_lbl = str(muhurta_ctx.get("event_type") or "auspicious").replace("_", " ")
            verdict_low = str(muhurta_ctx.get("date_verdict") or "").strip().lower()
            avoid_reasons = [
                str(item).strip()
                for item in (muhurta_ctx.get("avoid_reasons_plain") or [])
                if str(item).strip()
            ]
            m_lagna = str(muhurta_ctx.get("muhurta_lagna") or "").strip()
            lagna_phrase = f" with {m_lagna} Muhurta Lagna" if m_lagna else ""
            if verdict_low == "avoid":
                reasons_joined = (
                    "; ".join(avoid_reasons[:4])
                    if avoid_reasons
                    else "unfavorable Panchanga combinations on this calendar date"
                )
                lines.append(
                    f"### Sumuhurtam Guidance ({event_lbl})\n\n"
                    f"It is calmer and wiser to **avoid this date** for {event_lbl} because of: "
                    f"{reasons_joined}. Consider stepping to the nearest favourable *Uttama* or *Shubha* window instead."
                )
            else:
                tier_label = str(muhurta_ctx.get("priest_tier") or verdict_low or "shubha").title()
                highlights = (
                    ", ".join(muhurta_ctx.get("auspicious_highlights") or [])
                    or "verified Panchanga purity"
                )
                lines.append(
                    f"### Sumuhurtam Guidance ({event_lbl})\n\n"
                    f"This window holds **{tier_label}** standing{lagna_phrase}: {highlights}."
                )

        if isinstance(opinions, list) and opinions:
            bullet_lines = ["### Classical Perspectives"]
            for op in opinions:
                if isinstance(op, dict):
                    cancels = [
                        str(c).strip()
                        for c in (op.get("cancellations_applied") or [])
                        if str(c).strip()
                    ]
                    caveats = [
                        str(t).strip()
                        for t in (op.get("tensions_and_caveats") or [])
                        if str(t).strip()
                    ]
                    extra = ""
                    if cancels:
                        extra += f" *Cancellations:* {'; '.join(cancels[:2])}."
                    if caveats:
                        extra += f" *Caveat:* {caveats[0]}."
                    bullet_lines.append(
                        f"- **{str(op.get('system', 'system')).upper()} ({op.get('stance', 'neutral')}):** "
                        f"{op.get('key_findings', '')} *Window:* {op.get('timing_window', 'n/a')}.{extra}"
                    )
            lines.append("\n".join(bullet_lines))

        remedy_section = [
            "### Gentle Remedial Support",
            f"> Mantra: `{mantra}`",
            f"- **Daan & Pacification:** Offering {daan} helps harmonize the active period cleanly.",
        ]
        if safe_gems:
            remedy_section.append(
                f"- **Gemstone Guidance:** If desired after consultation, **{', '.join(safe_gems[:1])}** aligns cleanly with your Lagna lordships."
            )
        else:
            remedy_section.append(
                "- **Gemstone Guidance:** No gemstones are recommended right now, as avoiding ratna amplification protects weaker dusthana or maraka lordships."
            )
        lines.append("\n\n".join(remedy_section))

        if isinstance(cited_rules, list) and cited_rules:
            refs = [
                f"{r.get('title')} ({r.get('source_book')})"
                for r in cited_rules[:3]
                if isinstance(r, dict)
            ]
            if refs:
                lines.append(f"**Classical Principles Referenced:** {'; '.join(refs)}.")

        return "\n\n".join(lines)


def _build_llm_provider_for_model(
    settings: Settings,
    *,
    model_name: str,
    timeout_seconds: float,
    stage_kind: Literal["router", "council"],
    http_client: httpx.AsyncClient | None = None,
) -> LLMProvider:
    from src.integrations.openai_compat_client import (
        ChainedLLMProvider,
        OpenAICompatibleLLMProvider,
    )

    api_key = (settings.gemini_api_key or "").strip()
    fallback_base_url = (settings.fallback_llm_base_url or "").strip()
    fallback_api_key = (
        settings.fallback_llm_api_key.get_secret_value().strip()
        if settings.fallback_llm_api_key is not None
        else ""
    )
    fallback_configured = bool(
        fallback_base_url and fallback_api_key and settings.fallback_llm_models
    )

    provider_order = [
        name.strip().lower() for name in settings.llm_provider_order.split(",") if name.strip()
    ]
    if not provider_order:
        provider_order = ["gemini", "fallback"]

    gemini_enabled = bool(api_key and "gemini" in provider_order)
    fallback_enabled = bool(fallback_configured and "fallback" in provider_order)
    chained_with_fallback = gemini_enabled and fallback_enabled
    # When Gemini is first and an external backup exists, a 429/503 must reach
    # NVIDIA before trying the other Gemini models. Otherwise a burst of
    # Gemini quota failures can consume the full consultation time budget.
    external_backup_next = chained_with_fallback and provider_order.index(
        "gemini"
    ) < provider_order.index("fallback")
    gemini_rescue_models = (
        _build_candidate_model_chain(model_name, settings.gemini_fallback_models)[1:]
        if external_backup_next
        else ()
    )

    ordered_providers: list[tuple[str, LLMProvider]] = []
    for provider_name in provider_order:
        if provider_name == "gemini" and api_key:
            ordered_providers.append(
                (
                    "gemini",
                    GeminiLLMProvider(
                        api_key=api_key,
                        model_name=model_name,
                        fallback_models=(
                            () if external_backup_next else settings.gemini_fallback_models
                        ),
                        timeout_seconds=timeout_seconds,
                        http_client=http_client,
                        # Fail over immediately after 1 fast round when fallback LLM is chained.
                        max_transient_retries=(
                            0 if chained_with_fallback else settings.gemini_transient_retry_attempts
                        ),
                        retry_delay_seconds=_resolve_retry_delay(settings),
                        chat_quota_cooldown_seconds=settings.gemini_chat_quota_cooldown_seconds,
                    ),
                )
            )
        elif provider_name == "fallback" and fallback_configured:
            ordered_providers.append(
                (
                    "fallback",
                    OpenAICompatibleLLMProvider(
                        base_url=fallback_base_url,
                        api_key=fallback_api_key,
                        models=settings.fallback_llm_models,
                        timeout_seconds=settings.fallback_llm_timeout_seconds,
                        reasoning_budget_tokens=settings.fallback_llm_reasoning_budget_tokens,
                        http_client=http_client,
                    ),
                )
            )

    if gemini_rescue_models:
        # If the external backup is unavailable, try lower-cost Gemini
        # alternatives as a final, bounded recovery path.
        ordered_providers.append(
            (
                "gemini_rescue",
                GeminiLLMProvider(
                    api_key=api_key,
                    model_name=gemini_rescue_models[0],
                    fallback_models=gemini_rescue_models[1:],
                    timeout_seconds=timeout_seconds,
                    http_client=http_client,
                    max_transient_retries=0,
                    retry_delay_seconds=0.0,
                    chat_quota_cooldown_seconds=settings.gemini_chat_quota_cooldown_seconds,
                ),
            )
        )

    if len(ordered_providers) > 1:
        primary_timeout = (
            settings.llm_router_primary_attempt_timeout_seconds
            if stage_kind == "router"
            else settings.llm_council_primary_attempt_timeout_seconds
        )
        total_timeout = (
            settings.llm_router_chain_timeout_seconds
            if stage_kind == "router"
            else settings.llm_council_chain_timeout_seconds
        )
        return ChainedLLMProvider(
            ordered_providers,
            primary_attempt_timeout_seconds=primary_timeout,
            total_timeout_seconds=total_timeout,
        )
    if len(ordered_providers) == 1:
        return ordered_providers[0][1]

    if settings.env in ("development", "test"):
        return DeterministicStubLLMProvider()
    raise ExternalServiceError(
        "TARAVYA_GEMINI_API_KEY is required when env is not development/test.",
        code="GEMINI_API_KEY_MISSING",
        status_code=503,
        is_transient=False,
    )


def build_router_llm_provider(
    settings: Settings,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> LLMProvider:
    """Resolve fast lightweight LLMProvider for Node 0 intent/emotion routing."""
    return _build_llm_provider_for_model(
        settings,
        model_name=settings.gemini_router_model,
        timeout_seconds=settings.gemini_timeout_seconds,
        stage_kind="router",
        http_client=http_client,
    )


def build_council_llm_provider(
    settings: Settings,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> LLMProvider:
    """Resolve reasoning-capable LLMProvider for Specialists, Deep-Rethink, and Judge."""
    return _build_llm_provider_for_model(
        settings,
        model_name=settings.gemini_council_model,
        timeout_seconds=settings.gemini_council_timeout_seconds,
        stage_kind="council",
        http_client=http_client,
    )


def build_llm_provider(
    settings: Settings,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> LLMProvider:
    """Resolve active LLMProvider (council model) enforcing non-dev secret requirements."""
    return build_council_llm_provider(settings, http_client=http_client)
