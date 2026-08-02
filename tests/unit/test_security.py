import uuid

import pytest

from app.core.security import (
    AccessTokenClaims,
    Argon2PasswordHasher,
    JwtTokenService,
    TokenError,
    generate_refresh_token,
    hash_refresh_token,
)
from tests.conftest import TEST_JWT_KEY, make_test_settings


class TestArgon2:
    def test_hash_and_verify(self):
        hasher = Argon2PasswordHasher()
        digest = hasher.hash("correct-horse-battery")
        assert digest.startswith("$argon2id$")
        assert hasher.verify("correct-horse-battery", digest)
        assert not hasher.verify("wrong-password-here", digest)

    def test_verify_garbage_hash_is_false_not_exception(self):
        assert not Argon2PasswordHasher().verify("whatever-pass", "not-a-hash")


class TestJwt:
    def make_claims(self) -> AccessTokenClaims:
        return AccessTokenClaims(user_id=uuid.uuid4(), session_id=uuid.uuid4(), role="user")

    def test_roundtrip(self):
        service = JwtTokenService(make_test_settings())
        claims = self.make_claims()
        decoded = service.decode_access_token(service.issue_access_token(claims))
        assert decoded == claims

    def test_key_rotation_still_verifies_old_tokens(self):
        old = JwtTokenService(make_test_settings())
        token = old.issue_access_token(self.make_claims())
        rotated = JwtTokenService(
            make_test_settings(
                jwt_secret_keys=["new-key-0123456789abcdef-0123456789abcdef", TEST_JWT_KEY]
            )
        )
        assert rotated.decode_access_token(token).role == "user"

    def test_wrong_key_rejected(self):
        token = JwtTokenService(make_test_settings()).issue_access_token(self.make_claims())
        other = JwtTokenService(
            make_test_settings(jwt_secret_keys=["other-key-0123456789abcdef-0123456789ab"])
        )
        with pytest.raises(TokenError):
            other.decode_access_token(token)

    @pytest.mark.parametrize("garbage", ["", "abc", "a.b.c"])
    def test_garbage_rejected(self, garbage):
        with pytest.raises(TokenError):
            JwtTokenService(make_test_settings()).decode_access_token(garbage)


def test_refresh_tokens_are_long_and_hashed():
    token = generate_refresh_token()
    assert len(token) >= 48
    digest = hash_refresh_token(token)
    assert len(digest) == 64 and digest != token
