"""Login throttling implementations (see shared.interfaces.LoginThrottle)."""

import time
from collections import deque
from hashlib import sha256

from redis.asyncio import Redis


class InMemoryLoginThrottle:
    """Sliding-window failure counter. Single-replica only — documented."""

    def __init__(self, max_attempts: int, window_seconds: int) -> None:
        self._max_attempts = max_attempts
        self._window = window_seconds
        self._failures: dict[str, deque[float]] = {}

    def _prune(self, key: str, now: float) -> deque[float]:
        attempts = self._failures.setdefault(key, deque())
        while attempts and attempts[0] < now - self._window:
            attempts.popleft()
        return attempts

    async def check(self, key: str) -> bool:
        return len(self._prune(key, time.monotonic())) < self._max_attempts

    async def register_failure(self, key: str) -> None:
        self._prune(key, time.monotonic()).append(time.monotonic())

    async def reset(self, key: str) -> None:
        self._failures.pop(key, None)


class RedisLoginThrottle:
    """Atomic shared login throttle for multiple API replicas."""

    def __init__(self, client: Redis, max_attempts: int, window_seconds: int) -> None:
        self._client = client
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds

    @staticmethod
    def _key(value: str) -> str:
        # Do not persist an email or IP address in Redis key names.
        return f"auth:login-failures:{sha256(value.encode()).hexdigest()}"

    async def check(self, key: str) -> bool:
        attempts = await self._client.get(self._key(key))
        return int(attempts or 0) < self._max_attempts

    async def register_failure(self, key: str) -> None:
        throttle_key = self._key(key)
        async with self._client.pipeline(transaction=True) as pipeline:
            pipeline.incr(throttle_key)
            pipeline.expire(throttle_key, self._window_seconds, nx=True)
            await pipeline.execute()

    async def reset(self, key: str) -> None:
        await self._client.delete(self._key(key))
