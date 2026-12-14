"""Crisis prechecks bypass model routing even when a model is unavailable."""

from __future__ import annotations

from typing import cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from src.ai_council.nodes import make_council_nodes
from src.integrations.gemini_client import LLMProvider
from src.services.rag_service import HybridRAGService


@pytest.mark.unit
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "message",
    [
        "I want to kill myself tonight.",
        "What is my Moon sign? I want to die.",
    ],
)
async def test_prechecked_crisis_never_calls_llm(message: str) -> None:
    # If a code regression invokes the model or RAG, these deliberately
    # unusable dependencies make the test fail without network access.
    nodes = make_council_nodes(
        session=cast(AsyncSession, object()),
        llm_provider=cast(LLMProvider, object()),
        rag_service=cast(HybridRAGService, object()),
    )
    result = await nodes["node_emotion_intent_router"](
        {
            "user_message": message,
            "fact_pack": {"parashari": {"moon_rashi": "Sagittarius"}},
            "followup_domain": "career",
        }
    )
    assert result["safety_bypass"] is True
    assert result["emotion_state"] == "severe_distress"
    assert result["domain"] == "general"
    assert result["active_systems"] == []
    assert result["verification_report"]["safety_bypass"] is True
    assert "14416" in result["final_response"]
