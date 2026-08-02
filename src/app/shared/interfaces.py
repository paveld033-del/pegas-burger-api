"""Cross-module application-layer protocols.

Only genuinely shared boundaries live here.  Module-specific repository and
unit-of-work interfaces live inside each module's application package.
"""

from typing import Protocol


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...

    def verify(self, password: str, password_hash: str) -> bool: ...

    def needs_rehash(self, password_hash: str) -> bool: ...


class LoginThrottle(Protocol):
    """Brute-force guard for authentication endpoints.

    In-memory implementation is correct for a single replica; the Redis
    implementation must be enabled when running multiple replicas.
    """

    async def check(self, key: str) -> bool:
        """Return True when another attempt is allowed."""
        ...

    async def register_failure(self, key: str) -> None: ...

    async def reset(self, key: str) -> None: ...
