"""Auth use cases: login, refresh with rotation + reuse detection, logout."""

import hashlib
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.modules.auth.application.dto import AuthResult, LoginCommand
from app.modules.auth.application.interfaces import AccessTokenIssuer, AuthUnitOfWorkFactory
from app.modules.auth.domain.entities import AuthSession
from app.modules.auth.domain.exceptions import (
    InvalidCredentialsError,
    RefreshReuseError,
    SessionRevokedError,
    TooManyAttemptsError,
)
from app.modules.users.application.dto import UserDTO
from app.modules.users.domain.entities import User
from app.shared.interfaces import LoginThrottle, PasswordHasher


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class LoginUseCase:
    def __init__(
        self,
        uow_factory: AuthUnitOfWorkFactory,
        hasher: PasswordHasher,
        token_issuer: AccessTokenIssuer,
        throttle: LoginThrottle,
        refresh_ttl_seconds: int,
        refresh_token_generator: Callable[[], str],
    ) -> None:
        self._uow_factory = uow_factory
        self._hasher = hasher
        self._token_issuer = token_issuer
        self._throttle = throttle
        self._refresh_ttl = timedelta(seconds=refresh_ttl_seconds)
        self._generate_refresh_token = refresh_token_generator

    async def execute(self, command: LoginCommand) -> AuthResult:
        throttle_key = f"{command.client_key}:{command.email.lower()}"
        if not await self._throttle.check(throttle_key):
            raise TooManyAttemptsError

        async with self._uow_factory() as uow:
            user = await uow.users.get_by_email(command.email.strip().lower())
            if user is None or not user.is_active:
                await self._throttle.register_failure(throttle_key)
                # Same error as wrong password: don't reveal account existence.
                raise InvalidCredentialsError
            # Argon2 verify is CPU-bound but bounded (~ms); acceptable inline
            # at this scale — see docs/scaling.md for the offload plan.
            if not self._hasher.verify(command.password, user.password_hash):
                await self._throttle.register_failure(throttle_key)
                raise InvalidCredentialsError

            refresh_token = self._generate_refresh_token()
            session = AuthSession(
                id=uuid.uuid7(),
                user_id=user.id,
                refresh_token_hash=hash_refresh_token(refresh_token),
                expires_at=datetime.now(UTC) + self._refresh_ttl,
                created_at=datetime.now(UTC),
                user_agent=command.user_agent[:255],
            )
            uow.auth_sessions.add(session)
            await uow.commit()

        await self._throttle.reset(throttle_key)
        return self._build_result(user, session.id, refresh_token)

    def _build_result(self, user: User, session_id: uuid.UUID, refresh_token: str) -> AuthResult:
        access_token = self._token_issuer.issue(
            user_id=user.id, session_id=session_id, role=user.role.value
        )
        return AuthResult(
            user=UserDTO.from_entity(user),
            access_token=access_token,
            refresh_token=refresh_token,
            session_id=session_id,
        )


class RefreshSessionUseCase:
    """Rotate the refresh token.

    The presented token's session is revoked and a new session row is issued.
    If a token that was already rotated is presented again, all of the user's
    sessions are revoked (defence against stolen refresh tokens).
    """

    def __init__(
        self,
        uow_factory: AuthUnitOfWorkFactory,
        token_issuer: AccessTokenIssuer,
        refresh_ttl_seconds: int,
        refresh_token_generator: Callable[[], str],
    ) -> None:
        self._uow_factory = uow_factory
        self._token_issuer = token_issuer
        self._refresh_ttl = timedelta(seconds=refresh_ttl_seconds)
        self._generate_refresh_token = refresh_token_generator

    async def execute(self, refresh_token: str, *, user_agent: str = "") -> AuthResult:
        token_hash = hash_refresh_token(refresh_token)
        async with self._uow_factory() as uow:
            session = await uow.auth_sessions.get_by_token_hash(token_hash)
            if session is None:
                raise SessionRevokedError
            if session.is_revoked:
                if session.replaced_by is not None:
                    await uow.auth_sessions.revoke_all_for_user(session.user_id)
                    await uow.commit()
                    raise RefreshReuseError
                raise SessionRevokedError
            session.ensure_usable()

            user = await uow.users.get_by_id(session.user_id)
            if user is None or not user.is_active:
                raise SessionRevokedError

            new_refresh_token = self._generate_refresh_token()
            new_session = AuthSession(
                id=uuid.uuid7(),
                user_id=user.id,
                refresh_token_hash=hash_refresh_token(new_refresh_token),
                expires_at=datetime.now(UTC) + self._refresh_ttl,
                created_at=datetime.now(UTC),
                user_agent=user_agent[:255] or session.user_agent,
            )
            session.revoke(replaced_by=new_session.id)
            uow.auth_sessions.add(new_session)
            await uow.auth_sessions.save(session)
            await uow.commit()

        access_token = self._token_issuer.issue(
            user_id=user.id, session_id=new_session.id, role=user.role.value
        )
        return AuthResult(
            user=UserDTO.from_entity(user),
            access_token=access_token,
            refresh_token=new_refresh_token,
            session_id=new_session.id,
        )


class LogoutUseCase:
    def __init__(self, uow_factory: AuthUnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(self, session_id: uuid.UUID) -> bool:
        async with self._uow_factory() as uow:
            session = await uow.auth_sessions.get_by_id(session_id)
            if session is None or session.is_revoked:
                return False
            session.revoke()
            await uow.auth_sessions.save(session)
            await uow.commit()
        return True


class RevokeAllSessionsUseCase:
    def __init__(self, uow_factory: AuthUnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(self, user_id: uuid.UUID) -> int:
        async with self._uow_factory() as uow:
            count = await uow.auth_sessions.revoke_all_for_user(user_id)
            await uow.commit()
        return count
