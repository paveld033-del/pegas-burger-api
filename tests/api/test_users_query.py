"""Users queries: pagination, filtering, permissions, updates."""

import pytest

from tests.conftest import gql, login_user, register_user

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

USERS_CONNECTION = """
query UsersConnection($first: Int!, $after: String, $filter: UserFilterInput) {
  users(first: $first, after: $after, filter: $filter) {
    edges { cursor node { id email } }
    nodes { id }
    pageInfo { hasNextPage hasPreviousPage startCursor endCursor }
  }
}
"""

UPDATE_USER = """
mutation UpdateCurrentUser($input: UpdateUserInput!) {
  updateCurrentUser(input: $input) {
    user { id fullName version }
    errors { code message field }
  }
}
"""


async def seed_users(client, count: int) -> str:
    for i in range(count):
        await register_user(client, email=f"user{i}@example.com", full_name=f"User {i:02d}")
    token, _ = await login_user(client, email="user0@example.com")
    return token


async def test_users_requires_authentication(client):
    response = await gql(client, USERS_CONNECTION, {"first": 5})
    body = response.json()
    assert body["errors"][0]["extensions"]["code"] == "UNAUTHENTICATED"


async def test_forward_pagination_visits_every_user(client):
    token = await seed_users(client, 5)
    collected: list[str] = []
    after = None
    while True:
        response = await gql(client, USERS_CONNECTION, {"first": 2, "after": after}, token=token)
        connection = response.json()["data"]["users"]
        collected.extend(edge["node"]["email"] for edge in connection["edges"])
        if not connection["pageInfo"]["hasNextPage"]:
            break
        after = connection["pageInfo"]["endCursor"]
    assert len(collected) == 5
    assert len(set(collected)) == 5


async def test_invalid_cursor_is_a_validation_error(client):
    token = await seed_users(client, 1)
    response = await gql(
        client, USERS_CONNECTION, {"first": 2, "after": "garbage-cursor"}, token=token
    )
    body = response.json()
    assert body["errors"][0]["extensions"]["code"] == "VALIDATION_ERROR"


async def test_first_above_max_page_size_is_rejected(client):
    token = await seed_users(client, 1)
    # Minimal selection keeps the cost estimate under the budget so the
    # resolver's own page-size validation is what rejects the request.
    query = "query TooMany($first: Int!) { users(first: $first) { nodes { id } } }"
    response = await gql(client, query, {"first": 101}, token=token)
    body = response.json()
    assert body["errors"][0]["extensions"]["code"] == "VALIDATION_ERROR"


async def test_oversized_page_with_wide_selection_hits_cost_guard(client):
    token = await seed_users(client, 1)
    response = await gql(client, USERS_CONNECTION, {"first": 101}, token=token)
    body = response.json()
    assert body["errors"][0]["extensions"]["code"] == "QUERY_TOO_COMPLEX"


async def test_search_filter(client):
    token = await seed_users(client, 3)
    response = await gql(
        client,
        USERS_CONNECTION,
        {"first": 10, "filter": {"search": "User 01"}},
        token=token,
    )
    emails = [e["node"]["email"] for e in response.json()["data"]["users"]["edges"]]
    assert emails == ["user1@example.com"]


async def test_user_by_id_and_object_level_privacy(client):
    await register_user(client, email="a@example.com", full_name="Anna")
    b = await register_user(client, email="b@example.com", full_name="Ben")
    token, _ = await login_user(client, email="a@example.com")

    query = """
    query UserDetails($id: ID!) {
      user(id: $id) { id email sessions { id } }
    }
    """
    response = await gql(client, query, {"id": b["id"]}, token=token)
    body = response.json()
    # The user object is visible, but their sessions are not.
    assert body["data"]["user"]["email"] == "b@example.com"
    assert body["data"]["user"]["sessions"] is None
    assert body["errors"][0]["extensions"]["code"] == "FORBIDDEN"


async def test_own_sessions_are_visible(client):
    user = await register_user(client)
    token, _ = await login_user(client)
    response = await gql(
        client,
        "query UserDetails($id: ID!) { user(id: $id) { sessions { id isRevoked } } }",
        {"id": user["id"]},
        token=token,
    )
    sessions = response.json()["data"]["user"]["sessions"]
    assert len(sessions) == 1 and sessions[0]["isRevoked"] is False


async def test_update_current_user_with_optimistic_lock(client):
    user = await register_user(client)
    token, _ = await login_user(client)

    ok = await gql(
        client,
        UPDATE_USER,
        {"input": {"fullName": "Alice Renamed", "expectedVersion": user["version"]}},
        token=token,
    )
    payload = ok.json()["data"]["updateCurrentUser"]
    assert payload["errors"] == []
    assert payload["user"]["fullName"] == "Alice Renamed"
    assert payload["user"]["version"] == user["version"] + 1

    stale = await gql(
        client,
        UPDATE_USER,
        {"input": {"fullName": "Too Late", "expectedVersion": user["version"]}},
        token=token,
    )
    errors = stale.json()["data"]["updateCurrentUser"]["errors"]
    assert errors[0]["code"] == "CONFLICT"


async def test_concurrent_update_scenario(client):
    """Two clients read version 1; only the first write wins."""
    user = await register_user(client)
    token, _ = await login_user(client)
    version = user["version"]

    first = await gql(
        client,
        UPDATE_USER,
        {"input": {"fullName": "Writer One", "expectedVersion": version}},
        token=token,
    )
    assert first.json()["data"]["updateCurrentUser"]["errors"] == []

    second = await gql(
        client,
        UPDATE_USER,
        {"input": {"fullName": "Writer Two", "expectedVersion": version}},
        token=token,
    )
    assert second.json()["data"]["updateCurrentUser"]["errors"][0]["code"] == "CONFLICT"
