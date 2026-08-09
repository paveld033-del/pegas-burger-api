"""Infrastructure endpoints: liveness, readiness, metrics.

Plain HTTP on purpose — Docker healthchecks, Traefik and Prometheus must not
depend on the GraphQL layer being healthy.
"""

from typing import TYPE_CHECKING, cast

from fastapi import APIRouter, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from redis.asyncio import Redis

from app.core.db import Database
from app.core.logging import get_logger
from app.core.metrics import CELERY_QUEUE_DEPTH, DB_POOL_CHECKED_OUT, DB_POOL_SIZE

if TYPE_CHECKING:
    from collections.abc import Awaitable

logger = get_logger("health")


def build_health_router(
    database: Database, *, version: str, git_sha: str, redis: Redis | None = None
) -> APIRouter:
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
        if redis is not None:
            try:
                await redis.ping()
            except Exception:
                logger.exception("readiness_check_failed", dependency="redis")
                response.status_code = 503
                return {"status": "unavailable", "postgresql": "up", "redis": "down"}
        return {
            "status": "ready",
            "postgresql": "up",
            "redis": "up" if redis is not None else "not_configured",
            "version": version,
            "gitSha": git_sha,
        }

    @router.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        pool = database.pool_status()
        DB_POOL_SIZE.set(pool["size"])
        DB_POOL_CHECKED_OUT.set(pool["checked_out"])
        if redis is not None:
            try:
                # The default Celery queue is a Redis list. Active/unacked
                # tasks are deliberately excluded and come from Flower.
                queue_depth = await cast("Awaitable[int]", redis.llen("celery"))
                CELERY_QUEUE_DEPTH.labels(queue="celery").set(queue_depth)
            except Exception:
                logger.warning("queue_depth_collection_failed")
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return router
