"""Login throttling implementations (see shared.interfaces.LoginThrottle)."""

import time
from collections import deque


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
