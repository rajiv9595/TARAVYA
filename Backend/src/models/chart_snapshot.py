"""Versioned chart output ORM model (`chart_snapshots`)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.database import Base

if TYPE_CHECKING:
    from src.models.birth_profile import BirthProfile


class ChartSnapshot(Base):
    """Versioned deterministic calculation output keyed to an immutable BirthProfile."""

    __tablename__ = "chart_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    birth_profile_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("birth_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    chart_type: Mapped[str] = mapped_column(String(32), nullable=False)
    engine_version: Mapped[str] = mapped_column(String(32), nullable=False)
    ayanamsa: Mapped[str] = mapped_column(String(32), nullable=False)
    house_system: Mapped[str] = mapped_column(String(32), nullable=False)
    node_type: Mapped[str] = mapped_column(String(16), nullable=False)
    rule_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )

    birth_profile: Mapped[BirthProfile] = relationship(
        "BirthProfile",
        back_populates="chart_snapshots",
        lazy="raise",
    )

    __table_args__ = (
        UniqueConstraint(
            "birth_profile_id",
            "chart_type",
            "engine_version",
            "ayanamsa",
            "house_system",
            "node_type",
            "rule_fingerprint",
            name="uq_chart_snapshots_version_key",
        ),
        CheckConstraint(
            "chart_type IN ('vedic', 'kp', 'jaimini', 'western', 'numerology', 'panchang')",
            name="chart_type_valid",
        ),
        Index("ix_chart_snapshots_birth_profile_id", "birth_profile_id"),
    )
