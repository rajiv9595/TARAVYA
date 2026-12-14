"""LangGraph compiled Multi-Agent Council runner (`NeuroSymbolicCouncilService`)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any
from uuid import UUID

from langchain_core.runnables import RunnableLambda
from langgraph.graph import END, START, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from src.ai_council.budget import BudgetedLLMProvider, ConsultationLLMBudget
from src.ai_council.conversation_context import resolve_followup_context
from src.ai_council.nodes import make_council_nodes
from src.ai_council.state import AstroDomain, ConvergenceLabel, CouncilState, EmotionTone
from src.core.exceptions import ExternalServiceError
from src.integrations.gemini_client import LLMProvider
from src.integrations.llm_usage import ConsultationProviderUsage, bind_consultation_usage
from src.services.rag_service import HybridRAGService


@dataclass(frozen=True, slots=True)
class CouncilExecutionResult:
    """Structured final output produced by the compiled LangGraph Council."""

    response_text: str
    emotion_state: EmotionTone
    domain: AstroDomain
    safety_bypass: bool
    deep_rethink_mode: bool
    compassionate_remedy_mode: bool
    convergence_score: float
    convergence_label: ConvergenceLabel
    specialist_summaries: list[dict[str, Any]]
    cited_rules: list[dict[str, Any]]
    verification_report: dict[str, Any]
    model_name: str
    cited_case_studies: list[dict[str, Any]] = field(default_factory=list)


def _route_after_node0(state: CouncilState) -> str:
    if state.get("safety_bypass") or state.get("is_greeting") or state.get("is_direct_fact"):
        return "end"
    return "rag"


def _route_after_verifier(state: CouncilState) -> str:
    if state.get("needs_retry"):
        return "retry_judge"
    return "end"


logger = logging.getLogger("taravya.ai.council")


def _timed_node(
    stage: str, node: Callable[[CouncilState], Awaitable[dict[str, Any]]]
) -> Callable[[CouncilState], Awaitable[dict[str, Any]]]:
    """Log stage duration without storing prompts, birth details, or provider secrets."""

    async def measured(state: CouncilState) -> dict[str, Any]:
        start = perf_counter()
        try:
            result: dict[str, Any] = await node(state)
            return result
        finally:
            logger.info(
                "ai_council_stage_duration stage=%s elapsed_ms=%.1f",
                stage,
                (perf_counter() - start) * 1000,
            )

    return measured


def build_council_graph(
    *,
    session: AsyncSession,
    llm_provider: LLMProvider,
    rag_service: HybridRAGService,
    router_llm_provider: LLMProvider | None = None,
) -> Any:
    """Compile the 5-stage TARAVYA LangGraph StateGraph with bounded verifier retry."""
    nodes = make_council_nodes(
        session=session,
        llm_provider=llm_provider,
        rag_service=rag_service,
        router_llm_provider=router_llm_provider,
    )
    graph = StateGraph(CouncilState)
    for stage in (
        "node_emotion_intent_router",
        "node_hybrid_rag",
        "node_specialists_fanout",
        "node_convergence_judge",
        "node_symbolic_verifier",
    ):
        graph.add_node(stage, RunnableLambda(_timed_node(stage, nodes[stage])))

    graph.add_edge(START, "node_emotion_intent_router")
    graph.add_conditional_edges(
        "node_emotion_intent_router",
        _route_after_node0,
        {"end": END, "rag": "node_hybrid_rag"},
    )
    graph.add_edge("node_hybrid_rag", "node_specialists_fanout")
    graph.add_edge("node_specialists_fanout", "node_convergence_judge")
    graph.add_edge("node_convergence_judge", "node_symbolic_verifier")
    graph.add_conditional_edges(
        "node_symbolic_verifier",
        _route_after_verifier,
        {"retry_judge": "node_convergence_judge", "end": END},
    )
    return graph.compile()


class NeuroSymbolicCouncilService:
    """Coordinates Fact-Pack grounded consultation execution through LangGraph."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        llm_provider: LLMProvider,
        rag_service: HybridRAGService,
        router_llm_provider: LLMProvider | None = None,
        total_timeout_seconds: float = 120.0,
        max_logical_llm_calls: int | None = None,
        max_requested_output_tokens: int | None = None,
        max_physical_llm_requests: int | None = None,
    ) -> None:
        self._total_timeout_seconds = total_timeout_seconds
        self._max_physical_llm_requests = max_physical_llm_requests
        self._max_logical_llm_calls = max_logical_llm_calls
        self._max_requested_output_tokens = max_requested_output_tokens
        self._session = session
        self._llm_provider = llm_provider
        self._router_llm_provider = router_llm_provider or llm_provider
        self._rag_service = rag_service

    async def consult(
        self,
        *,
        profile_id: UUID,
        session_id: UUID,
        user_message: str,
        fact_pack: dict[str, Any],
        conversation_history: list[dict[str, str]] | None = None,
        kp_horary_number: int | None = None,
    ) -> CouncilExecutionResult:
        """Execute the full Multi-Agent Council graph for one user turn."""
        council_provider: LLMProvider = self._llm_provider
        router_provider: LLMProvider = self._router_llm_provider
        if self._max_logical_llm_calls is not None or self._max_requested_output_tokens is not None:
            budget = ConsultationLLMBudget(
                max_logical_calls=self._max_logical_llm_calls,
                max_requested_output_tokens=self._max_requested_output_tokens,
            )
            council_provider = BudgetedLLMProvider(self._llm_provider, budget)
            router_provider = BudgetedLLMProvider(self._router_llm_provider, budget)
        app_graph = build_council_graph(
            session=self._session,
            llm_provider=council_provider,
            rag_service=self._rag_service,
            router_llm_provider=router_provider,
        )
        followup = resolve_followup_context(user_message, conversation_history or [])
        initial_state: CouncilState = {
            "profile_id": str(profile_id),
            "session_id": str(session_id),
            "user_message": user_message,
            "contextualized_question": (
                followup.contextualized_question if followup is not None else user_message
            ),
            "followup_domain": followup.domain if followup is not None else None,
            "conversation_history": (conversation_history or [])[-10:],
            "kp_horary_number": kp_horary_number,
            "fact_pack": fact_pack,
        }
        usage = ConsultationProviderUsage(max_physical_requests=self._max_physical_llm_requests)
        try:
            with bind_consultation_usage(usage):
                async with asyncio.timeout(self._total_timeout_seconds):
                    final_state: dict[str, Any] = await app_graph.ainvoke(initial_state)
        except TimeoutError as exc:
            raise ExternalServiceError(
                "The consultation took too long. Please try again with a narrower question.",
                code="CONSULTATION_TIMEOUT",
                status_code=504,
                is_transient=True,
            ) from exc
        finally:
            # Only sanitized numeric metrics: no prompts, profiles, birth data,
            # response text or API keys. Includes requests that timed out.
            counts = usage.safe_snapshot()
            logger.info(
                "ai_council_provider_usage physical_requests=%d gemini_requests=%d "
                "fallback_requests=%d http_success=%d http_429=%d http_503=%d "
                "http_other_errors=%d timeouts=%d transport_errors=%d "
                "reported_usage_responses=%d unreported_usage_responses=%d "
                "reported_input_tokens=%d reported_output_tokens=%d reported_total_tokens=%d",
                counts["physical_requests"],
                counts["gemini_requests"],
                counts["fallback_requests"],
                counts["http_success"],
                counts["http_429"],
                counts["http_503"],
                counts["http_other_errors"],
                counts["timeouts"],
                counts["transport_errors"],
                counts["reported_usage_responses"],
                counts["unreported_usage_responses"],
                counts["reported_input_tokens"],
                counts["reported_output_tokens"],
                counts["reported_total_tokens"],
            )

        return CouncilExecutionResult(
            response_text=str(
                final_state.get("final_response") or final_state.get("draft_response") or ""
            ),
            emotion_state=final_state.get("emotion_state", "calm_curious"),
            domain=final_state.get("domain", "general"),
            safety_bypass=bool(final_state.get("safety_bypass", False)),
            deep_rethink_mode=bool(final_state.get("deep_rethink_mode", False)),
            compassionate_remedy_mode=bool(final_state.get("compassionate_remedy_mode", False)),
            convergence_score=float(final_state.get("convergence_score", 0.5)),
            convergence_label=final_state.get("convergence_label", "moderate_convergence"),
            specialist_summaries=list(final_state.get("specialist_opinions", [])),
            cited_rules=list(final_state.get("cited_rules", [])),
            cited_case_studies=list(final_state.get("cited_case_studies", [])),
            verification_report=dict(final_state.get("verification_report", {})),
            model_name=(
                "deterministic-fact-pack"
                if final_state.get("is_direct_fact")
                else (
                    getattr(self._llm_provider, "last_used_model", None)
                    or self._llm_provider.model_name
                )
            ),
        )
