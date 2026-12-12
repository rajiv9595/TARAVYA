"""Align ai_case_studies.outcome_notes with the ORM server default.

Revision ID: 0008_outcome_default
Revises: 0007_ai_phase3_practice_vault
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_outcome_default"
down_revision: str | Sequence[str] | None = "0007_ai_phase3_practice_vault"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "ai_case_studies",
        "outcome_notes",
        existing_type=sa.Text(),
        server_default=sa.text("''"),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "ai_case_studies",
        "outcome_notes",
        existing_type=sa.Text(),
        server_default=None,
        existing_nullable=False,
    )
