"""Shared fixtures.

Unit tests run standalone.  Tests marked `integration` need PostgreSQL;
set TEST_DATABASE_URL or start one locally:

    docker run -d --name pegas-test-pg -e POSTGRES_USER=pegas \
      -e POSTGRES_PASSWORD=pegas -e POSTGRES_DB=pegas -p 5433:5432 postgres:17-alpine
"""

import asyncio
import os
import sys
from collections.abc import AsyncIterator

import httpx
import pytest
from asgi_lifespan import LifespanManager
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.main import create_app

# psycopg async requires a selector event loop on Windows (dev machines).
_LOOP_FACTORY = asyncio.SelectorEventLoop if sys.platform == "win32" else None

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://pegas:pegas@localhost:5433/pegas_test"
)
_ADMIN_URL = TEST_DATABASE_URL.rsplit("/", 1)[0] + "/postgres"
_TEST_DB_NAME = TEST_DATABASE_URL.rsplit("/", 1)[1]

TEST_JWT_KEY = "test-secret-key-0123456789abcdef-0123456789abcdef"


@pytest.fixture(scope="session")
def anyio_backend() -> tuple[str, dict[str, object]]:
    options: dict[str, object] = {}
    if _LOOP_FACTORY is not None:
        options["loop_factory"] = _LOOP_FACTORY
    return "asyncio", options


def make_test_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "environment": "test",
        "database_url": TEST_DATABASE_URL,
        "jwt_secret_keys": [TEST_JWT_KEY],
        "allowed_hosts": ["localhost", "testserver"],
        "log_json": False,
        "log_level": "WARNING",
        "refresh_cookie_secure": False,
        "graphql_operation_timeout_seconds": 5.0,
        "db_pool_size": 5,
        "login_max_attempts": 3,
        "login_attempt_window_seconds": 60,
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


@pytest.fixture
def settings() -> Settings:
    return make_test_settings()


# --------------------------------------------------------------------------
# Integration fixtures (PostgreSQL required)
# --------------------------------------------------------------------------


def _prepare_test_database() -> None:
    """Create the test database (if missing) and migrate it to head."""
    from alembic import command
    from alembic.config import Config

    async def _ensure_db() -> None:
        engine = create_async_engine(_ADMIN_URL, isolation_level="AUTOCOMMIT")
        async with engine.connect() as conn:
            exists = await conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": _TEST_DB_NAME},
            )
            if not exists:
                await conn.execute(text(f'CREATE DATABASE "{_TEST_DB_NAME}"'))
        await engine.dispose()

    with asyncio.Runner(loop_factory=_LOOP_FACTORY) as runner:
        runner.run(_ensure_db())
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(scope="session")
def migrated_database() -> str:
    try:
        _prepare_test_database()
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"PostgreSQL unavailable at {TEST_DATABASE_URL}: {exc}")
    return TEST_DATABASE_URL


@pytest.fixture
async def clean_tables(migrated_database: str) -> AsyncIterator[None]:
    yield
    engine = create_async_engine(migrated_database)
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE auth_sessions, users CASCADE"))
    await engine.dispose()


@pytest.fixture
async def app(migrated_database: str, clean_tables: None) -> AsyncIterator[FastAPI]:
    application = create_app(make_test_settings())
    async with LifespanManager(application):
        yield application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
        yield client


# --------------------------------------------------------------------------
# GraphQL helpers
# --------------------------------------------------------------------------

REGISTER_MUTATION = """
mutation RegisterUser($input: RegisterUserInput!) {
  registerUser(input: $input) {
    user { id email fullName isActive version }
    errors { code message field }
  }
}
"""

LOGIN_MUTATION = """
mutation Login($input: LoginInput!) {
  login(input: $input) {
    user { id email }
    accessToken
    errors { code message field }
  }
}
"""


async def gql(
    client: httpx.AsyncClient,
    query: str,
    variables: dict | None = None,
    *,
    token: str | None = None,
) -> httpx.Response:
    headers = {"authorization": f"Bearer {token}"} if token else {}
    return await client.post(
        "/graphql", json={"query": query, "variables": variables or {}}, headers=headers
    )


async def register_user(
    client: httpx.AsyncClient,
    email: str = "alice@example.com",
    password: str = "correct-horse-battery",
    full_name: str = "Alice Example",
) -> dict:
    response = await gql(
        client,
        REGISTER_MUTATION,
        {"input": {"email": email, "password": password, "fullName": full_name}},
    )
    payload = response.json()["data"]["registerUser"]
    assert payload["errors"] == [], payload["errors"]
    return payload["user"]


async def login_user(
    client: httpx.AsyncClient,
    email: str = "alice@example.com",
    password: str = "correct-horse-battery",
) -> tuple[str, httpx.Response]:
    response = await gql(client, LOGIN_MUTATION, {"input": {"email": email, "password": password}})
    payload = response.json()["data"]["login"]
    assert payload["errors"] == [], payload["errors"]
    return payload["accessToken"], response
