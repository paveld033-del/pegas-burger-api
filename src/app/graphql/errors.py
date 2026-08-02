"""Stable machine-readable GraphQL error contract.

Expected business errors surface as typed `UserError` entries inside mutation
payloads.  Transport-level failures (auth, limits, internal) surface as
GraphQL errors with a safe `extensions.code`.
"""

import strawberry

from app.modules.auth.domain.exceptions import (
    AuthDomainError,
    InvalidCredentialsError,
    RefreshReuseError,
    SessionExpiredError,
    SessionRevokedError,
    TooManyAttemptsError,
)
from app.modules.users.domain.exceptions import (
    EmailAlreadyExistsError,
    InvalidEmailError,
    StaleUserError,
    UserInactiveError,
    UserNotFoundError,
    UsersDomainError,
    WeakPasswordError,
)

# extensions.code values — the public contract, never change silently.
UNAUTHENTICATED = "UNAUTHENTICATED"
FORBIDDEN = "FORBIDDEN"
NOT_FOUND = "NOT_FOUND"
VALIDATION_ERROR = "VALIDATION_ERROR"
CONFLICT = "CONFLICT"
RATE_LIMITED = "RATE_LIMITED"
QUERY_TOO_COMPLEX = "QUERY_TOO_COMPLEX"
OPERATION_TIMEOUT = "OPERATION_TIMEOUT"
UNKNOWN_OPERATION = "UNKNOWN_OPERATION"
INTERNAL_ERROR = "INTERNAL_ERROR"


@strawberry.type
class UserError:
    code: str
    message: str
    field: str | None = None


_DOMAIN_ERROR_MAP: list[tuple[type[Exception], str, str | None]] = [
    (InvalidEmailError, VALIDATION_ERROR, "email"),
    (WeakPasswordError, VALIDATION_ERROR, "password"),
    (EmailAlreadyExistsError, CONFLICT, "email"),
    (UserNotFoundError, NOT_FOUND, None),
    (UserInactiveError, FORBIDDEN, None),
    (StaleUserError, CONFLICT, None),
    (InvalidCredentialsError, UNAUTHENTICATED, None),
    (TooManyAttemptsError, RATE_LIMITED, None),
    (RefreshReuseError, UNAUTHENTICATED, None),
    (SessionRevokedError, UNAUTHENTICATED, None),
    (SessionExpiredError, UNAUTHENTICATED, None),
]


def to_user_error(exc: UsersDomainError | AuthDomainError) -> UserError:
    """Map a domain error to the typed payload error contract."""
    for exc_type, code, field in _DOMAIN_ERROR_MAP:
        if isinstance(exc, exc_type):
            return UserError(code=code, message=str(exc), field=field)
    return UserError(code=VALIDATION_ERROR, message=str(exc), field=None)
