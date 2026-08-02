"""GraphQL guard middleware tests against a stub downstream app (no DB)."""

import asyncio
import hashlib
import json

import httpx
import pytest

from app.graphql.guard import GraphQLGuardMiddleware
from app.graphql.operation_registry import OperationRegistry, TrustedOperation
from tests.conftest import make_test_settings

pytestmark = pytest.mark.anyio

CURRENT_USER_DOC = "query CurrentUser {\n  currentUser {\n    id\n  }\n}\n"
CURRENT_USER_HASH = hashlib.sha256(CURRENT_USER_DOC.encode()).hexdigest()


def make_registry() -> OperationRegistry:
    return OperationRegistry(
        {
            CURRENT_USER_HASH: TrustedOperation(
                name="CurrentUser", document=CURRENT_USER_DOC, sha256=CURRENT_USER_HASH
            )
        }
    )


class EchoApp:
    """Downstream stub: echoes the (possibly rewritten) request body."""

    def __init__(self, delay: float = 0.0) -> None:
        self.delay = delay

    async def __call__(self, scope, receive, send):
        body = b""
        while True:
            message = await receive()
            body += message.get("body", b"")
            if not message.get("more_body"):
                break
        if self.delay:
            await asyncio.sleep(self.delay)
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": body})


def make_client(**settings_overrides) -> httpx.AsyncClient:
    delay = settings_overrides.pop("_delay", 0.0)
    app = GraphQLGuardMiddleware(
        EchoApp(delay=delay), make_test_settings(**settings_overrides), make_registry()
    )
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost")


async def test_passthrough_for_non_graphql_paths():
    async with make_client() as client:
        response = await client.post("/health/live", content=b"x")
        assert response.status_code == 200


async def test_batching_rejected():
    async with make_client() as client:
        response = await client.post("/graphql", json=[{"query": "query A { x }"}])
        assert response.status_code == 400
        assert response.json()["errors"][0]["extensions"]["code"] == "VALIDATION_ERROR"


async def test_malformed_json_rejected():
    async with make_client() as client:
        response = await client.post(
            "/graphql", content=b"{not json", headers={"content-type": "application/json"}
        )
        assert response.status_code == 400


async def test_oversized_body_rejected():
    async with make_client(graphql_max_body_bytes=64) as client:
        big_query = "query Big { " + "a " * 200 + "}"
        response = await client.post("/graphql", json={"query": big_query})
        assert response.status_code == 413


async def test_known_persisted_hash_is_rewritten():
    async with make_client() as client:
        response = await client.post(
            "/graphql",
            json={"extensions": {"persistedQuery": {"sha256Hash": CURRENT_USER_HASH}}},
        )
        assert response.status_code == 200
        assert json.loads(response.content)["query"] == CURRENT_USER_DOC


async def test_unknown_persisted_hash_rejected():
    async with make_client() as client:
        response = await client.post(
            "/graphql",
            json={"extensions": {"persistedQuery": {"sha256Hash": "0" * 64}}},
        )
        assert response.status_code == 400
        assert response.json()["errors"][0]["extensions"]["code"] == "UNKNOWN_OPERATION"


async def test_trusted_only_mode_rejects_raw_queries():
    async with make_client(graphql_trusted_documents_only=True) as client:
        response = await client.post(
            "/graphql", json={"query": "query CurrentUser { currentUser { id } }"}
        )
        assert response.status_code == 400
        assert response.json()["errors"][0]["extensions"]["code"] == "UNKNOWN_OPERATION"


async def test_trusted_only_mode_accepts_known_hash():
    async with make_client(graphql_trusted_documents_only=True) as client:
        response = await client.post(
            "/graphql",
            json={"extensions": {"persistedQuery": {"sha256Hash": CURRENT_USER_HASH}}},
        )
        assert response.status_code == 200


async def test_anonymous_cost_budget_is_stricter():
    query = "query Q { users(first: 100) { nodes { sessions { id } } } }"
    async with make_client() as client:
        anonymous = await client.post("/graphql", json={"query": query})
        assert anonymous.status_code == 400
        assert anonymous.json()["errors"][0]["extensions"]["code"] == "QUERY_TOO_COMPLEX"

        authenticated = await client.post(
            "/graphql",
            json={"query": query},
            headers={"authorization": "Bearer whatever"},
        )
        assert authenticated.status_code == 200


async def test_cost_limit_applies_to_authenticated_too():
    query = "query Q { users(first: 100) { nodes { sessions { " + "userAgent " * 20 + "} } } }"
    async with make_client() as client:
        response = await client.post(
            "/graphql", json={"query": query}, headers={"authorization": "Bearer t"}
        )
        assert response.status_code == 400
        assert response.json()["errors"][0]["extensions"]["code"] == "QUERY_TOO_COMPLEX"


async def test_operation_timeout():
    async with make_client(graphql_operation_timeout_seconds=0.05, _delay=0.5) as client:
        response = await client.post(
            "/graphql", json={"query": "query CurrentUser { currentUser { id } }"}
        )
        assert response.status_code == 504
        assert response.json()["errors"][0]["extensions"]["code"] == "OPERATION_TIMEOUT"
