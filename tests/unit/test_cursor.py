import uuid
from datetime import UTC, datetime

import pytest

from app.shared.cursor import Cursor, InvalidCursorError


def test_roundtrip():
    original = Cursor(created_at=datetime(2026, 8, 1, 12, 0, tzinfo=UTC), id=uuid.uuid4())
    assert Cursor.decode(original.encode()) == original


@pytest.mark.parametrize("raw", ["", "not-base64!", "aGVsbG8=", "eyJjIjogMX0="])
def test_invalid_cursor_raises(raw):
    with pytest.raises(InvalidCursorError):
        Cursor.decode(raw)


def test_cursor_is_opaque_base64():
    cursor = Cursor(created_at=datetime.now(UTC), id=uuid.uuid4()).encode()
    assert "@" not in cursor and " " not in cursor
