"""Per-request DataLoader registry.

Created once per GraphQL operation (inside GraphQLContext), so caches are
request-scoped and never leak between users.  Batch functions open their own
short-lived database session via the container's unit-of-work factory and
preserve input key order, returning None / [] for missing keys.
"""

import contextlib
import uuid
from typing import TYPE_CHECKING

from strawberry.dataloader import DataLoader

from app.modules.auth.domain.entities import AuthSession
from app.modules.users.application.dto import UserDTO

if TYPE_CHECKING:
    from app.bootstrap import Container

_MAX_BATCH_SIZE = 200


class Loaders:
    def __init__(self, container: Container) -> None:
        self._container = container
        self.user_by_id: DataLoader[uuid.UUID, UserDTO | None] = DataLoader(
            load_fn=self._load_users_by_ids, max_batch_size=_MAX_BATCH_SIZE
        )
        self.sessions_by_user_id: DataLoader[uuid.UUID, list[AuthSession]] = DataLoader(
            load_fn=self._load_sessions_by_user_ids, max_batch_size=_MAX_BATCH_SIZE
        )

    async def _load_users_by_ids(self, keys: list[uuid.UUID]) -> list[UserDTO | None]:
        found = await self._container.get_users_by_ids().execute(list(keys))
        return [found.get(key) for key in keys]

    async def _load_sessions_by_user_ids(self, keys: list[uuid.UUID]) -> list[list[AuthSession]]:
        async with self._container.uow() as uow:
            grouped = await uow.auth_sessions.list_by_user_ids(list(keys))
        return [grouped.get(key, []) for key in keys]

    def prime_user(self, user: UserDTO) -> None:
        """Keep the cache consistent after a mutation in the same operation."""
        self.user_by_id.prime(user.id, user, force=True)

    def invalidate_user(self, user_id: uuid.UUID) -> None:
        # KeyError: nothing cached for this key in the current operation.
        with contextlib.suppress(KeyError):
            self.user_by_id.clear(user_id)
