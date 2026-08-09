"""Application factory.

Run with:  uvicorn app.main:create_app --factory
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from redis.asyncio import Redis, from_url

from app.bootstrap import Container
from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.health import build_health_router
from app.core.http import install_http_middleware
from app.core.logging import configure_logging, get_logger
from app.core.sentry import setup_sentry
from app.core.telemetry import setup_telemetry
from app.graphql.guard import GraphQLGuardMiddleware
from app.graphql.operation_registry import OperationRegistry
from app.graphql.router import build_graphql_router

logger = get_logger("main")


def _load_operation_registry(settings: Settings) -> OperationRegistry:
    manifest = Path(settings.graphql_operations_manifest)
    if manifest.exists():
        registry = OperationRegistry.load(manifest)
        logger.info("trusted_operations_loaded", count=len(registry))
        return registry
    if settings.graphql_trusted_documents_only:
        raise RuntimeError(f"trusted-documents mode requires a manifest at {manifest}, none found")
    return OperationRegistry.empty()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(
        level=settings.log_level,
        json_output=settings.log_json,
        service=settings.app_name,
        environment=settings.environment,
    )

    database = Database(settings)
    redis: Redis | None = (
        from_url(settings.redis_url)  # type: ignore[no-untyped-call]
        if settings.redis_url
        else None
    )
    container = Container(settings=settings, database=database, redis=redis)
    registry = _load_operation_registry(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # One pooled outbound HTTP client per process, with strict timeouts.
        app.state.http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(5.0, connect=2.0),
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
        )
        logger.info(
            "application_started",
            environment=settings.environment,
            version=settings.app_version,
            git_sha=settings.git_sha,
        )
        try:
            yield
        finally:
            await app.state.http_client.aclose()
            await database.dispose()
            if redis is not None:
                await redis.aclose()
            logger.info("application_stopped")

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
        # The business API is GraphQL; OpenAPI would only document health
        # endpoints. Disabled outside development to reduce surface.
        openapi_url="/openapi.json" if settings.environment == "development" else None,
        docs_url="/docs" if settings.environment == "development" else None,
        redoc_url=None,
    )

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=settings.cors_allow_credentials,
            allow_methods=["POST", "GET", "OPTIONS"],
            allow_headers=["authorization", "content-type", "x-request-id"],
        )
    install_http_middleware(app)

    app.include_router(
        build_health_router(
            database,
            version=settings.app_version,
            git_sha=settings.git_sha,
            redis=redis,
        )
    )
    app.include_router(build_graphql_router(container, known_operations=registry.known_names))

    # Pure-ASGI guard wraps the whole app but only intercepts POST /graphql.
    app.add_middleware(GraphQLGuardMiddleware, settings=settings, registry=registry)

    setup_telemetry(app, settings, database)
    setup_sentry(settings)

    app.state.container = container
    return app
