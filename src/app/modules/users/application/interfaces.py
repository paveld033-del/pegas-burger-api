"""Ports required by users use cases. Implemented by infrastructure."""

import uuid
from collections.abc import Sequence
from types import TracebackType
from typing import Protocol

from app.modules.users.domain.entities import User
from app.shared.cursor import Cursor


class UserRepository(Protocol):
    def add(self, user: User) -> None: ...

    async def get_by_id(self, user_id: uuid.UUID) -> User | None: ...

    async def get_by_email(self, email: str) -> User | None: ...

    async def get_many_by_ids(self, user_ids: Sequence[uuid.UUID]) -> list[User]: ...

    async def list_page(
        self,
        *,
        limit: int,
        after: Cursor | None,
        search: str | None,
        include_inactive: bool,
    ) -> list[User]: ...

    async def save(self, user: User, *, expected_version: int) -> None:
        """Persist changes with optimistic locking; raises StaleUserError."""
        ...


class UsersUnitOfWork(Protocol):
    """Transaction boundary for users use cases."""

    users: UserRepository

    async def __aenter__(self) -> UsersUnitOfWork: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...


class UsersUnitOfWorkFactory(Protocol):
    def __call__(self) -> UsersUnitOfWork: ...
