"""Mask unexpected errors with a correlation ID.

Expected errors (our safe ``extensions.code`` values) pass through
unchanged.  Anything else — a bug, an infrastructure failure — is logged
with full details server-side and replaced by a generic INTERNAL_ERROR
carrying the request ID so users can reference it in support requests.
"""

from collections.abc import Iterator

from strawberry.extensions import SchemaExtension

from app.core.logging import get_logger
from app.graphql import errors as codes
from graphql import GraphQLError

logger = get_logger("graphql.errors")

_SAFE_CODES = frozenset(
    {
        codes.UNAUTHENTICATED,
        codes.FORBIDDEN,
        codes.NOT_FOUND,
        codes.VALIDATION_ERROR,
        codes.CONFLICT,
        codes.RATE_LIMITED,
        codes.QUERY_TOO_COMPLEX,
        codes.OPERATION_TIMEOUT,
        codes.UNKNOWN_OPERATION,
    }
)


class ErrorMaskingExtension(SchemaExtension):
    def on_operation(self) -> Iterator[None]:
        yield
        ctx = self.execution_context
        result = ctx.result
        if result is None or not result.errors:
            return

        request_id = getattr(ctx.context, "request_id", "unknown")
        masked: list[GraphQLError] = []
        for error in result.errors:
            code = (error.extensions or {}).get("code")
            is_validation = error.original_error is None  # parse/validation errors
            if is_validation or code in _SAFE_CODES:
                masked.append(error)
                continue
            logger.exception(
                "unexpected_graphql_error",
                request_id=request_id,
                operation_name=ctx.operation_name or "anonymous",
                exc_info=error.original_error,
            )
            masked.append(
                GraphQLError(
                    "Internal server error",
                    path=error.path,
                    extensions={"code": codes.INTERNAL_ERROR, "requestId": request_id},
                )
            )
        result.errors = masked
