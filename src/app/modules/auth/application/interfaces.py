"""Ports required by auth use cases."""

import uuid
from types import TracebackType
from typing import Protocol

from app.modules.auth.domain.entities import AuthSession
from app.modules.users.application.interfaces import UserRepository


class AuthSessionRepository(Protocol):
    def add(self, session: AuthSession) -> None: ...

    async def get_by_token_hash(self, token_hash: str) -> AuthSession | None: ...

    async def get_by_id(self, session_id: uuid.UUID) -> AuthSession | None: ...

    async def list_by_user_id(self, user_id: uuid.UUID) -> list[AuthSession]: ...

    async def list_by_user_ids(
        self, user_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[AuthSession]]: ...

    async def save(self, session: AuthSession) -> None: ...

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> int: ...


class AuthUnitOfWork(Protocol):
    """Auth transactions span both auth sessions and users (credential check)."""

    users: UserRepository
    auth_sessions: AuthSessionRepository

    async def __aenter__(self) -> AuthUnitOfWork: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...


class AuthUnitOfWorkFactory(Protocol):
    def __call__(self) -> AuthUnitOfWork: ...


class AccessTokenIssuer(Protocol):
    def issue(self, *, user_id: uuid.UUID, session_id: uuid.UUID, role: str) -> str: ...
