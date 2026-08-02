"""Password hashing and token issuing.

Argon2id for passwords (OWASP-recommended defaults from argon2-cffi).
Short-lived HS256 JWT access tokens with rotation-ready key list: the first
key signs, every key verifies, so keys can be rotated without a logout storm.
Refresh tokens are opaque random strings stored only as SHA-256 hashes.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher as _Argon2Hasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import Settings


class Argon2PasswordHasher:
    def __init__(self) -> None:
        self._hasher = _Argon2Hasher()

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, password: str, password_hash: str) -> bool:
        try:
            return self._hasher.verify(password_hash, password)
        except VerifyMismatchError, VerificationError, InvalidHashError:
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        return self._hasher.check_needs_rehash(password_hash)


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    user_id: uuid.UUID
    session_id: uuid.UUID
    role: str


class TokenError(Exception):
    """Access token is missing, malformed, expired or has a bad signature."""


class JwtTokenService:
    def __init__(self, settings: Settings) -> None:
        self._keys = settings.jwt_secret_keys
        self._algorithm = settings.jwt_algorithm
        self._issuer = settings.jwt_issuer
        self._ttl = timedelta(seconds=settings.access_token_ttl_seconds)

    def issue_access_token(self, claims: AccessTokenClaims) -> str:
        now = datetime.now(UTC)
        payload = {
            "sub": str(claims.user_id),
            "sid": str(claims.session_id),
            "role": claims.role,
            "iss": self._issuer,
            "iat": now,
            "exp": now + self._ttl,
            "jti": secrets.token_hex(8),
        }
        return jwt.encode(payload, self._keys[0], algorithm=self._algorithm)

    def decode_access_token(self, token: str) -> AccessTokenClaims:
        last_error: Exception | None = None
        for key in self._keys:
            try:
                payload = jwt.decode(token, key, algorithms=[self._algorithm], issuer=self._issuer)
            except jwt.InvalidSignatureError as exc:  # try the next rotation key
                last_error = exc
                continue
            except jwt.PyJWTError as exc:
                raise TokenError("invalid access token") from exc
            return AccessTokenClaims(
                user_id=uuid.UUID(payload["sub"]),
                session_id=uuid.UUID(payload["sid"]),
                role=str(payload["role"]),
            )
        raise TokenError("invalid access token") from last_error


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
