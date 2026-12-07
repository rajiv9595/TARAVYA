"""Immutable birth input ORM model (`birth_profiles`)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time
from typing import TYPE_CHECKING, Any, Final

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Index,
    String,
    Time,
    event,
    func,
)
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.database import Base
from src.core.exceptions import ImmutableRecordError

if TYPE_CHECKING:
    from src.models.chart_snapshot import ChartSnapshot
    from src.models.user import User

IMMUTABLE_BIRTH_FIELDS: Final[frozenset[str]] = frozenset(
    {
        "birth_date",
        "birth_time",
        "latitude",
        "longitude",
        "iana_timezone",
        "dst_ambiguity_policy",
    }
)


class BirthProfile(Base):
    """Immutable raw birth event coordinates and timezone metadata."""

    __tablename__ = "birth_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    birth_date: Mapped[date] = mapped_column(Date, nullable=False)
    birth_time: Mapped[time] = mapped_column(Time, nullable=False)
    latitude: Mapped[float] = mapped_column(Double, nullable=False)
    longitude: Mapped[float] = mapped_column(Double, nullable=False)
    iana_timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    dst_ambiguity_policy: Mapped[str] = mapped_column(String(16), nullable=False)
    place_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )

    user: Mapped[User | None] = relationship(
        "User",
        back_populates="birth_profiles",
        lazy="raise",
    )
    chart_snapshots: Mapped[list[ChartSnapshot]] = relationship(
        "ChartSnapshot",
        back_populates="birth_profile",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="raise",
    )

    __table_args__ = (
        CheckConstraint("latitude >= -90.0 AND latitude <= 90.0", name="latitude_bounds"),
        CheckConstraint("longitude >= -180.0 AND longitude <= 180.0", name="longitude_bounds"),
        CheckConstraint(
            "dst_ambiguity_policy IN ('raise', 'earlier', 'later')",
            name="dst_policy",
        ),
        Index("ix_birth_profiles_user_created", "user_id", created_at.desc(), "id"),
        Index("ix_birth_profiles_created_id", created_at.desc(), "id"),
    )


@event.listens_for(BirthProfile, "before_update")
def _prevent_birth_profile_input_mutation(
    _mapper: Any,
    _connection: Any,
    target: BirthProfile,
) -> None:
    """Enforce runtime immutability of astronomical birth input columns."""
    state = sa_inspect(target)
    for field in IMMUTABLE_BIRTH_FIELDS:
        if state.attrs[field].history.has_changes():
            raise ImmutableRecordError(
                f"BirthProfile astronomical field '{field}' is immutable once created.",
                code="BIRTH_PROFILE_IMMUTABLE",
                details={"profile_id": str(target.id), "field": field},
            )
