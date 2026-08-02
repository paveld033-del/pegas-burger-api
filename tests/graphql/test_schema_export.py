"""Schema composition and SDL determinism (no database required)."""

from pathlib import Path

from app.graphql.export_schema import render_sdl
from app.graphql.schema import build_schema
from tests.conftest import make_test_settings


def test_sdl_is_deterministic():
    assert render_sdl() == render_sdl()


def test_committed_sdl_matches_code():
    committed = Path("schema/schema.graphql").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert committed == render_sdl(), (
        "schema/schema.graphql is stale — run: "
        "uv run python -m app.graphql.export_schema schema/schema.graphql"
    )


def test_schema_exposes_required_contract():
    sdl = render_sdl()
    for required in (
        "currentUser: User",
        "user(id: ID!): User",
        "users(",
        "registerUser(input: RegisterUserInput!): RegisterUserPayload!",
        "login(input: LoginInput!): LoginPayload!",
        "refreshSession: RefreshSessionPayload!",
        "logout: LogoutPayload!",
        "updateCurrentUser(input: UpdateUserInput!): UpdateUserPayload!",
        "deactivateCurrentUser: DeactivateUserPayload!",
        "type PageInfo",
        "type UserConnection",
        "type UserEdge",
        "type UserError",
    ):
        assert required in sdl, f"missing from SDL: {required}"


def test_runtime_schema_builds_with_all_extensions():
    schema = build_schema(make_test_settings(), known_operations=frozenset({"CurrentUser"}))
    assert schema.query is not None
