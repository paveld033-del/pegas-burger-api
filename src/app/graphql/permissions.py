"""Coarse-grained field permissions.

These gate access to fields; object-level and business authorization is
enforced again inside the application layer — field permissions are never
the only line of defence.
"""

from typing import Any

from graphql.error import GraphQLErrorExtensions
from strawberry.permission import BasePermission
from strawberry.types import Info

from app.graphql.errors import FORBIDDEN, UNAUTHENTICATED


class IsAuthenticated(BasePermission):
    message: str | None = "authentication required"
    error_extensions: GraphQLErrorExtensions | None = None

    def __init__(self) -> None:
        self.error_extensions = {"code": UNAUTHENTICATED}

    def has_permission(self, source: Any, info: Info, **kwargs: Any) -> bool:
        return info.context.principal is not None


class IsAdmin(BasePermission):
    message: str | None = "administrator role required"
    error_extensions: GraphQLErrorExtensions | None = None

    def __init__(self) -> None:
        self.error_extensions = {"code": FORBIDDEN}

    def has_permission(self, source: Any, info: Info, **kwargs: Any) -> bool:
        principal = info.context.principal
        return principal is not None and principal.is_admin
