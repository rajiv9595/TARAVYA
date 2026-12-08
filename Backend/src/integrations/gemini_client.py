"""Provider-agnostic embeddings & LLM rule extraction (Gemini + offline deterministic fallbacks)."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final, Protocol

import httpx

from src.core.config import Settings
from src.core.exceptions import ExternalServiceError, ValidationDomainError
from src.models.ai_knowledge import ASTRO_DOMAINS, ASTRO_SYSTEMS, EMBEDDING_VECTOR_DIM

logger = logging.getLogger("taravya.ai.gemini")

# Prevent httpx/httpcore INFO logging of external HTTP metadata.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

_GEMINI_API_BASE: Final[str] = "https://generativelanguage.googleapis.com/v1beta"
_VALID_MODEL_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9._-]+$")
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


def _validate_model_id(model: str) -> str:
    cleaned = model.strip()
    if cleaned.startswith("models/"):
        cleaned = cleaned.removeprefix("models/")
    if not cleaned or not _VALID_MODEL_RE.fullmatch(cleaned):
        raise ValidationDomainError(
            "Invalid Gemini model identifier configured.",
            code="INVALID_GEMINI_MODEL",
        )
    return cleaned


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
        self._timeout = httpx.Timeout(timeout_seconds)
        self._http_client = http_client

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    async def _post_json(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        headers = {
            "x-goog-api-key": self._api_key,
            "Content-Type": "application/json",
        }
        try:
            if self._http_client is not None:
                response = await self._http_client.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=self._timeout,
                )
            else:
                async with httpx.AsyncClient(
                    timeout=self._timeout,
                    follow_redirects=False,
                ) as client:
                    response = await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise ExternalServiceError(
                "Gemini embedding request timed out.",
                code="GEMINI_TIMEOUT",
                status_code=503,
                is_transient=True,
            ) from exc
        except httpx.RequestError as exc:
            raise ExternalServiceError(
                "Gemini embedding network error.",
                code="GEMINI_NETWORK_ERROR",
                status_code=503,
                is_transient=True,
            ) from exc

        if response.status_code >= 400:
            is_transient = response.status_code in {408, 429, 500, 502, 503, 504}
            raise ExternalServiceError(
                f"Gemini embedding API returned status {response.status_code}.",
                code="GEMINI_EMBEDDING_ERROR",
                status_code=503,
                details={"upstream_status": response.status_code},
                is_transient=is_transient,
            )

        data = response.json()
        if not isinstance(data, dict):
            raise ExternalServiceError(
                "Unexpected response format from Gemini embedding API.",
                code="GEMINI_INVALID_RESPONSE",
                status_code=503,
                is_transient=False,
            )
        return data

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
        url = f"{_GEMINI_API_BASE}/models/{self._model_name}:embedContent"
        payload = {
            "model": f"models/{self._model_name}",
            "content": {"parts": [{"text": cleaned}]},
            "taskType": task_type,
            "outputDimensionality": self._dimension,
        }
        data = await self._post_json(url, payload)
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
        url = f"{_GEMINI_API_BASE}/models/{self._model_name}:batchEmbedContents"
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
            data = await self._post_json(url, payload)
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
            condition = _extract_condition_hints(block, norm_system)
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
                    source_reference=f"{source_title} · Block {idx}"[:180],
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
        model_name: str = "gemini-2.5-flash",
        timeout_seconds: float = 15.0,
        http_client: httpx.AsyncClient | None = None,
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
        self._model_name = _validate_model_id(model_name)
        self._timeout = httpx.Timeout(timeout_seconds)
        self._http_client = http_client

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

        prompt = (
            "You are a classical astrological knowledge curator for TARAVYA. "
            "Extract atomic, standalone astrological rules from the excerpt below. "
            "Return strictly a JSON array of objects, each with keys: "
            "`title` (concise string <= 180 chars), "
            f"`system` (one of: {allowed_systems}; default '{norm_system}'), "
            f"`domain` (one of: {allowed_domains}; default '{norm_domain}'), "
            "`condition_json` (JSON object capturing astrological triggers like planets, houses, signs, yogas), "
            "`effect_text` (clear classical interpretation), "
            "`source_reference` (chapter/verse/page reference within the excerpt if given), "
            "`confidence` (float 0.5 to 0.99).\n"
            f"Source Book: {source_book}\nSource Section: {source_title}\n\n"
            f"Excerpt:\n{cleaned[:12000]}"
        )

        url = f"{_GEMINI_API_BASE}/models/{self._model_name}:generateContent"
        headers = {
            "x-goog-api-key": self._api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }

        try:
            if self._http_client is not None:
                response = await self._http_client.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=self._timeout,
                )
            else:
                async with httpx.AsyncClient(
                    timeout=self._timeout,
                    follow_redirects=False,
                ) as client:
                    response = await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise ExternalServiceError(
                "Gemini extraction request timed out.",
                code="GEMINI_TIMEOUT",
                status_code=503,
                is_transient=True,
            ) from exc
        except httpx.RequestError as exc:
            raise ExternalServiceError(
                "Gemini extraction network error.",
                code="GEMINI_NETWORK_ERROR",
                status_code=503,
                is_transient=True,
            ) from exc

        if response.status_code >= 400:
            is_transient = response.status_code in {408, 429, 500, 502, 503, 504}
            raise ExternalServiceError(
                f"Gemini extraction API returned status {response.status_code}.",
                code="GEMINI_EXTRACTION_ERROR",
                status_code=503,
                details={"upstream_status": response.status_code},
                is_transient=is_transient,
            )

        body = response.json()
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
            cond_dict = cond if isinstance(cond, dict) else {}
            ref = (
                str(item.get("source_reference") or source_title).replace("\x00", "").strip()[:180]
            )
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
    first_part = parts[0]
    if isinstance(first_part, dict):
        text_val = first_part.get("text")
        if isinstance(text_val, str):
            return text_val.strip()
    return ""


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
            timeout_seconds=settings.gemini_timeout_seconds,
            http_client=http_client,
        )
    if settings.env in ("development", "test"):
        return DeterministicRuleExtractor()
    raise ExternalServiceError(
        "TARAVYA_GEMINI_API_KEY is required when env is not development/test.",
        code="GEMINI_API_KEY_MISSING",
        status_code=503,
        is_transient=False,
    )
