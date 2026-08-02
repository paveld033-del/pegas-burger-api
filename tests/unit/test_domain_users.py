import uuid

import pytest

from app.modules.users.domain.entities import User
from app.modules.users.domain.exceptions import (
    InvalidEmailError,
    UserInactiveError,
    WeakPasswordError,
)
from app.modules.users.domain.value_objects import Email, RawPassword, Role


def make_user(**overrides) -> User:
    defaults = {
        "id": uuid.uuid4(),
        "email": Email("bob@example.com"),
        "password_hash": "argon2-hash",
        "full_name": "Bob",
    }
    defaults.update(overrides)
    return User(**defaults)


class TestEmail:
    def test_normalizes_case_and_whitespace(self):
        assert Email("  Bob@Example.COM ").value == "bob@example.com"

    @pytest.mark.parametrize(
        "raw", ["", "plain", "a@b", "@x.com", "a b@c.com", "a@" + "x" * 320 + ".com"]
    )
    def test_rejects_invalid(self, raw):
        with pytest.raises(InvalidEmailError):
            Email(raw)


class TestRawPassword:
    def test_accepts_reasonable_password(self):
        assert RawPassword("correct-horse-battery").value

    @pytest.mark.parametrize("raw", ["short", "x" * 9, "x" * 129])
    def test_rejects_out_of_bounds(self, raw):
        with pytest.raises(WeakPasswordError):
            RawPassword(raw)

    def test_repr_never_leaks_value(self):
        assert "hunter2-hunter2" not in repr(RawPassword("hunter2-hunter2"))


class TestUser:
    def test_register_defaults(self):
        user = User.register(
            id=uuid.uuid4(),
            email=Email("a@b.co"),
            password_hash="h",
            full_name="  Alice  ",
        )
        assert user.full_name == "Alice"
        assert user.role is Role.USER
        assert user.is_active
        assert user.version == 1

    def test_rename_touches_updated_at(self):
        user = make_user()
        before = user.updated_at
        user.rename("New Name")
        assert user.full_name == "New Name"
        assert user.updated_at >= before

    def test_deactivated_user_cannot_be_renamed(self):
        user = make_user()
        user.deactivate()
        assert not user.is_active
        with pytest.raises(UserInactiveError):
            user.rename("Nope")

    def test_is_admin(self):
        assert make_user(role=Role.ADMIN).is_admin
        assert not make_user().is_admin
