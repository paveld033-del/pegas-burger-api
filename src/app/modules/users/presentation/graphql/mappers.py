"""Map application DTOs to GraphQL types. The only place doing so for users."""

import strawberry

from app.modules.users.application.dto import UserDTO
from app.modules.users.presentation.graphql.types import UserRoleType, UserType


def to_user_type(dto: UserDTO) -> UserType:
    return UserType(
        id=strawberry.ID(str(dto.id)),
        email=dto.email,
        full_name=dto.full_name,
        role=UserRoleType(dto.role),
        is_active=dto.is_active,
        created_at=dto.created_at,
        updated_at=dto.updated_at,
        version=dto.version,
    )
