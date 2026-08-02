"""Opaque keyset-pagination cursors.

A cursor encodes every field of the stable ordering (created_at DESC, id DESC)
so pagination stays correct while rows are inserted or deleted concurrently.
The payload is base64-encoded JSON — opaque to clients, cheap to decode.
"""

import base64
import binascii
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime


class InvalidCursorError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Cursor:
    created_at: datetime
    id: uuid.UUID

    def encode(self) -> str:
        payload = json.dumps({"c": self.created_at.isoformat(), "i": str(self.id)})
        return base64.urlsafe_b64encode(payload.encode()).decode()

    @classmethod
    def decode(cls, raw: str) -> Cursor:
        try:
            payload = json.loads(base64.urlsafe_b64decode(raw.encode()))
            created_at = datetime.fromisoformat(payload["c"])
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=UTC)
            return cls(created_at=created_at, id=uuid.UUID(payload["i"]))
        except (binascii.Error, ValueError, KeyError, TypeError) as exc:
            raise InvalidCursorError("malformed pagination cursor") from exc
