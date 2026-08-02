"""SQLAlchemy implementation of the UserRepository port."""

import uuid
from collections.abc import Sequence
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.users.domain.entities import User
from app.modules.users.domain.exceptions import EmailAlreadyExistsError, StaleUserError
from app.modules.users.domain.value_objects import Email, Role
from app.modules.users.infrastructure.models import UserModel
from app.shared.cursor import Cursor


def _to_entity(row: UserModel) -> User:
    return User(
        id=row.id,
        email=Email(row.email),
        password_hash=row.password_hash,
        full_name=row.full_name,
        role=Role(row.role),
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
        version=row.version,
    )


class SqlAlchemyUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, user: User) -> None:
        self._session.add(
            UserModel(
                id=user.id,
                email=str(user.email),
                password_hash=user.password_hash,
                full_name=user.full_name,
                role=user.role.value,
                is_active=user.is_active,
                created_at=user.created_at,
                updated_at=user.updated_at,
                version=user.version,
            )
        )

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        row = await self._session.get(UserModel, user_id)
        return _to_entity(row) if row else None

    async def get_by_email(self, email: str) -> User | None:
        result = await self._session.execute(select(UserModel).where(UserModel.email == email))
        row = result.scalar_one_or_none()
        return _to_entity(row) if row else None

    async def get_many_by_ids(self, user_ids: Sequence[uuid.UUID]) -> list[User]:
        if not user_ids:
            return []
        result = await self._session.execute(select(UserModel).where(UserModel.id.in_(user_ids)))
        return [_to_entity(row) for row in result.scalars()]

    async def list_page(
        self,
        *,
        limit: int,
        after: Cursor | None,
        search: str | None,
        include_inactive: bool,
    ) -> list[User]:
        stmt = select(UserModel)
        if not include_inactive:
            stmt = stmt.where(UserModel.is_active.is_(True))
        if search:
            pattern = f"%{search.lower()}%"
            stmt = stmt.where(UserModel.full_name.ilike(pattern))
        if after is not None:
            # Keyset condition for the (created_at DESC, id DESC) ordering.
            stmt = stmt.where(
                (UserModel.created_at < after.created_at)
                | ((UserModel.created_at == after.created_at) & (UserModel.id < after.id))
            )
        stmt = stmt.order_by(UserModel.created_at.desc(), UserModel.id.desc()).limit(limit)
        result = await self._session.execute(stmt)
        return [_to_entity(row) for row in result.scalars()]

    async def save(self, user: User, *, expected_version: int) -> None:
        stmt = (
            update(UserModel)
            .where(UserModel.id == user.id, UserModel.version == expected_version)
            .values(
                email=str(user.email),
                password_hash=user.password_hash,
                full_name=user.full_name,
                role=user.role.value,
                is_active=user.is_active,
                updated_at=user.updated_at,
                version=expected_version + 1,
            )
        )
        result = cast("CursorResult[Any]", await self._session.execute(stmt))
        if result.rowcount != 1:
            raise StaleUserError
        user.version = expected_version + 1

    @staticmethod
    def translate_integrity_error(exc: IntegrityError) -> Exception:
        """Map a unique-constraint violation to a domain error (used by the UoW)."""
        if "uq_users_email" in str(exc.orig):
            return EmailAlreadyExistsError()
        return exc
