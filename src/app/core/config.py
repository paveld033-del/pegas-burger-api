"""Strongly typed application settings.

Settings are the single place where environment variables enter the system.
Production invariants are enforced at startup so a misconfigured deployment
fails fast instead of serving traffic insecurely.
"""

from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.database_url import normalize_async_postgres_url

Environment = Literal["development", "test", "production"]

_EXAMPLE_SECRETS = frozenset({"", "change-me", "changeme", "secret", "example", "dev-secret"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- application ------------------------------------------------------
    app_name: str = "pegas-burger-api"
    environment: Environment = "development"
    debug: bool = False
    app_version: str = "0.1.0"
    git_sha: str = "unknown"

    # --- HTTP layer -------------------------------------------------------
    allowed_hosts: list[str] = Field(default_factory=lambda: ["localhost", "127.0.0.1"])
    cors_origins: list[str] = Field(default_factory=list)
    cors_allow_credentials: bool = True

    # --- database ---------------------------------------------------------
    database_url: str = "postgresql+psycopg://pegas:pegas@localhost:5432/pegas"
    db_pool_size: int = 10
    db_max_overflow: int = 5
    db_pool_timeout_seconds: float = 10.0
    db_pool_recycle_seconds: int = 1800
    db_echo: bool = False

    # --- redis (optional) -------------------------------------------------
    redis_url: str | None = None
    celery_broker_url: str | None = None
    celery_result_backend: str | None = None
    celery_task_time_limit_seconds: int = 300

    # --- auth / tokens ----------------------------------------------------
    # First key signs new tokens; the rest still verify (rotation-ready).
    jwt_secret_keys: list[str] = Field(default_factory=lambda: ["dev-secret"])
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "pegas-burger-api"
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_seconds: int = 60 * 60 * 24 * 30
    refresh_cookie_name: str = "pegas_refresh"
    refresh_cookie_secure: bool = True
    login_max_attempts: int = 10
    login_attempt_window_seconds: int = 300

    # --- GraphQL demand control --------------------------------------------
    graphql_max_depth: int = 10
    graphql_max_aliases: int = 10
    graphql_max_tokens: int = 1000
    graphql_max_root_fields: int = 10
    graphql_max_cost: int = 1000
    graphql_anonymous_max_cost: int = 100
    graphql_default_page_size: int = 20
    graphql_max_page_size: int = 100
    graphql_operation_timeout_seconds: float = 10.0
    graphql_max_body_bytes: int = 102_400
    graphql_allow_introspection: bool = True
    graphql_ide_enabled: bool = True
    graphql_trusted_documents_only: bool = False
    graphql_require_operation_name: bool = False
    graphql_operations_manifest: str = "graphql/operations/manifest.json"

    # --- observability ------------------------------------------------------
    log_level: str = "INFO"
    log_json: bool = True
    slow_operation_ms: int = 500
    otel_enabled: bool = False
    otel_endpoint: str | None = None
    otel_sample_ratio: float = 0.1
    sentry_dsn: str | None = None
    sentry_traces_sample_rate: float = Field(default=0.1, ge=0.0, le=1.0)

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        return normalize_async_postgres_url(value)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def _enforce_production_invariants(self) -> Self:
        if self.environment != "production":
            return self
        problems: list[str] = []
        if self.debug:
            problems.append("debug must be disabled")
        if any(key in _EXAMPLE_SECRETS or len(key) < 32 for key in self.jwt_secret_keys):
            problems.append("jwt_secret_keys must be strong (>=32 chars, not an example value)")
        if "*" in self.cors_origins and self.cors_allow_credentials:
            problems.append("CORS cannot be wildcard while credentials are allowed")
        if "pegas:pegas@" in self.database_url:
            problems.append("database_url must not use the example password")
        if not self.redis_url:
            problems.append(
                "redis_url must be configured for distributed throttling and task queues"
            )
        if not self.celery_broker_url or not self.celery_result_backend:
            problems.append("celery broker and result backend must be configured")
        if self.graphql_ide_enabled:
            problems.append("GraphQL IDE must be disabled")
        if not self.graphql_trusted_documents_only:
            problems.append("trusted documents mode must be enabled")
        if not self.graphql_require_operation_name:
            problems.append("anonymous operations must be rejected")
        if not self.refresh_cookie_secure:
            problems.append("refresh cookie must be Secure")
        if problems:
            raise ValueError(f"unsafe {self.environment} configuration: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
