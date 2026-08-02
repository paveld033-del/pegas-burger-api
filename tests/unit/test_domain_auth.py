import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.modules.auth.domain.entities import AuthSession
from app.modules.auth.domain.exceptions import SessionExpiredError, SessionRevokedError


def make_session(**overrides) -> AuthSession:
    now = datetime.now(UTC)
    defaults = {
        "id": uuid.uuid4(),
        "user_id": uuid.uuid4(),
        "refresh_token_hash": "a" * 64,
        "expires_at": now + timedelta(days=30),
        "created_at": now,
    }
    defaults.update(overrides)
    return AuthSession(**defaults)


def test_fresh_session_is_usable():
    make_session().ensure_usable()


def test_revoked_session_is_rejected():
    session = make_session()
    session.revoke()
    assert session.is_revoked
    with pytest.raises(SessionRevokedError):
        session.ensure_usable()


def test_expired_session_is_rejected():
    session = make_session(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    with pytest.raises(SessionExpiredError):
        session.ensure_usable()


def test_rotation_records_successor():
    session = make_session()
    successor = uuid.uuid4()
    session.revoke(replaced_by=successor)
    assert session.replaced_by == successor
    assert session.is_revoked
