"""Structured logging + Prometheus metrics per GraphQL operation.

Never logs the raw query document or variables — they may contain personal
data or secrets.  Metric label cardinality is bounded by collapsing unknown
operation names to "other".
"""

import contextlib
import time
from collections.abc import Iterator

from strawberry.extensions import SchemaExtension

from app.core.logging import get_logger
from app.core.metrics import GRAPHQL_DURATION, GRAPHQL_OPERATIONS

logger = get_logger("graphql")


class OperationLoggingExtension(SchemaExtension):
    def __init__(self, *, known_operations: frozenset[str], slow_ms: int) -> None:
        self._known_operations = known_operations
        self._slow_ms = slow_ms

    def on_operation(self) -> Iterator[None]:
        started = time.perf_counter()
        yield
        duration_ms = (time.perf_counter() - started) * 1000

        ctx = self.execution_context
        operation_name = ctx.operation_name or "anonymous"
        operation_type = "unknown"
        with contextlib.suppress(RuntimeError):  # document never parsed
            operation_type = ctx.operation_type.name.lower()

        errors = ctx.result.errors if ctx.result else None
        status = "error" if errors else "success"

        metric_name = (
            operation_name
            if operation_name in self._known_operations or not self._known_operations
            else "other"
        )
        GRAPHQL_OPERATIONS.labels(metric_name, operation_type, status).inc()
        GRAPHQL_DURATION.labels(metric_name, operation_type).observe(duration_ms / 1000)

        log = logger.bind(
            operation_name=operation_name,
            operation_type=operation_type,
            duration_ms=round(duration_ms, 2),
            error_count=len(errors) if errors else 0,
        )
        if errors:
            codes = [(e.extensions or {}).get("code", "INTERNAL_ERROR") for e in errors]
            log.warning("graphql_operation_failed", error_codes=codes)
        elif duration_ms >= self._slow_ms:
            log.warning("graphql_operation_slow")
        else:
            log.info("graphql_operation")
