"""Async PostgreSQL repositories for ``ai_astrological_rules`` and ``ai_ingestion_jobs``."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import raiseload

from src.models.ai_knowledge import AstrologicalRule, IngestionJob


@dataclass(frozen=True, slots=True)
class DenseRuleCandidate:
    """Single HNSW vector retrieval hit."""

    rule_id: UUID
    cosine_distance: float
    cosine_similarity: float


@dataclass(frozen=True, slots=True)
class SparseRuleCandidate:
    """Single PostgreSQL TSVECTOR + GIN retrieval hit."""

    rule_id: UUID
    bm25_score: float


class AstrologicalRuleRepository:
    """Async repository encapsulating rule CRUD, idempotent upserts, and Hybrid RAG legs."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, rule_id: UUID) -> AstrologicalRule | None:
        """Fetch an ``AstrologicalRule`` by primary UUID."""
        stmt = (
            select(AstrologicalRule).where(AstrologicalRule.id == rule_id).options(raiseload("*"))
        )
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_rule_code(self, rule_code: str) -> AstrologicalRule | None:
        """Fetch an ``AstrologicalRule`` by unique ``rule_code``."""
        stmt = (
            select(AstrologicalRule)
            .where(AstrologicalRule.rule_code == rule_code)
            .options(raiseload("*"))
        )
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_many_by_ids(self, rule_ids: list[UUID]) -> dict[UUID, AstrologicalRule]:
        """Bulk-hydrate rules by UUID map for final RRF ranking presentation."""
        if not rule_ids:
            return {}
        stmt = (
            select(AstrologicalRule)
            .where(AstrologicalRule.id.in_(rule_ids))
            .options(raiseload("*"))
        )
        res = await self._session.execute(stmt)
        rows = res.scalars().all()
        return {row.id: row for row in rows}

    async def create(
        self,
        *,
        rule_code: str,
        system: str,
        domain: str,
        title: str,
        condition_json: dict[str, Any],
        effect_text: str,
        source_book: str,
        source_reference: str = "",
        confidence: float = 0.85,
        status: str = "pending_review",
        ingestion_job_id: UUID | None = None,
        embedding: list[float] | None = None,
        embedding_model: str | None = None,
        approved_by_user_id: UUID | None = None,
        approved_at: datetime | None = None,
    ) -> AstrologicalRule:
        """Insert a new ``AstrologicalRule`` row."""
        rule = AstrologicalRule(
            id=uuid4(),
            rule_code=rule_code,
            system=system,
            domain=domain,
            title=title,
            condition_json=condition_json,
            effect_text=effect_text,
            source_book=source_book,
            source_reference=source_reference,
            confidence=confidence,
            status=status,
            ingestion_job_id=ingestion_job_id,
            embedding=embedding,
            embedding_model=embedding_model,
            approved_by_user_id=approved_by_user_id,
            approved_at=approved_at,
        )
        self._session.add(rule)
        await self._session.flush()
        return rule

    async def upsert_by_rule_code(
        self,
        *,
        rule_code: str,
        system: str,
        domain: str,
        title: str,
        condition_json: dict[str, Any],
        effect_text: str,
        source_book: str,
        source_reference: str,
        confidence: float,
        status: str,
        embedding: list[float] | None,
        embedding_model: str | None,
        approved_at: datetime | None,
    ) -> AstrologicalRule:
        """Idempotently insert or update a canonical rule keyed by ``rule_code``."""
        now = datetime.now(UTC)
        stmt = (
            pg_insert(AstrologicalRule)
            .values(
                id=uuid4(),
                rule_code=rule_code,
                system=system,
                domain=domain,
                title=title,
                condition_json=condition_json,
                effect_text=effect_text,
                source_book=source_book,
                source_reference=source_reference,
                confidence=confidence,
                status=status,
                embedding=embedding,
                embedding_model=embedding_model,
                approved_at=approved_at,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_update(
                index_elements=[AstrologicalRule.rule_code],
                set_={
                    "system": system,
                    "domain": domain,
                    "title": title,
                    "condition_json": condition_json,
                    "effect_text": effect_text,
                    "source_book": source_book,
                    "source_reference": source_reference,
                    "confidence": confidence,
                    "status": status,
                    "embedding": embedding,
                    "embedding_model": embedding_model,
                    "approved_at": approved_at,
                    "updated_at": now,
                },
            )
            .returning(AstrologicalRule)
        )
        res = await self._session.execute(stmt)
        return res.scalar_one()

    async def save(self, rule: AstrologicalRule) -> AstrologicalRule:
        """Flush in-memory updates on a tracked ``AstrologicalRule`` instance."""
        rule.updated_at = datetime.now(UTC)
        await self._session.flush()
        return rule

    def _build_rule_filters(
        self,
        *,
        status: str | None = None,
        system: str | None = None,
        domain: str | None = None,
        search: str | None = None,
    ) -> list[Any]:
        filters: list[Any] = []
        if status:
            filters.append(AstrologicalRule.status == status)
        if system:
            filters.append(AstrologicalRule.system == system)
        if domain:
            filters.append(AstrologicalRule.domain == domain)
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    AstrologicalRule.rule_code.ilike(pattern),
                    AstrologicalRule.title.ilike(pattern),
                    AstrologicalRule.effect_text.ilike(pattern),
                    AstrologicalRule.source_book.ilike(pattern),
                )
            )
        return filters

    async def list_rules(
        self,
        *,
        status: str | None = None,
        system: str | None = None,
        domain: str | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AstrologicalRule], int]:
        """Return paginated rules plus total matching row count."""
        filters = self._build_rule_filters(
            status=status,
            system=system,
            domain=domain,
            search=search,
        )

        count_stmt = select(func.count(AstrologicalRule.id))
        list_stmt = (
            select(AstrologicalRule)
            .options(raiseload("*"))
            .order_by(AstrologicalRule.updated_at.desc(), AstrologicalRule.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        for cond in filters:
            count_stmt = count_stmt.where(cond)
            list_stmt = list_stmt.where(cond)

        total = int((await self._session.execute(count_stmt)).scalar_one())
        rows = list((await self._session.execute(list_stmt)).scalars().all())
        return rows, total

    async def list_rules_for_bulk(
        self,
        *,
        rule_ids: Sequence[UUID] | None = None,
        status: str | None = None,
        system: str | None = None,
        domain: str | None = None,
        search: str | None = None,
        limit: int = 1000,
    ) -> list[AstrologicalRule]:
        """Return matching rules for bulk moderation or deletion (ordered newest first)."""
        stmt = (
            select(AstrologicalRule)
            .options(raiseload("*"))
            .order_by(AstrologicalRule.updated_at.desc(), AstrologicalRule.created_at.desc())
            .limit(limit)
        )
        if rule_ids:
            stmt = stmt.where(AstrologicalRule.id.in_(list(rule_ids)))
        else:
            for cond in self._build_rule_filters(
                status=status,
                system=system,
                domain=domain,
                search=search,
            ):
                stmt = stmt.where(cond)
        return list((await self._session.execute(stmt)).scalars().all())

    async def delete_rules_by_ids(self, rule_ids: Sequence[UUID]) -> int:
        """Delete rules by UUID list and flush within the current transaction."""
        ids = list(rule_ids)
        if not ids:
            return 0
        stmt = delete(AstrologicalRule).where(AstrologicalRule.id.in_(ids))
        res = await self._session.execute(stmt)
        await self._session.flush()
        return int(getattr(res, "rowcount", 0) or 0)

    async def count_status_breakdown(self) -> dict[str, int]:
        """Return counts grouped by moderation status plus indexed approved count."""
        stmt = select(AstrologicalRule.status, func.count(AstrologicalRule.id)).group_by(
            AstrologicalRule.status
        )
        rows = (await self._session.execute(stmt)).all()
        counts = {
            "pending_review": 0,
            "approved": 0,
            "rejected": 0,
            "total": 0,
            "indexed_approved": 0,
        }
        for row_status, cnt in rows:
            val = int(cnt)
            counts[str(row_status)] = val
            counts["total"] += val

        indexed_stmt = select(func.count(AstrologicalRule.id)).where(
            AstrologicalRule.status == "approved",
            AstrologicalRule.embedding.is_not(None),
        )
        counts["indexed_approved"] = int((await self._session.execute(indexed_stmt)).scalar_one())
        return counts

    async def fetch_dense_candidates(
        self,
        *,
        query_embedding: list[float],
        top_k: int,
        system: str | None = None,
        domain: str | None = None,
    ) -> list[DenseRuleCandidate]:
        """Run filtered HNSW cosine similarity search across approved rules."""
        # Guard iterative scan behind a savepoint so older pgvector releases degrade cleanly.
        if hasattr(self._session, "begin_nested"):
            try:
                async with self._session.begin_nested():
                    await self._session.execute(
                        text("SET LOCAL hnsw.iterative_scan = relaxed_order")
                    )
            except SQLAlchemyError:
                pass

        distance_expr = AstrologicalRule.embedding.cosine_distance(query_embedding).label(
            "cosine_distance"
        )
        stmt = (
            select(AstrologicalRule.id, distance_expr)
            .where(
                AstrologicalRule.status == "approved",
                AstrologicalRule.embedding.is_not(None),
            )
            .order_by(distance_expr.asc())
            .limit(top_k)
        )
        if system:
            stmt = stmt.where(AstrologicalRule.system == system)
        if domain:
            stmt = stmt.where(AstrologicalRule.domain == domain)

        rows = (await self._session.execute(stmt)).all()
        candidates: list[DenseRuleCandidate] = []
        for row in rows:
            dist = float(row.cosine_distance)
            sim = max(0.0, min(1.0, 1.0 - dist))
            candidates.append(
                DenseRuleCandidate(
                    rule_id=row.id,
                    cosine_distance=dist,
                    cosine_similarity=sim,
                )
            )
        return candidates

    async def fetch_sparse_candidates(
        self,
        *,
        query_text: str,
        top_k: int,
        system: str | None = None,
        domain: str | None = None,
    ) -> list[SparseRuleCandidate]:
        """Run PostgreSQL weighted TSVECTOR full-text search across approved rules."""
        ts_query = func.websearch_to_tsquery("english", query_text)
        rank_expr = func.ts_rank_cd(AstrologicalRule.search_vector, ts_query).label("bm25_score")
        stmt = (
            select(AstrologicalRule.id, rank_expr)
            .where(
                AstrologicalRule.status == "approved",
                AstrologicalRule.search_vector.op("@@")(ts_query),
            )
            .order_by(rank_expr.desc())
            .limit(top_k)
        )
        if system:
            stmt = stmt.where(AstrologicalRule.system == system)
        if domain:
            stmt = stmt.where(AstrologicalRule.domain == domain)

        rows = (await self._session.execute(stmt)).all()
        return [
            SparseRuleCandidate(
                rule_id=row.id,
                bm25_score=float(row.bm25_score),
            )
            for row in rows
        ]


class IngestionJobRepository:
    """Async repository managing ``ai_ingestion_jobs`` lifecycle & telemetry."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        job_id: UUID | None = None,
        background_job_id: UUID | None = None,
        created_by_user_id: UUID | None = None,
        source_type: str,
        source_title: str,
        source_book: str,
        system: str,
        default_domain: str,
        raw_text: str,
        metadata_json: dict[str, Any] | None = None,
    ) -> IngestionJob:
        """Create a ``queued`` ingestion ledger row."""
        job = IngestionJob(
            id=job_id or uuid4(),
            background_job_id=background_job_id,
            created_by_user_id=created_by_user_id,
            source_type=source_type,
            source_title=source_title,
            source_book=source_book,
            system=system,
            default_domain=default_domain,
            status="queued",
            raw_text=raw_text,
            chunk_count=0,
            extracted_rules_count=0,
            metadata_json=metadata_json or {},
        )
        self._session.add(job)
        await self._session.flush()
        return job

    async def get_by_id(self, ingestion_job_id: UUID) -> IngestionJob | None:
        """Fetch an ``IngestionJob`` by UUID."""
        stmt = (
            select(IngestionJob).where(IngestionJob.id == ingestion_job_id).options(raiseload("*"))
        )
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def list_recent(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[IngestionJob], int]:
        """Return newest ingestion jobs with total row count."""
        total = int((await self._session.execute(select(func.count(IngestionJob.id)))).scalar_one())
        stmt = (
            select(IngestionJob)
            .options(raiseload("*"))
            .order_by(IngestionJob.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = list((await self._session.execute(stmt)).scalars().all())
        return rows, total

    async def mark_running(self, ingestion_job_id: UUID) -> None:
        """Transition ingestion job status to ``running``."""
        await self._session.execute(
            update(IngestionJob)
            .where(IngestionJob.id == ingestion_job_id)
            .values(status="running", updated_at=datetime.now(UTC))
        )

    async def mark_completed(
        self,
        ingestion_job_id: UUID,
        *,
        chunk_count: int,
        extracted_rules_count: int,
        metadata_patch: dict[str, Any] | None = None,
    ) -> None:
        """Transition ingestion job status to ``completed`` with extraction counts."""
        existing = await self.get_by_id(ingestion_job_id)
        merged_meta = dict(existing.metadata_json) if existing else {}
        if metadata_patch:
            merged_meta.update(metadata_patch)
        now = datetime.now(UTC)
        await self._session.execute(
            update(IngestionJob)
            .where(IngestionJob.id == ingestion_job_id)
            .values(
                status="completed",
                chunk_count=chunk_count,
                extracted_rules_count=extracted_rules_count,
                error_message=None,
                metadata_json=merged_meta,
                updated_at=now,
                completed_at=now,
            )
        )

    async def mark_failed(self, ingestion_job_id: UUID, *, error_message: str) -> None:
        """Transition ingestion job status to ``failed`` with sanitized message."""
        now = datetime.now(UTC)
        await self._session.execute(
            update(IngestionJob)
            .where(IngestionJob.id == ingestion_job_id)
            .values(
                status="failed",
                error_message=error_message[:1000],
                updated_at=now,
                completed_at=now,
            )
        )
