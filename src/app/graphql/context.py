"""Typed request-scoped GraphQL context.

Holds the authenticated principal, per-request DataLoader registry and the
composition-root container.  It deliberately does NOT hold a database
session: sibling resolvers may run concurrently and AsyncSession is not
task-safe — each use case / loader batch opens its own short-lived session.
"""

import uuid
from dataclasses import dataclass

from strawberry.fastapi import BaseContext

from app.bootstrap import Container
from app.core.config import Settings
from app.graphql.loaders import Loaders


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: uuid.UUID
    session_id: uuid.UUID
    role: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


class GraphQLContext(BaseContext):
    def __init__(
        self,
        *,
        container: Container,
        principal: Principal | None,
        request_id: str,
    ) -> None:
        super().__init__()
        self.container = container
        self.principal = principal
        self.request_id = request_id
        self.loaders = Loaders(container)

    @property
    def settings(self) -> Settings:
        return self.container.settings
