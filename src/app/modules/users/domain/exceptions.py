"""Users domain errors. Pure business failures — no HTTP or GraphQL concepts."""


class UsersDomainError(Exception):
    """Base class for expected business errors in the users module."""


class InvalidEmailError(UsersDomainError):
    def __init__(self, raw: str) -> None:
        super().__init__("email address is not valid")
        self.raw = raw


class WeakPasswordError(UsersDomainError):
    pass


class EmailAlreadyExistsError(UsersDomainError):
    def __init__(self) -> None:
        super().__init__("a user with this email already exists")


class UserNotFoundError(UsersDomainError):
    def __init__(self) -> None:
        super().__init__("user not found")


class UserInactiveError(UsersDomainError):
    def __init__(self) -> None:
        super().__init__("user account is deactivated")


class StaleUserError(UsersDomainError):
    """Optimistic-locking conflict: the user row changed under us."""

    def __init__(self) -> None:
        super().__init__("user was modified concurrently, retry the operation")
