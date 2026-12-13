"""Authenticated Neuro-Symbolic AI Astrologer endpoints (``/api/v1/ai/*``)."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.ai_council.graph import NeuroSymbolicCouncilService
from src.api.dependencies import (
    get_ai_fact_pack_builder,
    get_current_user,
    get_db_session,
    get_neuro_symbolic_council_service,
)
from src.api.rate_limit import enforce_read_rate_limit, enforce_write_rate_limit
from src.api.schemas.ai_astrologer import (
    AiMessageListResponse,
    AiMessageResponse,
    AiSessionListResponse,
    AiSessionResponse,
    CitedCaseStudySchema,
    CitedRuleSchema,
    ConsultRequest,
    ConsultResponse,
    CreateAiSessionRequest,
    SpecialistSummarySchema,
    VerificationReportSchema,
)
from src.core.exceptions import NotFoundError, ValidationDomainError
from src.models.ai_chat import AiChatMessage, AiChatSession
from src.models.user import User
from src.repositories.ai_chat_repo import AiChatRepository
from src.repositories.profile_repo import BirthProfileRepository
from src.services.ai_fact_pack import AiFactPackBuilder
from src.services.case_study_service import compute_anonymized_fact_pack_digest

router = APIRouter(prefix="/ai", tags=["ai-astrologer"])

_DEFAULT_SESSION_TITLE = "New Consultation"


def _to_session_response(row: AiChatSession) -> AiSessionResponse:
    return AiSessionResponse(
        id=row.id,
        profile_id=row.profile_id,
        title=row.title,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _parse_specialists(raw_list: list[dict[str, Any]]) -> list[SpecialistSummarySchema]:
    out: list[SpecialistSummarySchema] = []
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        out.append(
            SpecialistSummarySchema(
                system=str(item.get("system", "parashari")),
                stance=str(item.get("stance", "mixed")),
                key_findings=str(item.get("key_findings", "")),
                timing_window=str(item.get("timing_window", "")),
                cited_facts=[str(f) for f in item.get("cited_facts", []) if isinstance(f, str)],
                cited_rule_ids=[
                    str(r) for r in item.get("cited_rule_ids", []) if isinstance(r, str)
                ],
                cancellations_applied=[
                    str(c) for c in item.get("cancellations_applied", []) if isinstance(c, str)
                ],
                tensions_and_caveats=[
                    str(t) for t in item.get("tensions_and_caveats", []) if isinstance(t, str)
                ],
                confidence=float(item.get("confidence", 0.75)),
            )
        )
    return out


def _parse_cited_rules(raw_list: list[dict[str, Any]]) -> list[CitedRuleSchema]:
    out: list[CitedRuleSchema] = []
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        out.append(
            CitedRuleSchema(
                rule_id=str(item["rule_id"]) if item.get("rule_id") else None,
                rule_code=str(item.get("rule_code", "")),
                title=str(item.get("title", "Classical Rule")),
                system=str(item.get("system", "vedic")),
                domain=str(item.get("domain", "general")),
                source_book=str(item.get("source_book", "Classical Text")),
                source_reference=str(item.get("source_reference", "")),
                rrf_score=float(item.get("rrf_score", 0.0)),
            )
        )
    return out


def _parse_cited_case_studies(raw_list: Any) -> list[CitedCaseStudySchema]:
    if not isinstance(raw_list, list):
        return []
    out: list[CitedCaseStudySchema] = []
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        case_id = str(item.get("case_study_id", "")).strip()
        summary = str(item.get("chart_summary", "")).strip()
        if not case_id or not summary:
            continue
        out.append(
            CitedCaseStudySchema(
                case_study_id=case_id,
                domain=str(item.get("domain", "general")),
                chart_summary=summary,
                expert_guidance=str(item.get("expert_guidance", "")),
                outcome_notes=str(item.get("outcome_notes", "")),
                similarity_score=float(item.get("similarity_score", 0.0)),
            )
        )
    return out


def _parse_verification_report(raw: dict[str, Any]) -> VerificationReportSchema | None:
    if not raw:
        return None
    return VerificationReportSchema(
        passed=bool(raw.get("passed", True)),
        checks_run=int(raw.get("checks_run", 0)),
        violations=[str(v) for v in raw.get("violations", []) if isinstance(v, str)],
        repaired=bool(raw.get("repaired", False)),
        safety_bypass=bool(raw.get("safety_bypass", False)),
        is_greeting=bool(raw.get("is_greeting", False)),
        is_direct_fact=bool(raw.get("is_direct_fact", False)),
    )


def _to_message_response(row: AiChatMessage) -> AiMessageResponse:
    verif_raw = dict(row.verification_report_json or {})
    deep_rethink = bool(verif_raw.get("deep_rethink_mode", False))
    compassionate = bool(verif_raw.get("compassionate_remedy_mode", False))
    conv_label = verif_raw.get("convergence_label")

    return AiMessageResponse(
        id=row.id,
        session_id=row.session_id,
        role="assistant" if row.role == "assistant" else "user",
        content=row.content,
        emotion_state=row.emotion_state,
        domain=row.domain,
        convergence_score=row.convergence_score,
        convergence_label=str(conv_label) if isinstance(conv_label, str) else None,
        deep_rethink_mode=deep_rethink,
        compassionate_remedy_mode=compassionate,
        specialist_summaries=_parse_specialists(list(row.active_systems_json or [])),
        cited_rules=_parse_cited_rules(list(row.cited_rules_json or [])),
        cited_case_studies=_parse_cited_case_studies(verif_raw.get("cited_case_studies", [])),
        verification_report=_parse_verification_report(verif_raw),
        safety_bypass=bool(row.safety_bypass),
        created_at=row.created_at,
    )


@router.post(
    "/sessions",
    response_model=AiSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a consultation session bound to an owned BirthProfile",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def create_ai_session(
    payload: CreateAiSessionRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AiSessionResponse:
    """Validate BirthProfile ownership (404 IDOR check) and create consultation session."""
    profile = await BirthProfileRepository(session).get_by_id(
        payload.profile_id,
        owner_user_id=current_user.id,
    )
    if profile is None:
        raise NotFoundError(
            f"Birth profile {payload.profile_id} was not found",
            code="PROFILE_NOT_FOUND",
            details={"profile_id": str(payload.profile_id)},
        )

    title = (payload.title or "").strip() or _DEFAULT_SESSION_TITLE
    created = await AiChatRepository(session).create_session(
        user_id=current_user.id,
        profile_id=profile.id,
        title=title[:160],
    )
    await session.commit()
    return _to_session_response(created)


@router.get(
    "/sessions",
    response_model=AiSessionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List owner-scoped consultation sessions optionally filtered by profile_id",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def list_ai_sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    profile_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AiSessionListResponse:
    """List saved consultation threads owned by the authenticated user."""
    rows, total = await AiChatRepository(session).list_sessions(
        owner_user_id=current_user.id,
        profile_id=profile_id,
        limit=limit,
        offset=offset,
    )
    return AiSessionListResponse(
        items=[_to_session_response(row) for row in rows],
        total=total,
    )


@router.get(
    "/sessions/{session_id}/messages",
    response_model=AiMessageListResponse,
    status_code=status.HTTP_200_OK,
    summary="Load ordered transcript for an owned AI consultation session",
    dependencies=[Depends(enforce_read_rate_limit)],
)
async def get_ai_session_messages(
    session_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AiMessageListResponse:
    """Enforce owner IDOR isolation and return full ordered chat transcript."""
    repo = AiChatRepository(session)
    chat_session = await repo.get_session_by_id(session_id, owner_user_id=current_user.id)
    if chat_session is None:
        raise NotFoundError(
            f"Consultation session {session_id} was not found",
            code="AI_SESSION_NOT_FOUND",
            details={"session_id": str(session_id)},
        )
    msgs = await repo.list_messages(chat_session_id=chat_session.id)
    return AiMessageListResponse(
        session=_to_session_response(chat_session),
        items=[_to_message_response(m) for m in msgs],
    )


@router.post(
    "/sessions/{session_id}/consult",
    response_model=ConsultResponse,
    status_code=status.HTTP_200_OK,
    summary="Consult TARAVYA's Neuro-Symbolic Multi-Agent Council for the session's BirthProfile",
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def consult_ai_astrologer(
    session_id: UUID,
    payload: ConsultRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    fact_pack_builder: Annotated[AiFactPackBuilder, Depends(get_ai_fact_pack_builder)],
    council_service: Annotated[
        NeuroSymbolicCouncilService,
        Depends(get_neuro_symbolic_council_service),
    ],
) -> ConsultResponse:
    """Run Fact-Pack + 5-stage LangGraph Council, verify symbolically, persist & return."""
    clean_message = payload.message.strip()
    if not clean_message:
        raise ValidationDomainError(
            "Consultation message cannot be blank.",
            code="EMPTY_CONSULT_MESSAGE",
        )

    repo = AiChatRepository(session)
    chat_session = await repo.get_session_by_id(session_id, owner_user_id=current_user.id)
    if chat_session is None:
        raise NotFoundError(
            f"Consultation session {session_id} was not found",
            code="AI_SESSION_NOT_FOUND",
            details={"session_id": str(session_id)},
        )

    prior_rows = await repo.list_messages(chat_session_id=chat_session.id, limit=40)
    history = [{"role": row.role, "content": row.content[:1000]} for row in prior_rows[-10:]]

    import json
    import logging

    muhurta_ctx_dict = (
        payload.muhurta_context.model_dump(exclude_none=True)
        if payload.muhurta_context is not None
        else None
    )
    fact_pack = await fact_pack_builder.build(
        profile_id=chat_session.profile_id,
        owner_user_id=current_user.id,
        kp_horary_number=payload.kp_horary_number,
    )
    if muhurta_ctx_dict is not None:
        from src.services.ai_fact_pack import attach_muhurta_context

        fact_pack = attach_muhurta_context(fact_pack, muhurta_ctx_dict)
    fact_pack_bytes = len(json.dumps(fact_pack, separators=(",", ":")).encode("utf-8"))

    user_msg = await repo.append_message(
        chat_session_id=chat_session.id,
        role="user",
        content=clean_message,
    )

    result = await council_service.consult(
        profile_id=chat_session.profile_id,
        session_id=chat_session.id,
        user_message=clean_message,
        fact_pack=fact_pack,
        conversation_history=history,
        kp_horary_number=payload.kp_horary_number,
    )

    logging.getLogger("taravya.ai.consult").info(
        "ai_consult_telemetry fact_pack_bytes=%s passed=%s violations=%s",
        fact_pack_bytes,
        bool(result.verification_report.get("passed", True)),
        len(result.verification_report.get("violations") or []),
        extra={
            "fact_pack_bytes": fact_pack_bytes,
            "verifier_passed": bool(result.verification_report.get("passed", True)),
            "verifier_violations": list(result.verification_report.get("violations") or []),
        },
    )

    fact_pack_digest = compute_anonymized_fact_pack_digest(fact_pack)
    stored_verif_meta = {
        **result.verification_report,
        "model_used": result.model_name,
        "fact_pack_digest": fact_pack_digest,
        "deep_rethink_mode": result.deep_rethink_mode,
        "compassionate_remedy_mode": result.compassionate_remedy_mode,
        "convergence_label": result.convergence_label,
        "cited_case_studies": list(result.cited_case_studies),
    }
    assistant_msg = await repo.append_message(
        chat_session_id=chat_session.id,
        role="assistant",
        content=result.response_text,
        emotion_state=result.emotion_state,
        domain=result.domain,
        convergence_score=result.convergence_score,
        active_systems_json=result.specialist_summaries,
        cited_rules_json=result.cited_rules,
        verification_report_json=stored_verif_meta,
        safety_bypass=result.safety_bypass,
    )

    if chat_session.title == _DEFAULT_SESSION_TITLE:
        auto_title = " ".join(clean_message.split())[:72] or _DEFAULT_SESSION_TITLE
        await session.execute(
            update(AiChatSession)
            .where(AiChatSession.id == chat_session.id)
            .values(title=auto_title)
        )

    await session.commit()

    return ConsultResponse(
        session_id=chat_session.id,
        user_message_id=user_msg.id,
        assistant_message_id=assistant_msg.id,
        response=result.response_text,
        emotion_state=result.emotion_state,
        domain=result.domain,
        deep_rethink_mode=result.deep_rethink_mode,
        compassionate_remedy_mode=result.compassionate_remedy_mode,
        safety_bypass=result.safety_bypass,
        convergence_score=result.convergence_score,
        convergence_label=result.convergence_label,
        specialist_summaries=_parse_specialists(result.specialist_summaries),
        cited_rules=_parse_cited_rules(result.cited_rules),
        cited_case_studies=_parse_cited_case_studies(result.cited_case_studies),
        verification_report=VerificationReportSchema(
            passed=bool(result.verification_report.get("passed", True)),
            checks_run=int(result.verification_report.get("checks_run", 0)),
            violations=[
                str(v)
                for v in result.verification_report.get("violations", [])
                if isinstance(v, str)
            ],
            repaired=bool(result.verification_report.get("repaired", False)),
            safety_bypass=bool(result.verification_report.get("safety_bypass", False)),
            is_greeting=bool(result.verification_report.get("is_greeting", False)),
            is_direct_fact=bool(result.verification_report.get("is_direct_fact", False)),
        ),
        created_at=assistant_msg.created_at,
    )
