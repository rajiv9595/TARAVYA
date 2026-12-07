"""Initial reversible Alembic baseline for TARAVYA Backend.

Revision ID: 0001_initial_baseline
Revises:
Create Date: 2026-12-07 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "0001_initial_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Establish initial Alembic baseline revision (business tables added in Milestone 2)."""


def downgrade() -> None:
    """Revert initial Alembic baseline revision."""
