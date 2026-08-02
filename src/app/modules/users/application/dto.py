"""Application-layer DTOs: plain dataclasses crossing the use-case boundary."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from app.modules.users.domain.entities import User


@dataclass(frozen=True, slots=True)
class UserDTO:
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    version: int

    @classmethod
    def from_entity(cls, user: User) -> UserDTO:
        return cls(
            id=user.id,
            email=str(user.email),
            full_name=user.full_name,
            role=user.role.value,
            is_active=user.is_active,
            created_at=user.created_at,
            updated_at=user.updated_at,
            version=user.version,
        )


@dataclass(frozen=True, slots=True)
class RegisterUserCommand:
    email: str
    password: str
    full_name: str

    def __repr__(self) -> str:
        return f"RegisterUserCommand(email={self.email!r}, full_name={self.full_name!r})"


@dataclass(frozen=True, slots=True)
class UpdateUserCommand:
    user_id: uuid.UUID
    full_name: str | None = None
    expected_version: int | None = None


@dataclass(frozen=True, slots=True)
class ListUsersQuery:
    first: int
    after_cursor: str | None = None
    search: str | None = None
    include_inactive: bool = False


@dataclass(frozen=True, slots=True)
class UserPage:
    items: list[UserDTO]
    end_cursor: str | None
    has_next_page: bool
