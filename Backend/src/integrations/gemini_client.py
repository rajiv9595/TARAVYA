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
    ) -> dict[str, Any]:
        """Generate structured JSON output constrained by prompt schema."""

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.25,
    ) -> str:
        """Generate grounded archival prose response."""


class GeminiLLMProvider:
    """Async Gemini generateContent client sending keys exclusively in x-goog-api-key header."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "gemini-2.5-flash",
        timeout_seconds: float = 45.0,
        http_client: httpx.AsyncClient | None = None,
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
        self._model_name = _validate_model_id(model_name)
        self._timeout = httpx.Timeout(timeout_seconds)
        self._http_client = http_client

    @property
    def model_name(self) -> str:
        return self._model_name

    async def _invoke(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        json_mode: bool,
    ) -> str:
        url = f"{_GEMINI_API_BASE}/models/{self._model_name}:generateContent"
        headers = {
            "x-goog-api-key": self._api_key,
            "Content-Type": "application/json",
        }
        generation_config: dict[str, Any] = {"temperature": temperature}
        if json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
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
                "Gemini council request timed out.",
                code="GEMINI_TIMEOUT",
                status_code=503,
                is_transient=True,
            ) from exc
        except httpx.RequestError as exc:
            raise ExternalServiceError(
                "Gemini council network error.",
                code="GEMINI_NETWORK_ERROR",
                status_code=503,
                is_transient=True,
            ) from exc

        if response.status_code >= 400:
            is_transient = response.status_code in {408, 429, 500, 502, 503, 504}
            raise ExternalServiceError(
                f"Gemini council API returned status {response.status_code}.",
                code="GEMINI_CHAT_ERROR",
                status_code=503,
                details={"upstream_status": response.status_code},
                is_transient=is_transient,
            )

        text_out = _extract_candidate_text(response.json())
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
    ) -> dict[str, Any]:
        raw = await self._invoke(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=True,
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
    ) -> str:
        return await self._invoke(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=False,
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
    ) -> dict[str, Any]:
        _ = temperature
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
            for cand, kws in (
                ("career", ("career", "job", "promotion", "work", "profession", "business")),
                ("marriage", ("marriage", "spouse", "partner", "relationship", "love", "wedding")),
                ("finance", ("money", "wealth", "finance", "income", "debt", "investment")),
                ("health", ("health", "illness", "medical", "recovery", "disease", "vitality")),
                ("remedies", ("remedy", "remedies", "gemstone", "ratna", "mantra", "puja", "daan")),
                ("dosha", ("dosha", "kaal sarp", "pitru", "shrapit", "kemadruma", "manglik")),
                ("timing", ("when", "dasha", "transit", "gochar", "timing", "year", "varshaphal")),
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
                "confidence": 0.80,
            }

        if "SPECIALIST_GOCHAR_VARSHAPHAL" in sys_upper:
            ss = gochar.get("sade_sati", {})
            active_mudda = varshaphal.get("active_mudda_dasha", {})
            return {
                "system": "gochar_varshaphal",
                "stance": "mixed" if ss.get("is_active") else "favorable",
                "key_findings": (
                    f"Sade Sati is {'active (' + str(ss.get('phase')) + ')' if ss.get('is_active') else 'inactive'}; "
                    f"Annual Varsheshwar is {varshaphal.get('varsheshwar', 'n/a')} with Muntha in "
                    f"house {varshaphal.get('muntha_house', 'n/a')} and Mudda Dasha "
                    f"{active_mudda.get('lord', 'n/a')}."
                ),
                "timing_window": f"Mudda {active_mudda.get('lord', 'current')} period / live Gochar",
                "cited_facts": [
                    f"Sade Sati Active: {bool(ss.get('is_active'))}",
                    f"Varsheshwar: {varshaphal.get('varsheshwar', 'n/a')}",
                ],
                "cited_rule_ids": cited_rule_ids,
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
    ) -> str:
        _ = (system_prompt, temperature)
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
                "Take a steady breath—challenging planetary periods are temporary chapters rather than permanent verdicts, "
                "and your verified natal and transit indicators show concrete relief windows."
            )
        elif deep_rethink:
            lines.append(
                "Cross-Verified Multi-System Assessment (strictly anchored to computed ephemeris data and classical rules):"
            )

        lines.append(
            f"**Core Verified Chart Baseline ({domain.title()} Focus):** "
            f"Your natal Lagna is {lagna} and Moon sign is {moon}. You are currently in "
            f"Vimshottari {md} Mahadasha and {ad} Antardasha. In Gochar transits, {ss_text}, "
            f"and the active Varsheshwar for the year is {varshaphal.get('varsheshwar', 'n/a')}."
        )

        if isinstance(opinions, list) and opinions:
            lines.append("**Multi-System Synthesis:**")
            for op in opinions:
                if isinstance(op, dict):
                    lines.append(
                        f"- **{str(op.get('system', 'system')).upper()} ({op.get('stance', 'neutral')}):** "
                        f"{op.get('key_findings', '')} Timing: {op.get('timing_window', 'n/a')}."
                    )

        remedy_clause = f"**Safe Remedial Guidance:** Grounded Mantra (`{mantra}`) and Daan ({daan}) are safe and constructive."
        if safe_gems:
            remedy_clause += (
                f" Eligible strengthening stone per safety audit: {', '.join(safe_gems[:1])}."
            )
        else:
            remedy_clause += " No gemstones are recommended here because safety exclusions protect against amplifying dusthana or maraka lordships."
        lines.append(remedy_clause)

        if isinstance(cited_rules, list) and cited_rules:
            refs = [
                f"{r.get('title')} ({r.get('source_book')})"
                for r in cited_rules[:3]
                if isinstance(r, dict)
            ]
            if refs:
                lines.append(f"**Classical References Grounded:** {'; '.join(refs)}.")

        return "\n\n".join(lines)


def build_llm_provider(
    settings: Settings,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> LLMProvider:
    """Resolve active LLMProvider enforcing non-dev secret requirements."""
    api_key = (settings.gemini_api_key or "").strip()
    if api_key:
        return GeminiLLMProvider(
            api_key=api_key,
            model_name=settings.gemini_chat_model,
            timeout_seconds=settings.gemini_council_timeout_seconds,
            http_client=http_client,
        )
    if settings.env in ("development", "test"):
        return DeterministicStubLLMProvider()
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
    ) -> dict[str, Any]:
        """Generate structured JSON output constrained by prompt schema."""

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.25,
    ) -> str:
        """Generate grounded archival prose response."""


class GeminiLLMProvider:
    """Async Gemini generateContent client sending keys exclusively in x-goog-api-key header."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "gemini-2.5-flash",
        timeout_seconds: float = 45.0,
        http_client: httpx.AsyncClient | None = None,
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
        self._model_name = _validate_model_id(model_name)
        self._timeout = httpx.Timeout(timeout_seconds)
        self._http_client = http_client

    @property
    def model_name(self) -> str:
        return self._model_name

    async def _invoke(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        json_mode: bool,
    ) -> str:
        url = f"{_GEMINI_API_BASE}/models/{self._model_name}:generateContent"
        headers = {
            "x-goog-api-key": self._api_key,
            "Content-Type": "application/json",
        }
        generation_config: dict[str, Any] = {"temperature": temperature}
        if json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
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
                "Gemini council request timed out.",
                code="GEMINI_TIMEOUT",
                status_code=503,
                is_transient=True,
            ) from exc
        except httpx.RequestError as exc:
            raise ExternalServiceError(
                "Gemini council network error.",
                code="GEMINI_NETWORK_ERROR",
                status_code=503,
                is_transient=True,
            ) from exc

        if response.status_code >= 400:
            is_transient = response.status_code in {408, 429, 500, 502, 503, 504}
            raise ExternalServiceError(
                f"Gemini council API returned status {response.status_code}.",
                code="GEMINI_CHAT_ERROR",
                status_code=503,
                details={"upstream_status": response.status_code},
                is_transient=is_transient,
            )

        text_out = _extract_candidate_text(response.json())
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
    ) -> dict[str, Any]:
        raw = await self._invoke(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=True,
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
    ) -> str:
        return await self._invoke(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=False,
        )


def _extract_embedded_json(marker: str, text: str) -> dict[str, Any]:
    pattern = re.compile(rf"<{re.escape(marker)}>\s*(\{{.*?\}})\s*</{re.escape(marker)}>", re.DOTALL)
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
    ) -> dict[str, Any]:
        _ = temperature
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
                for k in ("worried", "anxious", "scared", "afraid", "stress", "suffering", "pain", "stuck")
            ):
                emotion = "worried_anxious"
            else:
                emotion = "calm_curious"

            domain = "general"
            for cand, kws in (
                ("career", ("career", "job", "promotion", "work", "profession", "business")),
                ("marriage", ("marriage", "spouse", "partner", "relationship", "love", "wedding")),
                ("finance", ("money", "wealth", "finance", "income", "debt", "investment")),
                ("health", ("health", "illness", "medical", "recovery", "disease", "vitality")),
                ("remedies", ("remedy", "remedies", "gemstone", "ratna", "mantra", "puja", "daan")),
                ("dosha", ("dosha", "kaal sarp", "pitru", "shrapit", "kemadruma", "manglik")),
                ("timing", ("when", "dasha", "transit", "gochar", "timing", "year", "varshaphal")),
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
            top_yoga = yogas[0]["name"] if isinstance(yogas, list) and yogas else "natal dignity balance"
            sav_total = parashari.get("ashtakavarga", {}).get("sav_total", 337)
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
                "confidence": 0.80,
            }

        if "SPECIALIST_GOCHAR_VARSHAPHAL" in sys_upper:
            ss = gochar.get("sade_sati", {})
            active_mudda = varshaphal.get("active_mudda_dasha", {})
            return {
                "system": "gochar_varshaphal",
                "stance": "mixed" if ss.get("is_active") else "favorable",
                "key_findings": (
                    f"Sade Sati is {'active (' + str(ss.get('phase')) + ')' if ss.get('is_active') else 'inactive'}; "
                    f"Annual Varsheshwar is {varshaphal.get('varsheshwar', 'n/a')} with Muntha in "
                    f"house {varshaphal.get('muntha_house', 'n/a')} and Mudda Dasha "
                    f"{active_mudda.get('lord', 'n/a')}."
                ),
                "timing_window": f"Mudda {active_mudda.get('lord', 'current')} period / live Gochar",
                "cited_facts": [
                    f"Sade Sati Active: {bool(ss.get('is_active'))}",
                    f"Varsheshwar: {varshaphal.get('varsheshwar', 'n/a')}",
                ],
                "cited_rule_ids": cited_rule_ids,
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
    ) -> str:
        _ = (system_prompt, temperature)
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
                "Take a steady breath—challenging planetary periods are temporary chapters rather than permanent verdicts, "
                "and your verified natal and transit indicators show concrete relief windows."
            )
        elif deep_rethink:
            lines.append(
                "Cross-Verified Multi-System Assessment (strictly anchored to computed ephemeris data and classical rules):"
            )

        lines.append(
            f"**Core Verified Chart Baseline ({domain.title()} Focus):** "
            f"Your natal Lagna is {lagna} and Moon sign is {moon}. You are currently in "
            f"Vimshottari {md} Mahadasha and {ad} Antardasha. In Gochar transits, {ss_text}, "
            f"and the active Varsheshwar for the year is {varshaphal.get('varsheshwar', 'n/a')}."
        )

        if isinstance(opinions, list) and opinions:
            lines.append("**Multi-System Synthesis:**")
            for op in opinions:
                if isinstance(op, dict):
                    lines.append(
                        f"- **{str(op.get('system', 'system')).upper()} ({op.get('stance', 'neutral')}):** "
                        f"{op.get('key_findings', '')} Timing: {op.get('timing_window', 'n/a')}."
                    )

        remedy_clause = (
            f"**Safe Remedial Guidance:** Grounded Mantra (`{mantra}`) and Daan ({daan}) are safe and constructive."
        )
        if safe_gems:
            remedy_clause += f" Eligible strengthening stone per safety audit: {', '.join(safe_gems[:1])}."
        else:
            remedy_clause += " No gemstones are recommended here because safety exclusions protect against amplifying dusthana or maraka lordships."
        lines.append(remedy_clause)

        if isinstance(cited_rules, list) and cited_rules:
            refs = [
                f"{r.get('title')} ({r.get('source_book')})"
                for r in cited_rules[:3]
                if isinstance(r, dict)
            ]
            if refs:
                lines.append(f"**Classical References Grounded:** {'; '.join(refs)}.")

        return "\n\n".join(lines)


def build_llm_provider(
    settings: Settings,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> LLMProvider:
    """Resolve active LLMProvider enforcing non-dev secret requirements."""
    api_key = (settings.gemini_api_key or "").strip()
    if api_key:
        return GeminiLLMProvider(
            api_key=api_key,
            model_name=settings.gemini_chat_model,
            timeout_seconds=settings.gemini_council_timeout_seconds,
            http_client=http_client,
        )
    if settings.env in ("development", "test"):
        return DeterministicStubLLMProvider()
    raise ExternalServiceError(
        "TARAVYA_GEMINI_API_KEY is required when env is not development/test.",
        code="GEMINI_API_KEY_MISSING",
        status_code=503,
        is_transient=False,
    )

