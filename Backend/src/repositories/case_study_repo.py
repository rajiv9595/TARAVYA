"""Async PostgreSQL repository for ``ai_case_studies`` (AI Phase 3 Practice Vault)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import raiseload

from src.models.ai_knowledge import CaseStudy


@dataclass(frozen=True, slots=True)
class SimilarCaseStudyCandidate:
    """Single HNSW vector retrieval hit from approved Practice Vault cases."""

    case_study: CaseStudy
    cosine_distance: float
    cosine_similarity: float


class CaseStudyRepository:
    """Async repository managing anonymized Practice Vault case studies and DPO pairs."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, case_study_id: UUID) -> CaseStudy | None:
        """Fetch a ``CaseStudy`` by UUID."""
        stmt = select(CaseStudy).where(CaseStudy.id == case_study_id).options(raiseload("*"))
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_case_code(self, case_code: str) -> CaseStudy | None:
        """Fetch a ``CaseStudy`` by unique ``case_code``."""
        stmt = select(CaseStudy).where(CaseStudy.case_code == case_code).options(raiseload("*"))
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_source_message_id(self, source_message_id: UUID) -> CaseStudy | None:
        """Fetch an already-captured ``CaseStudy`` linked to ``source_message_id``."""
        stmt = (
            select(CaseStudy)
            .where(CaseStudy.source_message_id == source_message_id)
            .options(raiseload("*"))
        )
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def create(
        self,
        *,
        case_code: str,
        title: str,
        system: str,
        domain: str,
        chart_summary_text: str,
        question_text: str = "",
        ai_draft_text: str = "",
        expert_correction_text: str = "",
        outcome_notes: str = "",
        rating: int | None = None,
        signatures_json: dict[str, Any] | None = None,
        source_reference: str = "",
        status: str = "draft",
        embedding: list[float] | None = None,
        embedding_model: str | None = None,
        source_session_id: UUID | None = None,
        source_message_id: UUID | None = None,
        approved_by_user_id: UUID | None = None,
        approved_at: datetime | None = None,
    ) -> CaseStudy:
        """Insert a new anonymized ``CaseStudy`` row."""
        now = datetime.now(UTC)
        row = CaseStudy(
            id=uuid4(),
            case_code=case_code[:96],
            title=title[:240],
            system=system,
            domain=domain,
            chart_summary_text=chart_summary_text,
            question_text=question_text,
            ai_draft_text=ai_draft_text,
            expert_correction_text=expert_correction_text,
            outcome_notes=outcome_notes,
            rating=rating,
            signatures_json=signatures_json or {},
            source_reference=source_reference[:180],
            status=status,
            embedding=embedding,
            embedding_model=embedding_model,
            source_session_id=source_session_id,
            source_message_id=source_message_id,
            approved_by_user_id=approved_by_user_id,
            approved_at=approved_at,
            created_at=now,
            updated_at=now,
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def save(self, row: CaseStudy) -> CaseStudy:
        """Flush in-memory updates on a tracked ``CaseStudy`` instance."""
        row.updated_at = datetime.now(UTC)
        await self._session.flush()
        return row

    async def list_case_studies(
        self,
        *,
        status: str | None = None,
        system: str | None = None,
        domain: str | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> tuple[list[CaseStudy], int]:
        """Return paginated case studies filtered by status, system, or domain."""
        filters: list[Any] = []
        if status:
            filters.append(CaseStudy.status == status)
        if system:
            filters.append(CaseStudy.system == system)
        if domain:
            filters.append(CaseStudy.domain == domain)

        count_stmt = select(func.count(CaseStudy.id))
        list_stmt = (
            select(CaseStudy)
            .options(raiseload("*"))
            .order_by(CaseStudy.updated_at.desc(), CaseStudy.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        for cond in filters:
            count_stmt = count_stmt.where(cond)
            list_stmt = list_stmt.where(cond)

        total = int((await self._session.execute(count_stmt)).scalar_one())
        rows = list((await self._session.execute(list_stmt)).scalars().all())
        return rows, total

    async def list_for_dpo_export(
        self,
        *,
        status: str = "approved",
        domain: str | None = None,
    ) -> list[CaseStudy]:
        """Fetch curated case studies containing non-empty ``expert_correction_text``."""
        stmt = (
            select(CaseStudy)
            .where(
                CaseStudy.status == status,
                func.length(func.btrim(CaseStudy.expert_correction_text)) > 0,
            )
            .options(raiseload("*"))
            .order_by(CaseStudy.created_at.asc(), CaseStudy.id.asc())
        )
        if domain:
            stmt = stmt.where(CaseStudy.domain == domain)
        res = await self._session.execute(stmt)
        return list(res.scalars().all())

    async def count_status_breakdown(self) -> dict[str, int]:
        """Return counts grouped by Practice Vault status, indexed vectors, and DPO-ready pairs."""
        stmt = select(CaseStudy.status, func.count(CaseStudy.id)).group_by(CaseStudy.status)
        rows = (await self._session.execute(stmt)).all()
        counts = {
            "draft": 0,
            "approved": 0,
            "archived": 0,
            "total": 0,
            "indexed_approved": 0,
            "dpo_ready": 0,
        }
        for row_status, cnt in rows:
            val = int(cnt)
            counts[str(row_status)] = val
            counts["total"] += val

        indexed_stmt = select(func.count(CaseStudy.id)).where(
            CaseStudy.status == "approved",
            CaseStudy.embedding.is_not(None),
        )
        counts["indexed_approved"] = int((await self._session.execute(indexed_stmt)).scalar_one())

        dpo_stmt = select(func.count(CaseStudy.id)).where(
            CaseStudy.status == "approved",
            func.length(func.btrim(CaseStudy.expert_correction_text)) > 0,
        )
        counts["dpo_ready"] = int((await self._session.execute(dpo_stmt)).scalar_one())
        return counts

    async def search_similar_approved(
        self,
        *,
        query_embedding: list[float],
        domain: str | None = None,
        limit: int = 3,
    ) -> list[SimilarCaseStudyCandidate]:
        """Run cosine HNSW similarity search strictly across approved indexed Practice Vault cases."""
        if hasattr(self._session, "begin_nested"):
            try:
                async with self._session.begin_nested():
                    await self._session.execute(
                        text("SET LOCAL hnsw.iterative_scan = relaxed_order")
                    )
            except SQLAlchemyError:
                pass

        distance_expr = CaseStudy.embedding.cosine_distance(query_embedding).label(
            "cosine_distance"
        )
        stmt = (
            select(CaseStudy, distance_expr)
            .where(
                CaseStudy.status == "approved",
                CaseStudy.embedding.is_not(None),
                func.length(func.btrim(CaseStudy.expert_correction_text)) > 0,
            )
            .options(raiseload("*"))
            .order_by(distance_expr.asc())
            .limit(max(1, limit))
        )
        if domain:
            stmt = stmt.where(CaseStudy.domain == domain)

        rows = (await self._session.execute(stmt)).all()
        candidates: list[SimilarCaseStudyCandidate] = []
        for row in rows:
            case_study = row[0]
            dist = float(row[1])
            sim = max(0.0, min(1.0, 1.0 - dist))
            candidates.append(
                SimilarCaseStudyCandidate(
                    case_study=case_study,
                    cosine_distance=dist,
                    cosine_similarity=sim,
                )
            )
        return candidates
