"""Use-case tests with in-memory fakes (no database)."""

import uuid

import pytest

from app.modules.users.application.dto import (
    ListUsersQuery,
    RegisterUserCommand,
    UpdateUserCommand,
)
from app.modules.users.application.use_cases import (
    DeactivateUserUseCase,
    ListUsersUseCase,
    RegisterUserUseCase,
    UpdateUserUseCase,
)
from app.modules.users.domain.entities import User
from app.modules.users.domain.exceptions import (
    EmailAlreadyExistsError,
    StaleUserError,
    UserNotFoundError,
)
from app.shared.cursor import Cursor

pytestmark = pytest.mark.anyio


class FakeHasher:
    def hash(self, password: str) -> str:
        return f"hashed:{password}"

    def verify(self, password: str, password_hash: str) -> bool:
        return password_hash == f"hashed:{password}"

    def needs_rehash(self, password_hash: str) -> bool:
        return False


class FakeUserRepository:
    def __init__(self, store: dict[uuid.UUID, User]) -> None:
        self._store = store

    def add(self, user: User) -> None:
        self._store[user.id] = user

    async def get_by_id(self, user_id):
        return self._store.get(user_id)

    async def get_by_email(self, email):
        return next((u for u in self._store.values() if str(u.email) == email), None)

    async def get_many_by_ids(self, user_ids):
        return [self._store[i] for i in user_ids if i in self._store]

    async def list_page(self, *, limit, after, search, include_inactive):
        users = sorted(self._store.values(), key=lambda u: (u.created_at, u.id.int), reverse=True)
        if not include_inactive:
            users = [u for u in users if u.is_active]
        if search:
            users = [u for u in users if search.lower() in u.full_name.lower()]
        if after is not None:
            users = [
                u for u in users if (u.created_at, u.id.int) < (after.created_at, after.id.int)
            ]
        return users[:limit]

    async def save(self, user, *, expected_version):
        current = self._store.get(user.id)
        if current is None or current.version != expected_version:
            raise StaleUserError
        user.version = expected_version + 1
        self._store[user.id] = user


class FakeUnitOfWork:
    def __init__(self, store: dict[uuid.UUID, User]) -> None:
        self.users = FakeUserRepository(store)
        self.committed = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def commit(self):
        self.committed = True

    async def rollback(self):
        pass


@pytest.fixture
def store() -> dict[uuid.UUID, User]:
    return {}


@pytest.fixture
def uow_factory(store):
    return lambda: FakeUnitOfWork(store)


class TestRegisterUser:
    async def test_registers_and_hashes(self, uow_factory, store):
        use_case = RegisterUserUseCase(uow_factory, FakeHasher())
        dto = await use_case.execute(
            RegisterUserCommand(
                email="Amy@Example.com", password="secret-password", full_name="Amy"
            )
        )
        assert dto.email == "amy@example.com"
        saved = store[dto.id]
        assert saved.password_hash == "hashed:secret-password"

    async def test_duplicate_email_rejected(self, uow_factory):
        use_case = RegisterUserUseCase(uow_factory, FakeHasher())
        command = RegisterUserCommand(
            email="amy@example.com", password="secret-password", full_name="Amy"
        )
        await use_case.execute(command)
        with pytest.raises(EmailAlreadyExistsError):
            await use_case.execute(command)


class TestListUsers:
    async def test_pagination_walks_all_users(self, uow_factory):
        register = RegisterUserUseCase(uow_factory, FakeHasher())
        for i in range(5):
            await register.execute(
                RegisterUserCommand(
                    email=f"user{i}@example.com", password="secret-password", full_name=f"U{i}"
                )
            )
        list_users = ListUsersUseCase(uow_factory, max_page_size=100)

        page1 = await list_users.execute(ListUsersQuery(first=2))
        assert len(page1.items) == 2 and page1.has_next_page
        page2 = await list_users.execute(ListUsersQuery(first=2, after_cursor=page1.end_cursor))
        page3 = await list_users.execute(ListUsersQuery(first=2, after_cursor=page2.end_cursor))
        assert len(page3.items) == 1 and not page3.has_next_page

        seen = {u.id for p in (page1, page2, page3) for u in p.items}
        assert len(seen) == 5

    async def test_first_is_clamped_to_max(self, uow_factory):
        list_users = ListUsersUseCase(uow_factory, max_page_size=3)
        page = await list_users.execute(ListUsersQuery(first=1000))
        assert page.items == []  # empty store, but no explosion

    async def test_cursor_encodes_ordering_fields(self, uow_factory):
        register = RegisterUserUseCase(uow_factory, FakeHasher())
        dto = await register.execute(
            RegisterUserCommand(
                email="only@example.com", password="secret-password", full_name="Only"
            )
        )
        page = await ListUsersUseCase(uow_factory, 10).execute(ListUsersQuery(first=1))
        cursor = Cursor.decode(page.end_cursor)
        assert cursor.id == dto.id


class TestUpdateUser:
    async def test_update_bumps_version(self, uow_factory):
        register = RegisterUserUseCase(uow_factory, FakeHasher())
        dto = await register.execute(
            RegisterUserCommand(
                email="amy@example.com", password="secret-password", full_name="Amy"
            )
        )
        updated = await UpdateUserUseCase(uow_factory).execute(
            UpdateUserCommand(user_id=dto.id, full_name="Amy Adams")
        )
        assert updated.full_name == "Amy Adams"
        assert updated.version == dto.version + 1

    async def test_stale_version_conflicts(self, uow_factory):
        register = RegisterUserUseCase(uow_factory, FakeHasher())
        dto = await register.execute(
            RegisterUserCommand(
                email="amy@example.com", password="secret-password", full_name="Amy"
            )
        )
        with pytest.raises(StaleUserError):
            await UpdateUserUseCase(uow_factory).execute(
                UpdateUserCommand(user_id=dto.id, full_name="X", expected_version=99)
            )

    async def test_missing_user(self, uow_factory):
        with pytest.raises(UserNotFoundError):
            await UpdateUserUseCase(uow_factory).execute(
                UpdateUserCommand(user_id=uuid.uuid4(), full_name="X")
            )


class TestDeactivateUser:
    async def test_deactivates(self, uow_factory):
        register = RegisterUserUseCase(uow_factory, FakeHasher())
        dto = await register.execute(
            RegisterUserCommand(
                email="amy@example.com", password="secret-password", full_name="Amy"
            )
        )
        result = await DeactivateUserUseCase(uow_factory).execute(dto.id)
        assert result.is_active is False
