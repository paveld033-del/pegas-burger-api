"""Auth session aggregate: one row per issued refresh token (device/session)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from app.modules.auth.domain.exceptions import SessionExpiredError, SessionRevokedError


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(slots=True)
class AuthSession:
    id: uuid.UUID
    user_id: uuid.UUID
    refresh_token_hash: str
    expires_at: datetime
    created_at: datetime
    revoked_at: datetime | None = None
    # Set when the token is rotated; lets us detect refresh-token reuse.
    replaced_by: uuid.UUID | None = None
    user_agent: str = ""

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None

    def ensure_usable(self) -> None:
        if self.is_revoked:
            raise SessionRevokedError
        if self.expires_at <= _utcnow():
            raise SessionExpiredError

    def revoke(self, *, replaced_by: uuid.UUID | None = None) -> None:
        self.revoked_at = _utcnow()
        self.replaced_by = replaced_by
