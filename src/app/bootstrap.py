"""Composition root.

The only place that knows every concrete implementation.  Builds the
dependency container once per process; hands out use-case instances bound to
short-lived units of work.  No DI framework — plain constructors are enough
at this scale (see docs/adr/0002-clean-architecture.md).
"""

import uuid
from dataclasses import dataclass, field
from types import TracebackType
from typing import TYPE_CHECKING, Self

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.db import Database
from app.core.security import (
    AccessTokenClaims,
    Argon2PasswordHasher,
    JwtTokenService,
    generate_refresh_token,
)
from app.modules.auth.application.interfaces import AuthSessionRepository
from app.modules.auth.application.use_cases import (
    LoginUseCase,
    LogoutUseCase,
    RefreshSessionUseCase,
    RevokeAllSessionsUseCase,
)
from app.modules.auth.infrastructure.repository import SqlAlchemyAuthSessionRepository
from app.modules.users.application.interfaces import UserRepository
from app.modules.users.application.use_cases import (
    DeactivateUserUseCase,
    GetUsersByIdsUseCase,
    GetUserUseCase,
    ListUsersUseCase,
    RegisterUserUseCase,
    UpdateUserUseCase,
)
from app.modules.users.infrastructure.repository import SqlAlchemyUserRepository
from app.shared.interfaces import LoginThrottle
from app.shared.throttle import InMemoryLoginThrottle, RedisLoginThrottle

if TYPE_CHECKING:
    from redis.asyncio import Redis


class SqlAlchemyUnitOfWork:
    """One transaction, one session.

    Satisfies both UsersUnitOfWork and AuthUnitOfWork protocols structurally.
    Commit happens here — never inside repositories.
    """

    # Declared as the protocol types so this one class structurally
    # satisfies both UsersUnitOfWork and AuthUnitOfWork.
    users: UserRepository
    auth_sessions: AuthSessionRepository

    def __init__(self, database: Database) -> None:
        self._database = database
        self._session: AsyncSession | None = None

    async def __aenter__(self) -> Self:
        self._session = self._database.session_factory()
        self.users = SqlAlchemyUserRepository(self._session)
        self.auth_sessions = SqlAlchemyAuthSessionRepository(self._session)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._session is None:
            return
        try:
            if exc_type is not None:
                await self._session.rollback()
        finally:
            await self._session.close()
            self._session = None

    async def commit(self) -> None:
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise SqlAlchemyUserRepository.translate_integrity_error(exc) from exc

    async def rollback(self) -> None:
        await self.session.rollback()

    @property
    def session(self) -> AsyncSession:
        if self._session is None:
            raise RuntimeError("unit of work used outside of its context")
        return self._session


@dataclass
class Container:
    """Per-process singletons + factories for request-scoped objects."""

    settings: Settings
    database: Database
    redis: Redis | None = None
    hasher: Argon2PasswordHasher = field(default_factory=Argon2PasswordHasher)
    token_service: JwtTokenService = field(init=False)
    throttle: LoginThrottle = field(init=False)

    def __post_init__(self) -> None:
        self.token_service = JwtTokenService(self.settings)
        throttle_kwargs = {
            "max_attempts": self.settings.login_max_attempts,
            "window_seconds": self.settings.login_attempt_window_seconds,
        }
        self.throttle = (
            RedisLoginThrottle(self.redis, **throttle_kwargs)
            if self.redis is not None
            else InMemoryLoginThrottle(**throttle_kwargs)
        )

    def uow(self) -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(self.database)

    # ---- users -----------------------------------------------------------
    def register_user(self) -> RegisterUserUseCase:
        return RegisterUserUseCase(self.uow, self.hasher)

    def get_user(self) -> GetUserUseCase:
        return GetUserUseCase(self.uow)

    def get_users_by_ids(self) -> GetUsersByIdsUseCase:
        return GetUsersByIdsUseCase(self.uow)

    def list_users(self) -> ListUsersUseCase:
        return ListUsersUseCase(self.uow, self.settings.graphql_max_page_size)

    def update_user(self) -> UpdateUserUseCase:
        return UpdateUserUseCase(self.uow)

    def deactivate_user(self) -> DeactivateUserUseCase:
        return DeactivateUserUseCase(self.uow)

    # ---- auth ------------------------------------------------------------
    def login(self) -> LoginUseCase:
        return LoginUseCase(
            self.uow,
            self.hasher,
            _TokenIssuer(self.token_service),
            self.throttle,
            self.settings.refresh_token_ttl_seconds,
            generate_refresh_token,
        )

    def refresh_session(self) -> RefreshSessionUseCase:
        return RefreshSessionUseCase(
            self.uow,
            _TokenIssuer(self.token_service),
            self.settings.refresh_token_ttl_seconds,
            generate_refresh_token,
        )

    def logout(self) -> LogoutUseCase:
        return LogoutUseCase(self.uow)

    def revoke_all_sessions(self) -> RevokeAllSessionsUseCase:
        return RevokeAllSessionsUseCase(self.uow)


class _TokenIssuer:
    """Adapts JwtTokenService to the auth module's AccessTokenIssuer port."""

    def __init__(self, service: JwtTokenService) -> None:
        self._service = service

    def issue(self, *, user_id: uuid.UUID, session_id: uuid.UUID, role: str) -> str:
        return self._service.issue_access_token(
            AccessTokenClaims(user_id=user_id, session_id=session_id, role=role)
        )
