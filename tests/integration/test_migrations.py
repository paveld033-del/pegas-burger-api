"""Migration integrity: metadata matches migrations; downgrade works."""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_migrations_match_metadata(migrated_database: str):
    """After upgrading to head, autogenerate must find nothing to do."""
    from alembic.autogenerate import compare_metadata
    from alembic.runtime.migration import MigrationContext

    from app.core.db import Base
    from app.modules.auth.infrastructure import models as _a  # noqa: F401
    from app.modules.users.infrastructure import models as _u  # noqa: F401

    engine = create_async_engine(migrated_database)
    try:
        async with engine.connect() as conn:
            diffs = await conn.run_sync(
                lambda sync_conn: compare_metadata(
                    MigrationContext.configure(sync_conn, opts={"compare_type": True}),
                    Base.metadata,
                )
            )
    finally:
        await engine.dispose()
    assert diffs == [], f"metadata and migrations diverged: {diffs}"


async def test_expected_tables_exist(migrated_database: str):
    engine = create_async_engine(migrated_database)
    try:
        async with engine.connect() as conn:
            tables = await conn.run_sync(
                lambda sync_conn: set(inspect(sync_conn).get_table_names())
            )
    finally:
        await engine.dispose()
    assert {"users", "auth_sessions", "alembic_version"} <= tables


def test_downgrade_and_upgrade_cycle(migrated_database: str):
    config = Config("alembic.ini")
    command.downgrade(config, "base")
    command.upgrade(config, "head")
