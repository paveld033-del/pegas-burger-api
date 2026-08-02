"""DataLoader batching: nested queries must not trigger N+1 SQL."""

import pytest
from sqlalchemy import event

from tests.conftest import gql, login_user, register_user

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


class QueryCounter:
    def __init__(self) -> None:
        self.statements: list[str] = []

    def __call__(self, conn, cursor, statement, parameters, context, executemany):
        self.statements.append(statement)


def count_queries(app):
    counter = QueryCounter()
    sync_engine = app.state.container.database.engine.sync_engine
    event.listen(sync_engine, "before_cursor_execute", counter)
    return counter, sync_engine


USERS_WITH_IDS = """
query UsersConnection($first: Int!) {
  users(first: $first) {
    nodes { id email fullName }
  }
}
"""


async def test_user_list_is_constant_queries(app, client):
    for i in range(8):
        await register_user(client, email=f"u{i}@example.com", full_name=f"U{i}")
    token, _ = await login_user(client, email="u0@example.com")

    counter, engine = count_queries(app)
    try:
        response = await gql(client, USERS_WITH_IDS, {"first": 8}, token=token)
    finally:
        event.remove(engine, "before_cursor_execute", counter)

    assert len(response.json()["data"]["users"]["nodes"]) == 8
    selects = [s for s in counter.statements if s.lstrip().upper().startswith("SELECT")]
    # 1 keyset page query, +1 principal lookup at most; never 1-per-row.
    assert len(selects) <= 3, f"expected constant query count, got {len(selects)}: {selects}"


async def test_batched_user_lookups_share_one_select(app, client):
    users = [
        await register_user(client, email=f"b{i}@example.com", full_name=f"B{i}") for i in range(4)
    ]
    token, _ = await login_user(client, email="b0@example.com")

    query = """
    query ManyUsers($a: ID!, $b: ID!, $c: ID!, $d: ID!) {
      a: user(id: $a) { id email }
      b: user(id: $b) { id email }
      c: user(id: $c) { id email }
      d: user(id: $d) { id email }
    }
    """
    counter, engine = count_queries(app)
    try:
        response = await gql(
            client,
            query,
            {"a": users[0]["id"], "b": users[1]["id"], "c": users[2]["id"], "d": users[3]["id"]},
            token=token,
        )
    finally:
        event.remove(engine, "before_cursor_execute", counter)

    data = response.json()["data"]
    assert {data["a"]["email"], data["d"]["email"]} == {"b0@example.com", "b3@example.com"}
    user_selects = [
        s
        for s in counter.statements
        if "FROM users" in s and s.lstrip().upper().startswith("SELECT")
    ]
    # All four aliased lookups collapse into a single IN (...) batch.
    assert len(user_selects) == 1, f"expected one batched select, got: {user_selects}"


async def test_loader_cache_is_request_scoped(app, client):
    """Two operations get fresh loaders — mutations can't poison later reads."""
    user = await register_user(client)
    token, _ = await login_user(client)

    q = "query UserById($id: ID!) { user(id: $id) { fullName } }"
    first = await gql(client, q, {"id": user["id"]}, token=token)
    assert first.json()["data"]["user"]["fullName"] == "Alice Example"

    await gql(
        client,
        """
        mutation UpdateCurrentUser($input: UpdateUserInput!) {
          updateCurrentUser(input: $input) { user { id } errors { code } }
        }
        """,
        {"input": {"fullName": "Alice Updated"}},
        token=token,
    )

    second = await gql(client, q, {"id": user["id"]}, token=token)
    assert second.json()["data"]["user"]["fullName"] == "Alice Updated"
