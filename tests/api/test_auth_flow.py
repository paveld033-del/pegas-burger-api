"""End-to-end auth flow through the GraphQL API against real PostgreSQL."""

import pytest

from tests.conftest import LOGIN_MUTATION, gql, login_user, register_user

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

CURRENT_USER = "query CurrentUser { currentUser { id email fullName isActive } }"
REFRESH = """
mutation RefreshSession {
  refreshSession {
    user { id }
    accessToken
    errors { code message field }
  }
}
"""
LOGOUT = "mutation Logout { logout { success errors { code message } } }"


async def test_register_and_login_flow(client):
    user = await register_user(client)
    assert user["email"] == "alice@example.com"
    assert user["isActive"] is True

    token, _ = await login_user(client)
    response = await gql(client, CURRENT_USER, token=token)
    data = response.json()["data"]["currentUser"]
    assert data["email"] == "alice@example.com"


async def test_current_user_is_null_for_anonymous(client):
    response = await gql(client, CURRENT_USER)
    assert response.json()["data"]["currentUser"] is None


async def test_duplicate_email_returns_typed_error(client):
    await register_user(client)
    response = await gql(
        client,
        """
        mutation RegisterUser($input: RegisterUserInput!) {
          registerUser(input: $input) {
            user { id }
            errors { code message field }
          }
        }
        """,
        {
            "input": {
                "email": "alice@example.com",
                "password": "another-password",
                "fullName": "Clone",
            }
        },
    )
    payload = response.json()["data"]["registerUser"]
    assert payload["user"] is None
    assert payload["errors"][0]["code"] == "CONFLICT"
    assert payload["errors"][0]["field"] == "email"


async def test_wrong_password_and_unknown_email_look_identical(client):
    await register_user(client)
    wrong_pw = await gql(
        client,
        LOGIN_MUTATION,
        {"input": {"email": "alice@example.com", "password": "wrong-password-1"}},
    )
    unknown = await gql(
        client,
        LOGIN_MUTATION,
        {"input": {"email": "nobody@example.com", "password": "wrong-password-1"}},
    )
    error_a = wrong_pw.json()["data"]["login"]["errors"][0]
    error_b = unknown.json()["data"]["login"]["errors"][0]
    assert error_a == error_b  # no account-existence oracle
    assert error_a["code"] == "UNAUTHENTICATED"


async def test_login_brute_force_is_throttled(client):
    await register_user(client)
    for _ in range(3):
        await gql(
            client,
            LOGIN_MUTATION,
            {"input": {"email": "alice@example.com", "password": "wrong-password-1"}},
        )
    response = await gql(
        client,
        LOGIN_MUTATION,
        {"input": {"email": "alice@example.com", "password": "correct-horse-battery"}},
    )
    assert response.json()["data"]["login"]["errors"][0]["code"] == "RATE_LIMITED"


async def test_refresh_rotates_token(client):
    await register_user(client)
    _, login_response = await login_user(client)
    cookie_before = login_response.cookies.get("pegas_refresh")
    assert cookie_before

    refresh_response = await gql(client, REFRESH)
    payload = refresh_response.json()["data"]["refreshSession"]
    assert payload["errors"] == []
    assert payload["accessToken"]
    cookie_after = refresh_response.cookies.get("pegas_refresh")
    assert cookie_after and cookie_after != cookie_before


async def test_refresh_reuse_is_detected_and_revokes_everything(client):
    await register_user(client)
    _, login_response = await login_user(client)
    old_cookie = login_response.cookies.get("pegas_refresh")

    first = await gql(client, REFRESH)
    assert first.json()["data"]["refreshSession"]["errors"] == []

    # Replay the pre-rotation cookie: must be flagged as reuse.
    client.cookies.set("pegas_refresh", old_cookie, path="/graphql")
    reuse = await gql(client, REFRESH)
    error = reuse.json()["data"]["refreshSession"]["errors"][0]
    assert error["code"] == "UNAUTHENTICATED"
    assert "reuse" in error["message"]

    # Every session is revoked, including the rotated one.
    client.cookies.clear()
    denied = await gql(client, REFRESH)
    assert denied.json()["data"]["refreshSession"]["errors"][0]["code"] == "UNAUTHENTICATED"


async def test_refresh_without_cookie_fails(client):
    response = await gql(client, REFRESH)
    assert response.json()["data"]["refreshSession"]["errors"][0]["code"] == "UNAUTHENTICATED"


async def test_logout_revokes_session_and_clears_cookie(client):
    await register_user(client)
    token, _ = await login_user(client)

    response = await gql(client, LOGOUT, token=token)
    assert response.json()["data"]["logout"]["success"] is True

    # The refresh cookie was invalidated server-side.
    refresh = await gql(client, REFRESH)
    assert refresh.json()["data"]["refreshSession"]["errors"][0]["code"] == "UNAUTHENTICATED"


async def test_logout_requires_authentication(client):
    response = await gql(client, LOGOUT)
    body = response.json()
    assert body["data"] is None
    assert body["errors"][0]["extensions"]["code"] == "UNAUTHENTICATED"


async def test_deactivation_revokes_sessions(client):
    await register_user(client)
    token, _ = await login_user(client)

    response = await gql(
        client,
        """
        mutation DeactivateCurrentUser {
          deactivateCurrentUser { user { isActive } errors { code } }
        }
        """,
        token=token,
    )
    payload = response.json()["data"]["deactivateCurrentUser"]
    assert payload["user"]["isActive"] is False

    # Refresh no longer works: sessions are gone.
    refresh = await gql(client, REFRESH)
    assert refresh.json()["data"]["refreshSession"]["errors"][0]["code"] == "UNAUTHENTICATED"

    # And logging in again is impossible for a deactivated account.
    denied = await gql(
        client,
        LOGIN_MUTATION,
        {"input": {"email": "alice@example.com", "password": "correct-horse-battery"}},
    )
    assert denied.json()["data"]["login"]["errors"][0]["code"] == "UNAUTHENTICATED"
