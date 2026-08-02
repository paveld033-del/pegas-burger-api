import pytest

from app.shared.throttle import InMemoryLoginThrottle

pytestmark = pytest.mark.anyio


async def test_allows_until_limit_then_blocks():
    throttle = InMemoryLoginThrottle(max_attempts=2, window_seconds=60)
    key = "1.2.3.4:bob@example.com"
    assert await throttle.check(key)
    await throttle.register_failure(key)
    assert await throttle.check(key)
    await throttle.register_failure(key)
    assert not await throttle.check(key)


async def test_reset_clears_failures():
    throttle = InMemoryLoginThrottle(max_attempts=1, window_seconds=60)
    await throttle.register_failure("k")
    assert not await throttle.check("k")
    await throttle.reset("k")
    assert await throttle.check("k")


async def test_keys_are_isolated():
    throttle = InMemoryLoginThrottle(max_attempts=1, window_seconds=60)
    await throttle.register_failure("a")
    assert await throttle.check("b")
