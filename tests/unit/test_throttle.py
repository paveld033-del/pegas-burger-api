import pytest

from app.shared.throttle import InMemoryLoginThrottle, RedisLoginThrottle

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


class _FakePipeline:
    def __init__(self, store: dict[str, int]) -> None:
        self._store = store
        self._key = ""

    async def __aenter__(self) -> _FakePipeline:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    def incr(self, key: str) -> None:
        self._key = key

    def expire(self, key: str, _: int, *, nx: bool) -> None:
        assert key == self._key
        assert nx

    async def execute(self) -> None:
        self._store[self._key] = self._store.get(self._key, 0) + 1


class _FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, int] = {}

    async def get(self, key: str) -> int | None:
        return self.store.get(key)

    def pipeline(self, *, transaction: bool) -> _FakePipeline:
        assert transaction
        return _FakePipeline(self.store)

    async def delete(self, key: str) -> None:
        self.store.pop(key, None)


async def test_redis_throttle_is_shared_and_does_not_expose_source_key():
    client = _FakeRedis()
    throttle = RedisLoginThrottle(client, max_attempts=2, window_seconds=60)  # type: ignore[arg-type]
    key = "1.2.3.4:bob@example.com"

    await throttle.register_failure(key)
    await throttle.register_failure(key)

    assert not await throttle.check(key)
    assert all("bob@example.com" not in redis_key for redis_key in client.store)
    await throttle.reset(key)
    assert await throttle.check(key)
