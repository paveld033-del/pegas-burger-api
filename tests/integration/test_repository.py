"""Repository + unit-of-work behaviour against real PostgreSQL."""

import uuid

import pytest

from app.bootstrap import SqlAlchemyUnitOfWork
from app.core.db import Database
from app.modules.users.domain.entities import User
from app.modules.users.domain.exceptions import EmailAlreadyExistsError, StaleUserError
from app.modules.users.domain.value_objects import Email
from app.shared.cursor import Cursor
from tests.conftest import make_test_settings

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


@pytest.fixture
async def database(migrated_database: str, clean_tables: None):
    db = Database(make_test_settings())
    yield db
    await db.dispose()


def make_user(email: str = "repo@example.com", name: str = "Repo User") -> User:
    return User.register(
        id=uuid.uuid7(), email=Email(email), password_hash="argon2-hash", full_name=name
    )


async def test_add_and_get_roundtrip(database: Database):
    user = make_user()
    async with SqlAlchemyUnitOfWork(database) as uow:
        uow.users.add(user)
        await uow.commit()
    async with SqlAlchemyUnitOfWork(database) as uow:
        loaded = await uow.users.get_by_id(user.id)
    assert loaded is not None
    assert str(loaded.email) == "repo@example.com"
    assert loaded.version == 1


async def test_duplicate_email_maps_to_domain_error(database: Database):
    async with SqlAlchemyUnitOfWork(database) as uow:
        uow.users.add(make_user())
        await uow.commit()
    async with SqlAlchemyUnitOfWork(database) as uow:
        uow.users.add(make_user(name="Duplicate"))
        with pytest.raises(EmailAlreadyExistsError):
            await uow.commit()


async def test_rollback_on_exception_discards_changes(database: Database):
    user = make_user()

    async def failing_unit_of_work() -> None:
        async with SqlAlchemyUnitOfWork(database) as uow:
            uow.users.add(user)
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        await failing_unit_of_work()
    async with SqlAlchemyUnitOfWork(database) as uow:
        assert await uow.users.get_by_id(user.id) is None


async def test_optimistic_locking_conflict(database: Database):
    user = make_user()
    async with SqlAlchemyUnitOfWork(database) as uow:
        uow.users.add(user)
        await uow.commit()

    async with SqlAlchemyUnitOfWork(database) as uow:
        first = await uow.users.get_by_id(user.id)
        assert first is not None
        first.rename("Winner")
        await uow.users.save(first, expected_version=1)
        await uow.commit()

    # A concurrent writer holding the stale version must fail.
    async with SqlAlchemyUnitOfWork(database) as uow:
        stale = make_user()
        stale.id = user.id
        stale.rename("Loser")
        with pytest.raises(StaleUserError):
            await uow.users.save(stale, expected_version=1)


async def test_keyset_pagination_is_stable(database: Database):
    async with SqlAlchemyUnitOfWork(database) as uow:
        for i in range(7):
            uow.users.add(make_user(email=f"page{i}@example.com", name=f"Page {i}"))
        await uow.commit()

    seen: list[str] = []
    after: Cursor | None = None
    async with SqlAlchemyUnitOfWork(database) as uow:
        while True:
            rows = await uow.users.list_page(
                limit=3, after=after, search=None, include_inactive=False
            )
            if not rows:
                break
            seen.extend(str(u.email) for u in rows)
            after = Cursor(created_at=rows[-1].created_at, id=rows[-1].id)
            if len(rows) < 3:
                break
    assert len(seen) == 7
    assert len(set(seen)) == 7


async def test_search_filters_by_name(database: Database):
    async with SqlAlchemyUnitOfWork(database) as uow:
        uow.users.add(make_user(email="anna@example.com", name="Anna Karenina"))
        uow.users.add(make_user(email="bob@example.com", name="Bob Marley"))
        await uow.commit()
    async with SqlAlchemyUnitOfWork(database) as uow:
        rows = await uow.users.list_page(
            limit=10, after=None, search="karen", include_inactive=False
        )
    assert [str(u.email) for u in rows] == ["anna@example.com"]
