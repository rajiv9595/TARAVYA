"""Regression cases independently reproduced during the production audit."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import uuid4

import jwt
import pytest
from src.ai_council.graph import NeuroSymbolicCouncilService
from src.ai_council.verifier import verify_and_repair_response
from src.api.dependencies import is_developer_user
from src.api.rate_limit import _enforce_tier
from src.core.config import Settings
from src.core.exceptions import ExternalServiceError
from src.models.user import User
from src.repositories.ai_chat_repo import AiChatRepository
from src.services.auth_service import decode_access_token
from starlette.requests import Request


def settings() -> Settings:
    return Settings(
        _env_file=None,
        env="test",
        database_url="postgresql+asyncpg://audit:audit@localhost/audit",
        redis_url="redis://localhost:6379/15",
        jwt_secret_key="audit-test-only-secret-at-least-32-characters",
        dev_emails=["curator@example.invalid"],
    )


def test_registration_email_cannot_grant_privileges() -> None:
    user = User(email="curator@example.invalid", role="user", is_active=True)
    assert not is_developer_user(user, settings())


def test_explicit_developer_role_has_valid_access_token() -> None:
    config = settings()
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "role": "developer",
            "type": "access",
            "jti": str(uuid4()),
            "iat": now,
            "exp": now + timedelta(minutes=5),
            "iss": "taravya-api",
        },
        config.jwt_secret_key,
        algorithm="HS256",
    )
    assert decode_access_token(token, config).role == "developer"


@pytest.mark.parametrize(
    "draft", ["Natal Moon is Leo.", "Moon is in Leo.", "In your D1 chart, Moon is in Aries."]
)
def test_bad_placement_never_survives_repair(draft: str) -> None:
    facts = {"parashari": {"moon_rashi": "Cancer", "lagna_rashi": "Taurus"}}
    result = verify_and_repair_response(draft, facts, apply_repair=True)
    assert draft not in result.verified_text
    assert result.violations
    assert not result.passed


def test_fabricated_source_and_promised_event_are_rejected() -> None:
    result = verify_and_repair_response(
        "Your promotion will occur on 2027-05-30 [kb_invented_rule].", {}, apply_repair=True
    )
    assert not result.passed
    assert "kb_invented_rule" not in result.verified_text
    assert "UNSUPPORTED_EVENT_CERTAINTY" in result.violations


def test_arudha_is_checked_against_jaimini_not_natal_lagna() -> None:
    facts = {"parashari": {"lagna_rashi": "Taurus"}, "jaimini": {"arudha_lagna_rashi": "Capricorn"}}
    assert verify_and_repair_response("Arudha Lagna in Capricorn.", facts).passed
    assert not verify_and_repair_response("Arudha Lagna in Taurus.", facts).passed
    assert not verify_and_repair_response("Natal Lagna is Capricorn.", facts).passed


@pytest.mark.asyncio
async def test_latest_messages_are_returned_chronologically() -> None:
    class Session:
        async def execute(self, statement: Any) -> Any:
            from sqlalchemy.dialects import postgresql

            dialect = postgresql.dialect()  # type: ignore[no-untyped-call]
            sql = str(statement.compile(dialect=dialect))
            assert "created_at DESC" in sql
            assert "id DESC" in sql
            assert statement.compile().params["param_1"] == 10
            return self

        def scalars(self) -> Any:
            return self

        def all(self) -> list[int]:
            return list(range(100, 90, -1))

    rows = await AiChatRepository(Session()).list_messages(  # type: ignore[arg-type]
        chat_session_id=uuid4(), limit=10
    )
    assert cast(list[int], rows) == list(range(91, 101))


@pytest.mark.asyncio
@pytest.mark.parametrize("tier", ["auth", "write"])
async def test_production_protection_outage_denies_expensive_requests(tier: str) -> None:
    from fastapi import FastAPI

    config = settings().model_copy(update={"env": "production"})
    request = Request({"type": "http", "app": FastAPI()})
    with pytest.raises(ExternalServiceError) as exc:
        await _enforce_tier(request, settings=config, tier=tier, subject="test", limit=10)
    assert exc.value.status_code == 503


@pytest.mark.asyncio
async def test_consultation_deadline_cancels_provider_work(monkeypatch: pytest.MonkeyPatch) -> None:
    cancelled = False

    class Graph:
        async def ainvoke(self, state: Any) -> Any:
            nonlocal cancelled
            try:
                await asyncio.Event().wait()
            finally:
                cancelled = True

    monkeypatch.setattr("src.ai_council.graph.build_council_graph", lambda **kwargs: Graph())
    council = NeuroSymbolicCouncilService(
        session=cast(Any, None),
        llm_provider=cast(Any, None),
        rag_service=cast(Any, None),
        total_timeout_seconds=0.01,
    )
    with pytest.raises(ExternalServiceError) as exc:
        await council.consult(
            profile_id=uuid4(), session_id=uuid4(), user_message="test", fact_pack={}
        )
    assert exc.value.code == "CONSULTATION_TIMEOUT"
    assert cancelled
