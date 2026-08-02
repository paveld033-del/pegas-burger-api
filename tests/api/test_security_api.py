"""Security behaviour of the live API: limits, masking, production toggles."""

import httpx
import pytest
from asgi_lifespan import LifespanManager

from app.main import create_app
from tests.conftest import gql, make_test_settings

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def make_client_for(settings):
    app = create_app(settings)
    manager = LifespanManager(app)
    await manager.__aenter__()
    transport = httpx.ASGITransport(app=app)
    client = httpx.AsyncClient(transport=transport, base_url="http://localhost")
    return app, manager, client


@pytest.fixture
async def hardened(migrated_database, clean_tables):
    """App configured like production (IDE off, introspection off, named ops)."""
    settings = make_test_settings(
        graphql_ide_enabled=False,
        graphql_allow_introspection=False,
        graphql_require_operation_name=True,
    )
    _app, manager, client = await make_client_for(settings)
    yield client
    await client.aclose()
    await manager.__aexit__(None, None, None)


async def test_query_depth_limit(client):
    deep = "query Deep { currentUser " + "{ sessions " * 11 + "{ id }" + " }" * 11 + " }"
    response = await client.post("/graphql", json={"query": deep})
    errors = response.json()["errors"]
    assert any("deep" in e["message"].lower() for e in errors)


async def test_alias_amplification_rejected(client):
    aliases = " ".join(f"a{i}: currentUser {{ id }}" for i in range(11))
    response = await gql(client, f"query Aliases {{ {aliases} }}")
    errors = response.json()["errors"]
    assert any("alias" in e["message"].lower() for e in errors)


async def test_token_flood_rejected(client):
    fields = " ".join(f"f{i}: __typename" for i in range(600))
    response = await gql(client, f"query Tokens {{ {fields} }}")
    assert response.json().get("errors")


async def test_root_field_limit(client):
    fields = " ".join(f"r{i}: currentUser {{ id }}" for i in range(9)) + " __typename x: __typename"
    response = await gql(client, f"query Roots {{ {fields} }}")
    errors = response.json()["errors"]
    assert any(e["extensions"].get("code") == "QUERY_TOO_COMPLEX" for e in errors)


async def test_internal_errors_are_masked_with_request_id(client, monkeypatch):
    from app.modules.users.application import use_cases

    async def explode(self, user_id):
        raise RuntimeError("secret database hostname leaked!")

    monkeypatch.setattr(use_cases.GetUserUseCase, "execute", explode)
    from tests.conftest import login_user, register_user

    await register_user(client)
    token, _ = await login_user(client)
    response = await gql(client, "query CurrentUser { currentUser { id } }", token=token)
    error = response.json()["errors"][0]
    assert error["message"] == "Internal server error"
    assert "secret" not in str(response.json())
    assert error["extensions"]["code"] == "INTERNAL_ERROR"
    assert error["extensions"]["requestId"]


async def test_introspection_disabled_in_hardened_mode(hardened):
    response = await gql(hardened, "query Introspect { __schema { types { name } } }")
    errors = response.json()["errors"]
    assert errors and "introspection" in errors[0]["message"].lower()


async def test_ide_disabled_in_hardened_mode(hardened):
    response = await hardened.get("/graphql", headers={"accept": "text/html"})
    assert response.status_code != 200 or "graphiql" not in response.text.lower()


async def test_anonymous_operations_rejected_in_hardened_mode(hardened):
    response = await hardened.post("/graphql", json={"query": "{ currentUser { id } }"})
    errors = response.json()["errors"]
    assert any("anonymous" in e["message"].lower() for e in errors)


async def test_mutation_via_get_is_impossible(client):
    response = await client.get(
        "/graphql",
        params={"query": "mutation Evil { deactivateCurrentUser { errors { code } } }"},
    )
    assert response.status_code in (400, 404, 405)


async def test_introspection_allowed_in_dev_mode(client):
    response = await gql(client, "query Introspect { __schema { queryType { name } } }")
    assert response.json()["data"]["__schema"]["queryType"]["name"] == "Query"


async def test_secrets_never_appear_in_error_responses(client):
    from tests.conftest import register_user

    await register_user(client)
    response = await gql(
        client,
        """
        mutation Login($input: LoginInput!) {
          login(input: $input) { accessToken errors { code message } }
        }
        """,
        {"input": {"email": "alice@example.com", "password": "wrong-password-x"}},
    )
    text = response.text.lower()
    assert "argon2" not in text
    assert "traceback" not in text
    assert "wrong-password-x" not in text
