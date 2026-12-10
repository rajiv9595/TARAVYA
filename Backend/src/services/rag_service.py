"""Hybrid RAG retrieval service combining pgvector HNSW dense cosine & PostgreSQL TSVECTOR + RRF."""

from __future__ import annotations

import json
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import ValidationDomainError
from src.integrations.gemini_client import EmbeddingProvider
from src.models.ai_knowledge import ASTRO_DOMAINS, ASTRO_SYSTEMS, AstrologicalRule, CaseStudy
from src.repositories.case_study_repo import CaseStudyRepository
from src.repositories.rag_repo import AstrologicalRuleRepository
from src.services.kb_rule_schema import (
    compute_rule_metadata_boost,
    extract_structured_rule_metadata,
)


@dataclass(frozen=True, slots=True)
class RrfScoreEntry:
    """Single fused ranking entry produced by Reciprocal Rank Fusion."""

    rule_id: UUID
    rrf_score: float
    dense_rank: int | None
    sparse_rank: int | None
    dense_similarity: float | None
    sparse_bm25_score: float | None


@dataclass(frozen=True, slots=True)
class HybridSearchHit:
    """Hydrated rule paired with per-leg retrieval scores and fused RRF score."""

    rule: AstrologicalRule
    rrf_score: float
    dense_rank: int | None
    sparse_rank: int | None
    dense_similarity: float | None
    sparse_bm25_score: float | None


@dataclass(frozen=True, slots=True)
class HybridSearchOutput:
    """Full Hybrid RAG query response payload including timing telemetry."""

    query: str
    system_filter: str | None
    domain_filter: str | None
    rrf_k: int
    embedding_model: str
    dense_candidate_count: int
    sparse_candidate_count: int
    embed_latency_ms: float
    dense_latency_ms: float
    sparse_latency_ms: float
    total_latency_ms: float
    hits: list[HybridSearchHit]


@dataclass(frozen=True, slots=True)
class AnalogCaseStudyHit:
    """Hydrated approved Practice Vault precedent paired with cosine similarity score."""

    case_study: CaseStudy
    cosine_similarity: float


def _validate_domain_filter(domain: str | None) -> str | None:
    norm_domain = domain.strip().lower() if domain and domain.strip() else None
    if norm_domain is not None and norm_domain not in ASTRO_DOMAINS:
        raise ValidationDomainError(
            f"Unsupported astrological domain filter: {norm_domain!r}.",
            code="INVALID_DOMAIN_FILTER",
        )
    return norm_domain


def format_rule_for_embedding(
    *,
    system: str,
    domain: str,
    title: str,
    condition_json: dict[str, Any],
    effect_text: str,
    source_book: str,
    source_reference: str = "",
) -> str:
    """Build deterministic canonical embedding representation for an ``AstrologicalRule``."""
    meta = extract_structured_rule_metadata(condition_json)
    sub_system = meta["sub_system"] or system
    topic_tags = meta["topic_tags"]
    triggers = meta["triggers"] or condition_json
    cancellations = meta["cancellations"]
    conflict_notes = meta["conflict_notes"]
    remedy = meta["remedy_or_guidance"]

    compact_cond = json.dumps(triggers, sort_keys=True, separators=(",", ":"))
    source_label = (
        f"{source_book} ({source_reference})" if source_reference.strip() else source_book
    )
    parts = [
        f"[{system} | {sub_system} | {domain}] {title}.",
    ]
    if topic_tags:
        parts.append(f"Tags: {', '.join(topic_tags)}.")
    parts.append(f"Condition: {compact_cond}.")
    parts.append(f"Effect: {effect_text}.")
    if cancellations:
        parts.append(f"Cancellations: {' '.join(cancellations)}.")
    if conflict_notes:
        parts.append(f"Conflict Notes: {conflict_notes}.")
    guidance_text = str(remedy.get("guidance") or "").strip() if isinstance(remedy, dict) else ""
    if guidance_text:
        parts.append(f"Guidance: {guidance_text}.")
    parts.append(f"Source: {source_label}.")
    return " ".join(parts)


def compute_rrf_scores(
    dense_ids: Sequence[UUID],
    sparse_ids: Sequence[UUID],
    *,
    k: int = 60,
    dense_similarities: Mapping[UUID, float] | None = None,
    sparse_bm25_scores: Mapping[UUID, float] | None = None,
) -> list[RrfScoreEntry]:
    """Fuse dense vector and sparse lexical ranked lists via Reciprocal Rank Fusion (``k=60``)."""
    if k < 1:
        raise ValueError("RRF constant 'k' must be >= 1.")

    dense_rank_map: dict[UUID, int] = {
        rule_id: idx for idx, rule_id in enumerate(dense_ids, start=1)
    }
    sparse_rank_map: dict[UUID, int] = {
        rule_id: idx for idx, rule_id in enumerate(sparse_ids, start=1)
    }
    all_ids = set(dense_rank_map) | set(sparse_rank_map)

    scored: list[RrfScoreEntry] = []
    for rule_id in all_ids:
        d_rank = dense_rank_map.get(rule_id)
        s_rank = sparse_rank_map.get(rule_id)
        score = 0.0
        if d_rank is not None:
            score += 1.0 / (k + d_rank)
        if s_rank is not None:
            score += 1.0 / (k + s_rank)

        scored.append(
            RrfScoreEntry(
                rule_id=rule_id,
                rrf_score=score,
                dense_rank=d_rank,
                sparse_rank=s_rank,
                dense_similarity=(dense_similarities or {}).get(rule_id),
                sparse_bm25_score=(sparse_bm25_scores or {}).get(rule_id),
            )
        )

    scored.sort(
        key=lambda item: (
            -item.rrf_score,
            min(
                item.dense_rank if item.dense_rank is not None else 10**9,
                item.sparse_rank if item.sparse_rank is not None else 10**9,
            ),
            str(item.rule_id),
        )
    )
    return scored


class HybridRAGService:
    """Orchestrates dense pgvector HNSW + PostgreSQL TSVECTOR retrieval with RRF fusion."""

    def __init__(self, *, embedding_provider: EmbeddingProvider) -> None:
        self._embedding_provider = embedding_provider
        self._query_vector_cache: dict[tuple[str, str], list[float]] = {}

    async def _embed_query_cached(self, cleaned_query: str) -> tuple[list[float], float]:
        cache_key = (self._embedding_provider.model_name, cleaned_query)
        cached = self._query_vector_cache.get(cache_key)
        if cached is not None:
            return cached, 0.0
        t0 = time.perf_counter()
        vector = await self._embedding_provider.embed_text(
            cleaned_query,
            task_type="RETRIEVAL_QUERY",
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if len(self._query_vector_cache) >= 32:
            self._query_vector_cache.clear()
        self._query_vector_cache[cache_key] = vector
        return vector, elapsed_ms

    async def search_rules(
        self,
        session: AsyncSession,
        *,
        query: str,
        system: str | None = None,
        domain: str | None = None,
        limit: int = 10,
        candidate_limit: int = 30,
        rrf_k: int = 60,
        signal_tokens: Sequence[str] | None = None,
    ) -> HybridSearchOutput:
        """Search approved rules via dense HNSW cosine + sparse TSVECTOR legs fused with RRF."""
        cleaned_query = query.strip()
        if not cleaned_query:
            raise ValidationDomainError(
                "Search query cannot be blank.",
                code="EMPTY_RAG_QUERY",
            )

        norm_system = system.strip().lower() if system and system.strip() else None
        if norm_system is not None and norm_system not in ASTRO_SYSTEMS:
            raise ValidationDomainError(
                f"Unsupported astrological system filter: {norm_system!r}.",
                code="INVALID_SYSTEM_FILTER",
            )

        norm_domain = _validate_domain_filter(domain)

        t0 = time.perf_counter()
        query_vector, t_embed = await self._embed_query_cached(cleaned_query)

        repo = AstrologicalRuleRepository(session)
        bounded_candidates = max(limit, candidate_limit)

        # Sequential DB queries avoid sharing one SQLAlchemy AsyncSession across concurrent tasks.
        t_d0 = time.perf_counter()
        dense_candidates = await repo.fetch_dense_candidates(
            query_embedding=query_vector,
            top_k=bounded_candidates,
            system=norm_system,
            domain=norm_domain,
        )
        t_dense = (time.perf_counter() - t_d0) * 1000.0

        t_s0 = time.perf_counter()
        sparse_candidates = await repo.fetch_sparse_candidates(
            query_text=cleaned_query,
            top_k=bounded_candidates,
            system=norm_system,
            domain=norm_domain,
        )
        t_sparse = (time.perf_counter() - t_s0) * 1000.0

        fused = compute_rrf_scores(
            [item.rule_id for item in dense_candidates],
            [item.rule_id for item in sparse_candidates],
            k=rrf_k,
            dense_similarities={item.rule_id: item.cosine_similarity for item in dense_candidates},
            sparse_bm25_scores={item.rule_id: item.bm25_score for item in sparse_candidates},
        )
        hydrate_count = max(limit * 2, limit) if signal_tokens else limit
        top_entries = fused[:hydrate_count]

        rules_by_id = await repo.get_many_by_ids([entry.rule_id for entry in top_entries])
        hits: list[HybridSearchHit] = []
        for entry in top_entries:
            rule = rules_by_id.get(entry.rule_id)
            if rule is None:
                continue
            boost = (
                compute_rule_metadata_boost(
                    condition_json=rule.condition_json,
                    system=rule.system,
                    domain=rule.domain,
                    signal_tokens=signal_tokens,
                )
                if signal_tokens
                else 0.0
            )
            hits.append(
                HybridSearchHit(
                    rule=rule,
                    rrf_score=round(entry.rrf_score + boost, 6),
                    dense_rank=entry.dense_rank,
                    sparse_rank=entry.sparse_rank,
                    dense_similarity=entry.dense_similarity,
                    sparse_bm25_score=entry.sparse_bm25_score,
                )
            )
        if signal_tokens:
            hits.sort(key=lambda h: (-h.rrf_score, str(h.rule.id)))
        hits = hits[:limit]

        total_ms = (time.perf_counter() - t0) * 1000.0
        return HybridSearchOutput(
            query=cleaned_query,
            system_filter=norm_system,
            domain_filter=norm_domain,
            rrf_k=rrf_k,
            embedding_model=self._embedding_provider.model_name,
            dense_candidate_count=len(dense_candidates),
            sparse_candidate_count=len(sparse_candidates),
            embed_latency_ms=round(t_embed, 2),
            dense_latency_ms=round(t_dense, 2),
            sparse_latency_ms=round(t_sparse, 2),
            total_latency_ms=round(total_ms, 2),
            hits=hits,
        )

    async def search_analog_case_studies(
        self,
        session: AsyncSession,
        *,
        query: str,
        domain: str | None = None,
        limit: int = 2,
        min_similarity: float = 0.35,
    ) -> list[AnalogCaseStudyHit]:
        """Search approved indexed Practice Vault precedents reusing cached query embeddings."""
        cleaned_query = query.strip()
        if not cleaned_query:
            raise ValidationDomainError(
                "Search query cannot be blank.",
                code="EMPTY_RAG_QUERY",
            )

        norm_domain = _validate_domain_filter(domain)
        bounded_limit = max(1, min(limit, 10))
        candidate_limit = max(bounded_limit * 3, 6)

        query_vector, _ = await self._embed_query_cached(cleaned_query)
        repo = CaseStudyRepository(session)

        filtered: list[AnalogCaseStudyHit] = []
        if norm_domain is not None:
            domain_candidates = await repo.search_similar_approved(
                query_embedding=query_vector,
                domain=norm_domain,
                limit=candidate_limit,
            )
            filtered = [
                AnalogCaseStudyHit(
                    case_study=cand.case_study,
                    cosine_similarity=cand.cosine_similarity,
                )
                for cand in domain_candidates
                if cand.cosine_similarity >= min_similarity
            ]

        if not filtered:
            broad_candidates = await repo.search_similar_approved(
                query_embedding=query_vector,
                domain=None,
                limit=candidate_limit,
            )
            filtered = [
                AnalogCaseStudyHit(
                    case_study=cand.case_study,
                    cosine_similarity=cand.cosine_similarity,
                )
                for cand in broad_candidates
                if cand.cosine_similarity >= min_similarity
            ]

        filtered.sort(
            key=lambda item: (-item.cosine_similarity, str(item.case_study.id)),
        )
        return filtered[:bounded_limit]
