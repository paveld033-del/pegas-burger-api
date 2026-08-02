"""ASGI guard in front of the GraphQL endpoint.

Runs before Strawberry ever parses the request and enforces, in order:

1. request body size limit;
2. no request batching (JSON arrays are rejected);
3. trusted-documents resolution (production accepts only known hashes);
4. heuristic cost limit, with a stricter budget for anonymous requests;
5. a hard wall-clock timeout for the whole operation.

Implemented as pure ASGI (framework-agnostic) so it survives Strawberry
internal refactors and is trivially unit-testable.
"""

import asyncio
import json
from typing import Any

from app.core.config import Settings
from app.graphql.complexity import CostSettings, estimate_cost
from app.graphql.errors import (
    OPERATION_TIMEOUT,
    QUERY_TOO_COMPLEX,
    UNKNOWN_OPERATION,
    VALIDATION_ERROR,
)
from app.graphql.operation_registry import OperationRegistry
from graphql import GraphQLSyntaxError, parse

Scope = dict[str, Any]
Message = dict[str, Any]


def _error_response(status: int, code: str, message: str) -> tuple[int, bytes]:
    body = json.dumps(
        {"data": None, "errors": [{"message": message, "extensions": {"code": code}}]}
    )
    return status, body.encode()


class GraphQLGuardMiddleware:
    def __init__(
        self,
        app: Any,
        settings: Settings,
        registry: OperationRegistry,
        path: str = "/graphql",
    ) -> None:
        self._app = app
        self._settings = settings
        self._registry = registry
        self._path = path
        self._cost_settings = CostSettings(
            default_page_size=settings.graphql_default_page_size,
            max_page_size=settings.graphql_max_page_size,
        )

    async def __call__(self, scope: Scope, receive: Any, send: Any) -> None:
        if (
            scope["type"] != "http"
            or scope["path"].rstrip("/") != self._path
            or scope["method"] != "POST"
        ):
            await self._app(scope, receive, send)
            return

        body, too_large = await self._read_body(receive)
        if too_large:
            await self._reject(
                send, *_error_response(413, VALIDATION_ERROR, "request body too large")
            )
            return

        try:
            payload = json.loads(body or b"{}")
        except ValueError:
            await self._reject(
                send, *_error_response(400, VALIDATION_ERROR, "request body is not valid JSON")
            )
            return

        if isinstance(payload, list):
            await self._reject(
                send,
                *_error_response(400, VALIDATION_ERROR, "request batching is not supported"),
            )
            return
        if not isinstance(payload, dict):
            await self._reject(
                send, *_error_response(400, VALIDATION_ERROR, "malformed GraphQL request")
            )
            return

        resolved = self._resolve_trusted_document(payload)
        if resolved is not None:
            status, error_body = resolved
            await self._reject(send, status, error_body)
            return

        rejection = self._check_cost(scope, payload)
        if rejection is not None:
            status, error_body = rejection
            await self._reject(send, status, error_body)
            return

        new_body = json.dumps(payload).encode()
        await self._call_with_timeout(scope, send, new_body)

    # ------------------------------------------------------------------
    async def _read_body(self, receive: Any) -> tuple[bytes, bool]:
        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            chunk = message.get("body", b"")
            total += len(chunk)
            if total > self._settings.graphql_max_body_bytes:
                return b"", True
            chunks.append(chunk)
            if not message.get("more_body"):
                return b"".join(chunks), False

    def _resolve_trusted_document(self, payload: dict[str, Any]) -> tuple[int, bytes] | None:
        """Swap a persisted-document reference for its canonical text.

        Returns an error response when the request must be rejected,
        None when processing may continue (payload possibly rewritten).
        """
        sha256 = None
        extensions = payload.get("extensions")
        if isinstance(extensions, dict):
            persisted = extensions.get("persistedQuery")
            if isinstance(persisted, dict):
                sha256 = persisted.get("sha256Hash")
        document_id = payload.get("documentId")
        if isinstance(document_id, str) and ":" in document_id:
            # Relay-style "sha256:<hash>" document ids are also accepted.
            sha256 = document_id.split(":", 1)[1]

        if sha256 is not None:
            operation = self._registry.get(str(sha256))
            if operation is None:
                return _error_response(400, UNKNOWN_OPERATION, "unknown persisted operation")
            payload["query"] = operation.document
            return None

        if self._settings.graphql_trusted_documents_only:
            return _error_response(
                400,
                UNKNOWN_OPERATION,
                "only persisted operations are accepted; send a known sha256 hash",
            )
        return None

    def _check_cost(self, scope: Scope, payload: dict[str, Any]) -> tuple[int, bytes] | None:
        query = payload.get("query")
        if not isinstance(query, str) or not query.strip():
            return None  # let Strawberry produce the canonical error
        try:
            document = parse(query, max_tokens=self._settings.graphql_max_tokens)
        except GraphQLSyntaxError:
            return None  # Strawberry reports syntax errors consistently
        variables = payload.get("variables")
        cost = estimate_cost(
            document,
            variables if isinstance(variables, dict) else None,
            self._cost_settings,
            payload.get("operationName"),
        )
        limit = (
            self._settings.graphql_max_cost
            if self._has_authorization(scope)
            else self._settings.graphql_anonymous_max_cost
        )
        if cost > limit:
            return _error_response(
                400,
                QUERY_TOO_COMPLEX,
                f"operation cost {cost} exceeds the limit of {limit}",
            )
        return None

    @staticmethod
    def _has_authorization(scope: Scope) -> bool:
        return any(name == b"authorization" for name, _ in scope.get("headers", []))

    async def _call_with_timeout(self, scope: Scope, send: Any, body: bytes) -> None:
        replayed = False

        async def replay_receive() -> Message:
            nonlocal replayed
            if replayed:
                return {"type": "http.disconnect"}
            replayed = True
            return {"type": "http.request", "body": body, "more_body": False}

        response_started = False

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            async with asyncio.timeout(self._settings.graphql_operation_timeout_seconds):
                await self._app(scope, replay_receive, tracking_send)
        except TimeoutError:
            if response_started:
                raise
            await self._reject(
                send, *_error_response(504, OPERATION_TIMEOUT, "operation timed out")
            )

    @staticmethod
    async def _reject(send: Any, status: int, body: bytes) -> None:
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
