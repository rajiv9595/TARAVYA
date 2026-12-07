"""Async repository for versioned ``chart_snapshots`` with concurrency-safe upserts."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import raiseload

from src.models.chart_snapshot import ChartSnapshot


class ChartSnapshotRepository:
    """Async repository guaranteeing race-free snapshot persistence."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_version_key(
        self,
        *,
        birth_profile_id: UUID,
        chart_type: str,
        engine_version: str,
        ayanamsa: str,
        house_system: str,
        node_type: str,
        rule_fingerprint: str,
    ) -> ChartSnapshot | None:
        """Fetch an exact version-keyed chart snapshot without lazy loading."""
        stmt = (
            select(ChartSnapshot)
            .where(
                ChartSnapshot.birth_profile_id == birth_profile_id,
                ChartSnapshot.chart_type == chart_type,
                ChartSnapshot.engine_version == engine_version,
                ChartSnapshot.ayanamsa == ayanamsa,
                ChartSnapshot.house_system == house_system,
                ChartSnapshot.node_type == node_type,
                ChartSnapshot.rule_fingerprint == rule_fingerprint,
            )
            .options(raiseload("*"))
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_or_create_snapshot(
        self,
        *,
        birth_profile_id: UUID,
        chart_type: str,
        engine_version: str,
        ayanamsa: str,
        house_system: str,
        node_type: str,
        rule_fingerprint: str,
        payload: dict[str, Any],
    ) -> tuple[ChartSnapshot, bool]:
        """Atomically insert a snapshot or retrieve the existing row on concurrent conflict.

        Uses PostgreSQL ``INSERT ... ON CONFLICT DO NOTHING`` followed by a deterministic
        lookup so concurrent computations for the same uncached chart never raise
        ``IntegrityError``.
        """
        stmt = (
            pg_insert(ChartSnapshot)
            .values(
                birth_profile_id=birth_profile_id,
                chart_type=chart_type,
                engine_version=engine_version,
                ayanamsa=ayanamsa,
                house_system=house_system,
                node_type=node_type,
                rule_fingerprint=rule_fingerprint,
                payload=payload,
            )
            .on_conflict_do_nothing(constraint="uq_chart_snapshots_version_key")
            .returning(ChartSnapshot.id)
        )
        res = await self._session.execute(stmt)
        inserted_id = res.scalar_one_or_none()

        if inserted_id is not None:
            row_stmt = (
                select(ChartSnapshot).where(ChartSnapshot.id == inserted_id).options(raiseload("*"))
            )
            row_res = await self._session.execute(row_stmt)
            return row_res.scalar_one(), True

        existing = await self.get_by_version_key(
            birth_profile_id=birth_profile_id,
            chart_type=chart_type,
            engine_version=engine_version,
            ayanamsa=ayanamsa,
            house_system=house_system,
            node_type=node_type,
            rule_fingerprint=rule_fingerprint,
        )
        if existing is None:
            raise RuntimeError("ChartSnapshot conflict occurred, but existing row was not found")
        return existing, False
