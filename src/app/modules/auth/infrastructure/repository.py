"""SQLAlchemy implementation of the AuthSessionRepository port."""

import uuid
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.domain.entities import AuthSession
from app.modules.auth.infrastructure.models import AuthSessionModel


def _to_entity(row: AuthSessionModel) -> AuthSession:
    return AuthSession(
        id=row.id,
        user_id=row.user_id,
        refresh_token_hash=row.refresh_token_hash,
        expires_at=row.expires_at,
        created_at=row.created_at,
        revoked_at=row.revoked_at,
        replaced_by=row.replaced_by,
        user_agent=row.user_agent,
    )


class SqlAlchemyAuthSessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, session: AuthSession) -> None:
        self._session.add(
            AuthSessionModel(
                id=session.id,
                user_id=session.user_id,
                refresh_token_hash=session.refresh_token_hash,
                expires_at=session.expires_at,
                created_at=session.created_at,
                revoked_at=session.revoked_at,
                replaced_by=session.replaced_by,
                user_agent=session.user_agent,
            )
        )

    async def get_by_token_hash(self, token_hash: str) -> AuthSession | None:
        result = await self._session.execute(
            select(AuthSessionModel).where(AuthSessionModel.refresh_token_hash == token_hash)
        )
        row = result.scalar_one_or_none()
        return _to_entity(row) if row else None

    async def get_by_id(self, session_id: uuid.UUID) -> AuthSession | None:
        row = await self._session.get(AuthSessionModel, session_id)
        return _to_entity(row) if row else None

    async def list_by_user_id(self, user_id: uuid.UUID) -> list[AuthSession]:
        result = await self._session.execute(
            select(AuthSessionModel)
            .where(AuthSessionModel.user_id == user_id)
            .order_by(AuthSessionModel.created_at.desc())
        )
        return [_to_entity(row) for row in result.scalars()]

    async def list_by_user_ids(
        self, user_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[AuthSession]]:
        if not user_ids:
            return {}
        result = await self._session.execute(
            select(AuthSessionModel)
            .where(AuthSessionModel.user_id.in_(user_ids))
            .order_by(AuthSessionModel.created_at.desc())
        )
        grouped: dict[uuid.UUID, list[AuthSession]] = {uid: [] for uid in user_ids}
        for row in result.scalars():
            grouped[row.user_id].append(_to_entity(row))
        return grouped

    async def save(self, session: AuthSession) -> None:
        await self._session.execute(
            update(AuthSessionModel)
            .where(AuthSessionModel.id == session.id)
            .values(
                revoked_at=session.revoked_at,
                replaced_by=session.replaced_by,
                expires_at=session.expires_at,
            )
        )

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> int:
        result = cast(
            "CursorResult[Any]",
            await self._session.execute(
                update(AuthSessionModel)
                .where(AuthSessionModel.user_id == user_id, AuthSessionModel.revoked_at.is_(None))
                .values(revoked_at=datetime.now(UTC))
            ),
        )
        return int(result.rowcount or 0)
