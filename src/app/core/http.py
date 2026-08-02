"""Cross-cutting HTTP middleware: request ID, access log, metrics."""

import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from fastapi import FastAPI, Request, Response

from app.core.logging import get_logger
from app.core.metrics import HTTP_ACTIVE, HTTP_DURATION, HTTP_REQUESTS

logger = get_logger("http")

REQUEST_ID_HEADER = "x-request-id"


def install_http_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def observability_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get(REQUEST_ID_HEADER) or str(uuid.uuid4())
        request.state.request_id = request_id
        structlog.contextvars.bind_contextvars(request_id=request_id)
        started = time.perf_counter()
        HTTP_ACTIVE.inc()
        try:
            response = await call_next(request)
        finally:
            HTTP_ACTIVE.dec()
            structlog.contextvars.unbind_contextvars("request_id")

        duration = time.perf_counter() - started
        # Route template, never the raw path: bounded metric cardinality and
        # no user identifiers leaking into logs or labels.
        route = request.scope.get("route")
        route_template = getattr(route, "path", "unmatched")
        HTTP_REQUESTS.labels(request.method, route_template, str(response.status_code)).inc()
        HTTP_DURATION.labels(request.method, route_template).observe(duration)
        logger.info(
            "http_request",
            method=request.method,
            route=route_template,
            status=response.status_code,
            duration_ms=round(duration * 1000, 2),
            request_id=request_id,
        )
        response.headers[REQUEST_ID_HEADER] = request_id
        return response
