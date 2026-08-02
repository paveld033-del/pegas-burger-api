"""User aggregate. Plain dataclass — persistence-agnostic and framework-free."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.modules.users.domain.exceptions import UserInactiveError
from app.modules.users.domain.value_objects import Email, Role


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(slots=True)
class User:
    id: uuid.UUID
    email: Email
    password_hash: str
    full_name: str
    role: Role = Role.USER
    is_active: bool = True
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)
    # Optimistic-locking version, bumped on every persisted update.
    version: int = 1

    @classmethod
    def register(cls, *, id: uuid.UUID, email: Email, password_hash: str, full_name: str) -> User:
        return cls(id=id, email=email, password_hash=password_hash, full_name=full_name.strip())

    def ensure_active(self) -> None:
        if not self.is_active:
            raise UserInactiveError

    def rename(self, full_name: str) -> None:
        self.ensure_active()
        self.full_name = full_name.strip()
        self.updated_at = _utcnow()

    def change_password_hash(self, password_hash: str) -> None:
        self.ensure_active()
        self.password_hash = password_hash
        self.updated_at = _utcnow()

    def deactivate(self) -> None:
        self.is_active = False
        self.updated_at = _utcnow()

    @property
    def is_admin(self) -> bool:
        return self.role is Role.ADMIN
