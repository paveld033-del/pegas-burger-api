"""Infrastructure endpoints: liveness, readiness, metrics.

Plain HTTP on purpose — Docker healthchecks, Traefik and Prometheus must not
depend on the GraphQL layer being healthy.
"""

from fastapi import APIRouter, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.core.db import Database
from app.core.logging import get_logger
from app.core.metrics import DB_POOL_CHECKED_OUT, DB_POOL_SIZE

logger = get_logger("health")


def build_health_router(database: Database, *, version: str, git_sha: str) -> APIRouter:
    router = APIRouter()

    @router.get("/health/live", include_in_schema=False)
    async def live() -> dict[str, str]:
        return {"status": "alive", "version": version, "gitSha": git_sha}

    @router.get("/health/ready", include_in_schema=False)
    async def ready(response: Response) -> dict[str, str]:
        try:
            await database.ping()
        except Exception:
            logger.exception("readiness_check_failed", dependency="postgresql")
            response.status_code = 503
            return {"status": "unavailable", "postgresql": "down"}
        return {"status": "ready", "postgresql": "up", "version": version, "gitSha": git_sha}

    @router.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        pool = database.pool_status()
        DB_POOL_SIZE.set(pool["size"])
        DB_POOL_CHECKED_OUT.set(pool["checked_out"])
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return router
