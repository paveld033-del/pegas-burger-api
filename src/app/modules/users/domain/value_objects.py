"""Value objects for the users domain. No framework imports allowed here."""

import re
from dataclasses import dataclass
from enum import StrEnum

from app.modules.users.domain.exceptions import InvalidEmailError, WeakPasswordError

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_MAX_EMAIL_LENGTH = 320
_MIN_PASSWORD_LENGTH = 10
_MAX_PASSWORD_LENGTH = 128


class Role(StrEnum):
    USER = "user"
    ADMIN = "admin"


@dataclass(frozen=True, slots=True)
class Email:
    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip().lower()
        if len(normalized) > _MAX_EMAIL_LENGTH or not _EMAIL_RE.match(normalized):
            raise InvalidEmailError(self.value)
        object.__setattr__(self, "value", normalized)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class RawPassword:
    """A plaintext password in transit. Never persisted, never logged."""

    value: str

    def __post_init__(self) -> None:
        if not _MIN_PASSWORD_LENGTH <= len(self.value) <= _MAX_PASSWORD_LENGTH:
            raise WeakPasswordError(
                f"password must be {_MIN_PASSWORD_LENGTH}-{_MAX_PASSWORD_LENGTH} characters"
            )

    def __repr__(self) -> str:
        return "RawPassword('[redacted]')"
