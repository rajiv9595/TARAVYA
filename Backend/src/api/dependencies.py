"""FastAPI Annotated dependency providers for DB sessions, Redis, Ephemeris, and services."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator
from typing import Annotated, cast

import httpx
from arq.connections import ArqRedis
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from timezonefinder import TimezoneFinder

from src.ai_council.graph import NeuroSymbolicCouncilService
from src.astro_engine.core.ephemeris import EphemerisEngine
from src.core.config import Settings
from src.core.exceptions import AuthenticationError, AuthorizationError
from src.integrations.gemini_client import (
    EmbeddingProvider,
    LLMProvider,
    RuleExtractor,
    build_council_llm_provider,
    build_embedding_provider,
    build_router_llm_provider,
    build_rule_extractor,
)
from src.models.user import User
from src.repositories.user_repo import UserRepository
from src.repositories.webhook_repo import WebhookEventRepository
from src.services.ai_analysis_service import AIAnalysisService
from src.services.ai_fact_pack import AiFactPackBuilder
from src.services.auth_service import AuthService, decode_access_token
from src.services.case_study_service import CaseStudyService
from src.services.chart_service import ChartService
from src.services.idempotency_service import IdempotencyService
from src.services.ingestion_service import DevKnowledgeService
from src.services.job_service import JobService
from src.services.location_service import GeoapifyLocationService
from src.services.muhurta_service import MuhurtaService
from src.services.profile_service import ProfileService
from src.services.rag_service import HybridRAGService
from src.services.storage import ArtifactStorage
from src.services.transit_service import TransitService

_bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    """Return runtime ``Settings`` attached during FastAPI lifespan startup."""
    return cast(Settings, request.app.state.settings)


def get_db_engine(request: Request) -> AsyncEngine:
    """Return initialized SQLAlchemy ``AsyncEngine``."""
    return cast(AsyncEngine, request.app.state.db_engine)


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    """Return initialized SQLAlchemy async session factory."""
    return cast(async_sessionmaker[AsyncSession], request.app.state.session_factory)


async def get_db_session(
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> AsyncIterator[AsyncSession]:
    """Yield a request-scoped ``AsyncSession`` and close/rollback cleanly."""
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def get_redis_client(request: Request) -> Redis:
    """Return initialized async ``Redis`` client."""
    return cast(Redis, request.app.state.redis)


def get_ephemeris_engine(request: Request) -> EphemerisEngine:
    """Return startup-verified ``EphemerisEngine`` singleton."""
    return cast(EphemerisEngine, request.app.state.ephemeris)


def get_compute_semaphore(request: Request) -> asyncio.Semaphore:
    """Return shared bounded concurrency semaphore for astronomical thread offloading."""
    return cast(asyncio.Semaphore, request.app.state.compute_semaphore)


def get_arq_pool(request: Request) -> ArqRedis | None:
    """Return initialized ARQ Redis pool attached during FastAPI lifespan startup."""
    return cast(ArqRedis | None, getattr(request.app.state, "arq_pool", None))


def get_artifact_storage(request: Request) -> ArtifactStorage:
    """Return configured artifact storage backend."""
    return cast(ArtifactStorage, request.app.state.artifact_storage)


def get_profile_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProfileService:
    """Build request-scoped ``ProfileService``."""
    return ProfileService(session)


def get_idempotency_service(
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> IdempotencyService:
    """Build request-scoped ``IdempotencyService``."""
    return IdempotencyService(
        session_factory,
        ttl_seconds=settings.idempotency_ttl_seconds,
    )


def get_chart_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    redis: Annotated[Redis, Depends(get_redis_client)],
    ephemeris: Annotated[EphemerisEngine, Depends(get_ephemeris_engine)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    compute_semaphore: Annotated[asyncio.Semaphore, Depends(get_compute_semaphore)],
) -> ChartService:
    """Build request-scoped ``ChartService``."""
    return ChartService(
        session=session,
        redis=redis,
        ephemeris=ephemeris,
        settings=settings,
        compute_semaphore=compute_semaphore,
    )


def get_job_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    arq_pool: Annotated[ArqRedis | None, Depends(get_arq_pool)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> JobService:
    """Build request-scoped ``JobService``."""
    return JobService(
        session=session,
        arq_pool=arq_pool,
        storage=storage,
        settings=settings,
    )


def get_webhook_repo(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WebhookEventRepository:
    """Build request-scoped ``WebhookEventRepository``."""
    return WebhookEventRepository(session)


def get_auth_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> AuthService:
    """Build request-scoped ``AuthService``."""
    return AuthService(session=session, settings=settings)


def _resolve_optional_redis(request: Request) -> Redis | None:
    override = request.app.dependency_overrides.get(get_redis_client)
    if override is not None:
        return cast("Redis | None", override())
    return cast("Redis | None", getattr(request.app.state, "redis", None))


def get_location_service(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> GeoapifyLocationService:
    """Build request-scoped ``GeoapifyLocationService`` reusing lifespan singletons."""
    http_client = cast(
        "httpx.AsyncClient | None",
        getattr(request.app.state, "geoapify_http_client", None),
    )
    timezone_finder = cast(
        "TimezoneFinder | None",
        getattr(request.app.state, "timezone_finder", None),
    )
    timezone_lock = cast(
        "threading.Lock | None",
        getattr(request.app.state, "timezone_finder_lock", None),
    )
    redis_client = _resolve_optional_redis(request)
    return GeoapifyLocationService(
        settings=settings,
        http_client=http_client,
        redis_client=redis_client,
        timezone_finder=timezone_finder,
        timezone_lock=timezone_lock,
    )


def get_transit_service(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    ephemeris: Annotated[EphemerisEngine, Depends(get_ephemeris_engine)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    compute_semaphore: Annotated[asyncio.Semaphore, Depends(get_compute_semaphore)],
) -> TransitService:
    """Build request-scoped ``TransitService`` reusing optional fail-open Redis."""
    return TransitService(
        session=session,
        redis=_resolve_optional_redis(request),
        ephemeris=ephemeris,
        settings=settings,
        compute_semaphore=compute_semaphore,
    )


def get_muhurta_service(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    ephemeris: Annotated[EphemerisEngine, Depends(get_ephemeris_engine)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    compute_semaphore: Annotated[asyncio.Semaphore, Depends(get_compute_semaphore)],
) -> MuhurtaService:
    """Build request-scoped ``MuhurtaService`` reusing optional fail-open Redis."""
    return MuhurtaService(
        session=session,
        redis=_resolve_optional_redis(request),
        ephemeris=ephemeris,
        settings=settings,
        compute_semaphore=compute_semaphore,
    )


def get_ai_analysis_service(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    ephemeris: Annotated[EphemerisEngine, Depends(get_ephemeris_engine)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    compute_semaphore: Annotated[asyncio.Semaphore, Depends(get_compute_semaphore)],
) -> AIAnalysisService:
    """Build request-scoped ``AIAnalysisService`` reusing optional fail-open Redis."""
    return AIAnalysisService(
        session=session,
        redis=_resolve_optional_redis(request),
        ephemeris=ephemeris,
        settings=settings,
        compute_semaphore=compute_semaphore,
    )


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> User:
    """Validate Bearer JWT, verify user still exists and is active in PostgreSQL."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise AuthenticationError(
            "Missing Bearer authentication token.",
            code="MISSING_ACCESS_TOKEN",
        )

    claims = decode_access_token(credentials.credentials.strip(), settings)
    user = await UserRepository(session).get_by_id(claims.user_id)
    if user is None:
        raise AuthenticationError(
            "Authenticated user account no longer exists.",
            code="INVALID_ACCESS_TOKEN",
        )
    if not user.is_active:
        raise AuthenticationError(
            "User account is inactive.",
            code="INACTIVE_USER",
        )
    return user


def require_admin(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Enforce ``admin`` role on privileged operational endpoints."""
    if current_user.role != "admin":
        raise AuthorizationError(
            "Administrator privileges are required for this endpoint.",
            code="ADMIN_REQUIRED",
        )
    return current_user


def is_developer_user(user: User, settings: Settings) -> bool:
    """Return True only for an explicitly provisioned developer role."""
    return user.is_active and user.role == "developer"


def get_current_developer(
    current_user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> User:
    """Enforce developer RBAC on ``/api/v1/dev/*`` endpoints (``403 FORBIDDEN`` otherwise)."""
    if not is_developer_user(current_user, settings):
        raise AuthorizationError(
            "Developer access is required for this endpoint.",
            code="FORBIDDEN",
        )
    return current_user


def get_gemini_http_client(request: Request) -> httpx.AsyncClient | None:
    """Return shared async HTTP client initialized for Gemini API requests."""
    return cast(
        "httpx.AsyncClient | None",
        getattr(request.app.state, "gemini_http_client", None),
    )


def get_embedding_provider(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> EmbeddingProvider:
    """Resolve active ``EmbeddingProvider`` honoring non-dev secret enforcement."""
    return build_embedding_provider(
        settings,
        http_client=get_gemini_http_client(request),
    )


def get_rule_extractor(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RuleExtractor:
    """Resolve active ``RuleExtractor`` honoring non-dev secret enforcement."""
    return build_rule_extractor(
        settings,
        http_client=get_gemini_http_client(request),
    )


def get_hybrid_rag_service(
    embedding_provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
) -> HybridRAGService:
    """Build request-scoped ``HybridRAGService``."""
    return HybridRAGService(embedding_provider=embedding_provider)


def get_dev_knowledge_service(
    embedding_provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    rule_extractor: Annotated[RuleExtractor, Depends(get_rule_extractor)],
) -> DevKnowledgeService:
    """Build request-scoped ``DevKnowledgeService``."""
    return DevKnowledgeService(
        embedding_provider=embedding_provider,
        rule_extractor=rule_extractor,
    )


def get_dev_case_study_service(
    embedding_provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
) -> CaseStudyService:
    """Build request-scoped ``CaseStudyService`` for PII-stripped Practice Vault workflows."""
    return CaseStudyService(embedding_provider=embedding_provider)


def get_llm_provider(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> LLMProvider:
    """Resolve active reasoning ``LLMProvider`` (or configured multi-provider chain)."""
    return build_council_llm_provider(
        settings,
        http_client=get_gemini_http_client(request),
    )


def get_router_llm_provider(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> LLMProvider:
    """Resolve fast lightweight ``LLMProvider`` (or configured multi-provider chain) for Node 0."""
    return build_router_llm_provider(
        settings,
        http_client=get_gemini_http_client(request),
    )


def get_ai_fact_pack_builder(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    ephemeris: Annotated[EphemerisEngine, Depends(get_ephemeris_engine)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    compute_semaphore: Annotated[asyncio.Semaphore, Depends(get_compute_semaphore)],
) -> AiFactPackBuilder:
    """Build request-scoped ``AiFactPackBuilder`` reusing fail-open Redis L1."""
    return AiFactPackBuilder(
        session=session,
        redis=_resolve_optional_redis(request),
        ephemeris=ephemeris,
        settings=settings,
        compute_semaphore=compute_semaphore,
    )


def get_neuro_symbolic_council_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    llm_provider: Annotated[LLMProvider, Depends(get_llm_provider)],
    router_llm_provider: Annotated[LLMProvider, Depends(get_router_llm_provider)],
    rag_service: Annotated[HybridRAGService, Depends(get_hybrid_rag_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> NeuroSymbolicCouncilService:
    """Build request-scoped ``NeuroSymbolicCouncilService``."""
    return NeuroSymbolicCouncilService(
        session=session,
        llm_provider=llm_provider,
        router_llm_provider=router_llm_provider,
        rag_service=rag_service,
        max_logical_llm_calls=settings.llm_consultation_max_logical_calls,
        max_requested_output_tokens=settings.llm_consultation_max_requested_output_tokens,
        max_physical_llm_requests=settings.llm_consultation_max_physical_requests,
    )
