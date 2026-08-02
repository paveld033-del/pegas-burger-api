"""Auth domain errors.

InvalidCredentialsError deliberately carries one generic message for both
unknown-email and wrong-password cases so responses cannot be used to probe
which emails are registered.
"""


class AuthDomainError(Exception):
    """Base class for expected auth business errors."""


class InvalidCredentialsError(AuthDomainError):
    def __init__(self) -> None:
        super().__init__("invalid email or password")


class SessionRevokedError(AuthDomainError):
    def __init__(self) -> None:
        super().__init__("session is no longer valid")


class SessionExpiredError(AuthDomainError):
    def __init__(self) -> None:
        super().__init__("session has expired")


class RefreshReuseError(AuthDomainError):
    """A rotated refresh token was presented again — likely token theft."""

    def __init__(self) -> None:
        super().__init__("refresh token reuse detected; all sessions were revoked")


class TooManyAttemptsError(AuthDomainError):
    def __init__(self) -> None:
        super().__init__("too many failed attempts, try again later")
