"""GraphQL types owned by the users module."""

import uuid
from datetime import datetime
from enum import Enum

import strawberry
from strawberry.types import Info

from app.graphql.errors import FORBIDDEN
from app.graphql.permissions import IsAuthenticated
from graphql import GraphQLError


@strawberry.enum(name="UserRole")
class UserRoleType(Enum):
    USER = "user"
    ADMIN = "admin"


@strawberry.type(name="AuthSession")
class AuthSessionType:
    id: strawberry.ID
    created_at: datetime
    expires_at: datetime
    is_revoked: bool
    user_agent: str


@strawberry.type(name="User")
class UserType:
    id: strawberry.ID
    email: str
    full_name: str
    role: UserRoleType
    is_active: bool
    created_at: datetime
    updated_at: datetime
    version: int

    @strawberry.field(
        permission_classes=[IsAuthenticated],
        description="Active login sessions. Visible to the user themselves and admins. "
        "Nullable so a FORBIDDEN error here doesn't blank out the whole user.",
    )
    async def sessions(self, info: Info) -> list[AuthSessionType] | None:
        principal = info.context.principal
        if principal is None or (str(principal.user_id) != str(self.id) and not principal.is_admin):
            raise GraphQLError(
                "you may only view your own sessions", extensions={"code": FORBIDDEN}
            )
        sessions = await info.context.loaders.sessions_by_user_id.load(uuid.UUID(str(self.id)))
        return [
            AuthSessionType(
                id=strawberry.ID(str(s.id)),
                created_at=s.created_at,
                expires_at=s.expires_at,
                is_revoked=s.is_revoked,
                user_agent=s.user_agent,
            )
            for s in sessions
        ]
