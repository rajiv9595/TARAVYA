"""Async PostgreSQL repository for ``ai_chat_sessions`` and ``ai_chat_messages``."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import raiseload

from src.models.ai_chat import AiChatMessage, AiChatSession


class AiChatRepository:
    """Owner-scoped repository managing consultation sessions & verified messages."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_session(
        self,
        *,
        user_id: UUID,
        profile_id: UUID,
        title: str,
    ) -> AiChatSession:
        """Persist a new profile-bound consultation session."""
        now = datetime.now(UTC)
        chat_session = AiChatSession(
            id=uuid4(),
            user_id=user_id,
            profile_id=profile_id,
            title=title[:160],
            created_at=now,
            updated_at=now,
        )
        self._session.add(chat_session)
        await self._session.flush()
        return chat_session

    async def get_session_by_id(
        self,
        session_id: UUID,
        *,
        owner_user_id: UUID,
    ) -> AiChatSession | None:
        """Fetch an ``AiChatSession`` enforcing strict owner IDOR isolation."""
        stmt = (
            select(AiChatSession)
            .where(
                AiChatSession.id == session_id,
                AiChatSession.user_id == owner_user_id,
            )
            .options(raiseload("*"))
        )
        res = await self._session.execute(stmt)
        return res.scalar_one_or_none()

    async def list_sessions(
        self,
        *,
        owner_user_id: UUID,
        profile_id: UUID | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> tuple[list[AiChatSession], int]:
        """List owner-scoped sessions newest-first with optional BirthProfile filter."""
        count_stmt = select(func.count(AiChatSession.id)).where(
            AiChatSession.user_id == owner_user_id
        )
        list_stmt = (
            select(AiChatSession)
            .where(AiChatSession.user_id == owner_user_id)
            .options(raiseload("*"))
            .order_by(desc(AiChatSession.updated_at), desc(AiChatSession.created_at))
            .limit(limit)
            .offset(offset)
        )
        if profile_id is not None:
            count_stmt = count_stmt.where(AiChatSession.profile_id == profile_id)
            list_stmt = list_stmt.where(AiChatSession.profile_id == profile_id)

        total = int((await self._session.execute(count_stmt)).scalar_one())
        rows = list((await self._session.execute(list_stmt)).scalars().all())
        return rows, total

    async def list_messages(
        self,
        *,
        chat_session_id: UUID,
        limit: int = 100,
    ) -> list[AiChatMessage]:
        """Return the newest bounded window, arranged chronologically for prompts and UI."""
        stmt = (
            select(AiChatMessage)
            .where(AiChatMessage.session_id == chat_session_id)
            .options(raiseload("*"))
            .order_by(AiChatMessage.created_at.desc(), AiChatMessage.id.desc())
            .limit(limit)
        )
        res = await self._session.execute(stmt)
        return list(reversed(res.scalars().all()))

    async def append_message(
        self,
        *,
        chat_session_id: UUID,
        role: str,
        content: str,
        emotion_state: str | None = None,
        domain: str | None = None,
        convergence_score: float | None = None,
        active_systems_json: list[dict[str, Any]] | None = None,
        cited_rules_json: list[dict[str, Any]] | None = None,
        verification_report_json: dict[str, Any] | None = None,
        safety_bypass: bool = False,
    ) -> AiChatMessage:
        """Append a message and bump parent session ``updated_at``."""
        now = datetime.now(UTC)
        msg = AiChatMessage(
            id=uuid4(),
            session_id=chat_session_id,
            role=role,
            content=content,
            emotion_state=emotion_state,
            domain=domain,
            convergence_score=convergence_score,
            active_systems_json=active_systems_json or [],
            cited_rules_json=cited_rules_json or [],
            verification_report_json=verification_report_json or {},
            safety_bypass=safety_bypass,
            created_at=now,
        )
        self._session.add(msg)
        await self._session.execute(
            update(AiChatSession).where(AiChatSession.id == chat_session_id).values(updated_at=now)
        )
        await self._session.flush()
        return msg
