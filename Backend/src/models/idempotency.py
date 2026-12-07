"""Idempotency ledger ORM model (`idempotency_keys`)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base


class IdempotencyKey(Base):
    """Tracks retryable mutating requests by `(idempotency_key, endpoint, actor_scope)`."""

    __tablename__ = "idempotency_keys"

    idempotency_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    endpoint: Mapped[str] = mapped_column(String(128), primary_key=True)
    actor_scope: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default="anon",
        server_default=text("'anon'"),
    )
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    response_status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    response_body: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('in_progress', 'completed', 'failed')",
            name="status_valid",
        ),
        Index(
            "ix_idempotency_keys_key_endpoint_hash",
            "idempotency_key",
            "endpoint",
            "actor_scope",
            "request_hash",
        ),
        Index("ix_idempotency_keys_expires_at", "expires_at"),
    )
