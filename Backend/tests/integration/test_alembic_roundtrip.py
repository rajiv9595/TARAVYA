"""Alembic upgrade/downgrade roundtrip integration tests against PostgreSQL 16."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from src.core.config import Settings

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _make_alembic_config(database_url: str, stdout: io.StringIO) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"), stdout=stdout)
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


@pytest.mark.integration
def test_alembic_upgrade_downgrade_roundtrip(integration_settings: Settings) -> None:
    """Verify Alembic upgrade head -> downgrade base -> upgrade head -> check."""
    db_url = integration_settings.database_url

    out_up1 = io.StringIO()
    command.upgrade(_make_alembic_config(db_url, out_up1), "head")

    out_cur1 = io.StringIO()
    command.current(_make_alembic_config(db_url, out_cur1))
    assert "0009_public_api_lockdown (head)" in out_cur1.getvalue()

    out_down = io.StringIO()
    command.downgrade(_make_alembic_config(db_url, out_down), "base")

    out_cur_base = io.StringIO()
    command.current(_make_alembic_config(db_url, out_cur_base))
    assert "0001_initial_baseline" not in out_cur_base.getvalue()
    assert "0002_milestone3_core_tables" not in out_cur_base.getvalue()
    assert "0003_milestone4_jobs_webhooks" not in out_cur_base.getvalue()
    assert "0005_ai_phase1_rag_vector_store" not in out_cur_base.getvalue()
    assert "0006_ai_phase2_chat_sessions" not in out_cur_base.getvalue()
    assert "0007_ai_phase3_practice_vault" not in out_cur_base.getvalue()
    assert "0008_outcome_default" not in out_cur_base.getvalue()
    assert "0009_public_api_lockdown" not in out_cur_base.getvalue()

    out_up2 = io.StringIO()
    command.upgrade(_make_alembic_config(db_url, out_up2), "head")

    out_chk = io.StringIO()
    command.check(_make_alembic_config(db_url, out_chk))
