"""Auth application DTOs."""

import uuid
from dataclasses import dataclass

from app.modules.users.application.dto import UserDTO


@dataclass(frozen=True, slots=True)
class LoginCommand:
    email: str
    password: str
    user_agent: str = ""
    client_key: str = ""  # throttling key, e.g. hashed client IP

    def __repr__(self) -> str:
        return f"LoginCommand(email={self.email!r})"


@dataclass(frozen=True, slots=True)
class AuthResult:
    user: UserDTO
    access_token: str
    refresh_token: str
    session_id: uuid.UUID

    def __repr__(self) -> str:
        return f"AuthResult(user_id={self.user.id}, session_id={self.session_id})"
