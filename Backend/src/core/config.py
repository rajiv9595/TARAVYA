"""Typed runtime configuration loaded strictly from environment variables / .env."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    """Validated TARAVYA backend runtime settings (no hardcoded secrets)."""

    model_config = SettingsConfigDict(
        env_prefix="TARAVYA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    env: Literal["development", "test", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_json: bool = True

    database_url: str = Field(
        min_length=1,
        validation_alias=AliasChoices("TARAVYA_DATABASE_URL", "DATABASE_URL"),
    )
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=20, ge=0, le=200)
    db_pool_timeout_seconds: float = Field(default=10.0, gt=0.0, le=60.0)
    db_pool_recycle_seconds: int = Field(default=1800, ge=60, le=86400)
    db_statement_timeout_ms: int = Field(default=5000, ge=50, le=120000)
    db_echo: bool = False

    redis_url: str = Field(
        min_length=1,
        validation_alias=AliasChoices("TARAVYA_REDIS_URL", "REDIS_URL"),
    )
    redis_socket_timeout_seconds: float = Field(default=3.0, gt=0.0, le=30.0)
    redis_connect_timeout_seconds: float = Field(default=3.0, gt=0.0, le=30.0)

    ephe_dir: Path = Field(default=Path("./ephe"))
    min_mobile_version: str = Field(default="1.0.0", min_length=1)

    chart_cache_ttl_seconds: int = Field(default=3600, ge=10, le=604800)
    chart_lock_ttl_seconds: int = Field(default=15, ge=1, le=120)
    chart_lock_wait_timeout_seconds: float = Field(default=5.0, gt=0.1, le=30.0)
    idempotency_ttl_seconds: int = Field(default=86400, ge=60, le=604800)
    astro_compute_max_concurrency: int = Field(default=16, ge=1, le=256)

    artifacts_dir: Path = Field(default=Path("./artifacts"))
    artifact_store: Literal["local", "supabase"] = "local"
    supabase_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("TARAVYA_SUPABASE_URL", "SUPABASE_URL"),
    )
    supabase_service_role_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "TARAVYA_SUPABASE_SERVICE_ROLE_KEY",
            "SUPABASE_SERVICE_ROLE_KEY",
            "TARAVYA_SUPABASE_SECRET_KEY",
            "SUPABASE_SECRET_KEY",
        ),
    )
    artifact_bucket: str = Field(
        default="taravya-artifacts",
        pattern=r"^[A-Za-z0-9_-]{1,63}$",
        validation_alias=AliasChoices(
            "TARAVYA_ARTIFACT_BUCKET",
            "SUPABASE_ARTIFACT_BUCKET",
        ),
    )
    supabase_storage_timeout_seconds: float = Field(default=10.0, gt=0.2, le=60.0)
    supabase_storage_max_retries: int = Field(default=3, ge=0, le=5)
    artifact_max_pdf_bytes: int = Field(default=10 * 1024 * 1024, ge=1, le=10 * 1024 * 1024)
    supabase_signed_url_ttl_seconds: int = Field(default=300, ge=30, le=3600)
    arq_job_timeout_seconds: int = Field(default=120, ge=5, le=3600)
    arq_ingestion_timeout_seconds: int = Field(default=900, ge=30, le=3600)
    arq_max_tries: int = Field(default=3, ge=1, le=10)
    arq_retry_base_seconds: float = Field(default=2.0, gt=0.0, le=300.0)
    idempotency_cleanup_batch_size: int = Field(default=500, ge=10, le=10000)

    meta_app_secret: str | None = Field(default=None)
    meta_verify_token: str | None = Field(default=None)
    meta_access_token: str | None = Field(default=None)
    meta_phone_number_id: str | None = Field(default=None)
    meta_graph_api_base_url: str = Field(default="https://graph.facebook.com")
    meta_api_version: str = Field(default="v21.0")
    meta_http_connect_timeout_seconds: float = Field(default=3.0, gt=0.1, le=30.0)
    meta_http_read_timeout_seconds: float = Field(default=10.0, gt=0.1, le=60.0)
    meta_retry_max_attempts: int = Field(default=3, ge=1, le=10)
    meta_circuit_failure_threshold: int = Field(default=5, ge=1, le=100)
    meta_circuit_recovery_timeout_seconds: float = Field(default=30.0, gt=0.1, le=600.0)

    geoapify_api_key: str | None = Field(default=None)
    geoapify_timeout_seconds: float = Field(default=4.0, gt=0.2, le=30.0)
    geoapify_cache_ttl_seconds: int = Field(default=604800, ge=60, le=2592000)

    gemini_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("TARAVYA_GEMINI_API_KEY", "GEMINI_API_KEY"),
    )
    gemini_embedding_model: str = Field(default="gemini-embedding-001", min_length=1)
    gemini_extraction_model: str = Field(default="gemini-3.5-flash-lite", min_length=1)
    gemini_router_model: str = Field(default="gemini-3.5-flash-lite", min_length=1)
    gemini_council_model: str = Field(default="gemini-3.8-flash", min_length=1)
    # Backwards-compatible alias synced with gemini_council_model unless overridden explicitly.
    gemini_chat_model: str = Field(default="gemini-3.8-flash", min_length=1)
    gemini_fallback_models: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "gemini-3.8-flash",
            "gemini-3.7-flash",
            "gemini-3.5-flash",
            "gemini-3.5-flash-lite",
        ]
    )
    gemini_timeout_seconds: float = Field(default=35.0, gt=0.5, le=120.0)
    gemini_council_timeout_seconds: float = Field(default=60.0, gt=1.0, le=180.0)
    gemini_transient_retry_attempts: int = Field(default=2, ge=0, le=5)
    gemini_transient_retry_delay_seconds: float = Field(default=1.5, ge=0.0, le=15.0)
    # Opt-in process-local cooldown after Gemini chat HTTP 429; 0 retains legacy behavior.
    gemini_chat_quota_cooldown_seconds: float = Field(default=0.0, ge=0.0, le=300.0)
    fallback_llm_base_url: str | None = Field(default=None)
    fallback_llm_api_key: SecretStr | None = Field(default=None)
    fallback_llm_models: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            # Confirmed reachable (HTTP 200) in a direct NVIDIA API smoke test.
            "nvidia/nemotron-3.5-lightning-30b-a3b",
            "poolside/laguna-xs-2.1",
            # Returned HTTP 400: DEGRADED function cannot be invoked.
            "nvidia/nemotron-3.5-bolt-e4b",
        ]
    )
    fallback_llm_timeout_seconds: float = Field(default=45.0, gt=0.5, le=180.0)
    # Opt-in: only supported NVIDIA Lightning requests receive this parameter.
    # None preserves prior behavior; never enable globally without staged tests.
    fallback_llm_reasoning_budget_tokens: int | None = Field(default=None, ge=0, le=4096)
    llm_provider_order: str = Field(default="gemini,fallback")
    # A timed-out Gemini request must leave enough budget to try NVIDIA before
    # the enclosing consultation (120s) expires. Values can be tuned by env.
    llm_router_primary_attempt_timeout_seconds: float = Field(default=12.0, gt=0.1, le=120.0)
    llm_router_chain_timeout_seconds: float = Field(default=25.0, gt=0.1, le=120.0)
    llm_council_primary_attempt_timeout_seconds: float = Field(default=25.0, gt=0.1, le=120.0)
    llm_council_chain_timeout_seconds: float = Field(default=55.0, gt=0.1, le=120.0)
    # Optional limits across one consultation; unset preserves existing deep analysis.
    # These meter logical LLM operations/requested output, not physical retries or billable usage.
    llm_consultation_max_logical_calls: int | None = Field(default=None, ge=1, le=64)
    llm_consultation_max_requested_output_tokens: int | None = Field(
        default=None, ge=1024, le=262144
    )
    # Counts actual Council chat HTTP attempts, including fallback/retries.
    # None disables the cap while retaining safe per-turn usage counters.
    llm_consultation_max_physical_requests: int | None = Field(default=None, ge=1, le=128)
    embedding_dimension: int = Field(default=768, ge=64, le=3072)
    dev_emails: Annotated[list[str], NoDecode] = Field(default_factory=list)

    jwt_secret_key: str | None = Field(default=None)
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=15, ge=1, le=1440)
    jwt_refresh_token_expire_days: int = Field(default=14, ge=1, le=90)
    refresh_token_cleanup_batch_size: int = Field(default=500, ge=10, le=10000)

    rate_limit_enabled: bool = True
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    rate_limit_auth_requests: int = Field(default=10, ge=1, le=1000)
    rate_limit_write_requests: int = Field(default=30, ge=1, le=10000)
    rate_limit_read_requests: int = Field(default=120, ge=1, le=50000)
    trust_proxy_headers: bool = False

    cors_allowed_origins: list[str] = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"],
        validation_alias=AliasChoices(
            "TARAVYA_CORS_ORIGINS",
            "TARAVYA_CORS_ALLOWED_ORIGINS",
        ),
    )

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        if value.startswith(("postgres://", "postgresql://")):
            value = f"postgresql+asyncpg://{value.partition('://')[2]}"
        if "sslmode=" in value:
            url = make_url(value)
            query = dict(url.query)
            sslmode = query.pop("sslmode", None)
            if isinstance(sslmode, tuple):
                if len(sslmode) != 1:
                    raise ValueError("DATABASE_URL must specify one sslmode value")
                sslmode = sslmode[0]
            if sslmode is not None:
                if sslmode.lower() != "require":
                    raise ValueError("DATABASE_URL only supports sslmode=require with asyncpg")
                query.setdefault("ssl", "require")
                value = url.set(query=query).render_as_string(hide_password=False)
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError(
                "DATABASE_URL must use a PostgreSQL URL ('postgresql://...') or the asyncpg "
                "driver ('postgresql+asyncpg://...')"
            )
        return value

    @field_validator("redis_url")
    @classmethod
    def _validate_redis_url(cls, value: str) -> str:
        if not value.startswith(("redis://", "rediss://")):
            raise ValueError("TARAVYA_REDIS_URL must begin with 'redis://' or 'rediss://'")
        return value

    @field_validator("meta_graph_api_base_url")
    @classmethod
    def _validate_meta_base_url(cls, value: str) -> str:
        stripped = value.rstrip("/")
        if not stripped.startswith(("https://", "http://")):
            raise ValueError("TARAVYA_META_GRAPH_API_BASE_URL must begin with http:// or https://")
        return stripped

    @field_validator("cors_allowed_origins")
    @classmethod
    def _validate_cors_origins(cls, origins: list[str]) -> list[str]:
        cleaned: list[str] = []
        for origin in origins:
            norm = origin.strip().rstrip("/")
            if norm == "*" or not norm.startswith(("http://", "https://")):
                raise ValueError(
                    "TARAVYA_CORS_ORIGINS entries must be explicit http(s) origins without '*'"
                )
            cleaned.append(norm)
        return cleaned

    @staticmethod
    def _parse_str_list_input(value: Any, *, field_name: str, lowercase: bool = False) -> list[str]:
        if value is None:
            return []
        raw_items: list[Any]
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if not isinstance(parsed, list):
                    raise ValueError(f"{field_name} JSON value must be a list of strings")
                raw_items = parsed
            else:
                raw_items = stripped.split(",")
        elif isinstance(value, (list, tuple, set)):
            raw_items = list(value)
        else:
            raise ValueError(f"{field_name} must be a list or comma-separated string")
        normalized: list[str] = []
        seen: set[str] = set()
        for item in raw_items:
            cleaned = str(item).strip()
            if lowercase:
                cleaned = cleaned.lower()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                normalized.append(cleaned)
        return normalized

    @field_validator("dev_emails", mode="before")
    @classmethod
    def _normalize_dev_emails(cls, value: Any) -> list[str]:
        return cls._parse_str_list_input(value, field_name="TARAVYA_DEV_EMAILS", lowercase=True)

    @field_validator("gemini_fallback_models", mode="before")
    @classmethod
    def _normalize_gemini_fallback_models(cls, value: Any) -> list[str]:
        return cls._parse_str_list_input(
            value, field_name="TARAVYA_GEMINI_FALLBACK_MODELS", lowercase=False
        )

    @field_validator("fallback_llm_base_url", mode="before")
    @classmethod
    def _validate_fallback_llm_base_url(cls, value: Any) -> str | None:
        if value is None:
            return None
        stripped = str(value).strip().rstrip("/")
        if not stripped:
            return None
        if not stripped.startswith(("https://", "http://")):
            raise ValueError(
                "TARAVYA_FALLBACK_LLM_BASE_URL must begin with 'http://' or 'https://'"
            )
        return stripped

    @field_validator("fallback_llm_models", mode="before")
    @classmethod
    def _normalize_fallback_llm_models(cls, value: Any) -> list[str]:
        return cls._parse_str_list_input(
            value, field_name="TARAVYA_FALLBACK_LLM_MODELS", lowercase=False
        )

    @field_validator("llm_provider_order")
    @classmethod
    def _validate_llm_provider_order(cls, value: str) -> str:
        allowed = {"gemini", "fallback"}
        parsed = cls._parse_str_list_input(
            value, field_name="TARAVYA_LLM_PROVIDER_ORDER", lowercase=True
        )
        if not parsed:
            raise ValueError(
                "TARAVYA_LLM_PROVIDER_ORDER must specify at least one of 'gemini' or 'fallback'"
            )
        invalid = [item for item in parsed if item not in allowed]
        if invalid:
            raise ValueError(
                f"TARAVYA_LLM_PROVIDER_ORDER contains unsupported provider(s): {invalid!r}; "
                "expected 'gemini' and/or 'fallback'"
            )
        return ",".join(parsed)

    @model_validator(mode="after")
    def _sync_gemini_chat_model_compat(self) -> Self:
        if (
            "gemini_chat_model" in self.model_fields_set
            and "gemini_council_model" not in self.model_fields_set
        ):
            self.gemini_council_model = self.gemini_chat_model
        elif (
            "gemini_council_model" in self.model_fields_set
            and "gemini_chat_model" not in self.model_fields_set
        ):
            self.gemini_chat_model = self.gemini_council_model
        return self

    @model_validator(mode="after")
    def _validate_supabase_storage(self) -> Self:
        if self.artifact_store != "supabase":
            return self

        url = (self.supabase_url or "").strip().rstrip("/")
        if not url:
            raise ValueError("TARAVYA_SUPABASE_URL is required when artifact storage is supabase")
        if not url.startswith(("http://", "https://")):
            raise ValueError("TARAVYA_SUPABASE_URL must begin with http:// or https://")
        if self.env in ("production", "staging") and not url.startswith("https://"):
            raise ValueError("Production Supabase Storage requires an HTTPS TARAVYA_SUPABASE_URL")
        if self.supabase_service_role_key is None:
            raise ValueError(
                "TARAVYA_SUPABASE_SERVICE_ROLE_KEY is required when artifact storage is supabase"
            )
        if not self.supabase_service_role_key.get_secret_value().strip():
            raise ValueError("TARAVYA_SUPABASE_SERVICE_ROLE_KEY must not be empty")
        self.supabase_url = url
        return self

    @model_validator(mode="after")
    def _validate_auth_secrets(self) -> Self:
        if self.env != "development":
            secret = (self.jwt_secret_key or "").strip()
            if len(secret) < 32:
                raise ValueError(
                    "TARAVYA_JWT_SECRET_KEY must be set to at least 32 characters in "
                    f"env={self.env!r}"
                )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings instance."""
    return Settings()
