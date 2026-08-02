"""Relay-style connection types for users (keyset pagination underneath)."""

import strawberry

from app.graphql.pagination import PageInfo
from app.modules.users.application.dto import UserPage
from app.modules.users.presentation.graphql.mappers import to_user_type
from app.modules.users.presentation.graphql.types import UserType
from app.shared.cursor import Cursor


@strawberry.type
class UserEdge:
    cursor: str
    node: UserType


@strawberry.type
class UserConnection:
    edges: list[UserEdge]
    nodes: list[UserType]
    page_info: PageInfo
    total_count: int | None = strawberry.field(
        default=None,
        description="Not computed by default: counting a large table on every page is expensive.",
    )


def to_user_connection(page: UserPage, *, after: str | None) -> UserConnection:
    nodes = [to_user_type(dto) for dto in page.items]
    edges = [
        UserEdge(cursor=Cursor(created_at=dto.created_at, id=dto.id).encode(), node=node)
        for dto, node in zip(page.items, nodes, strict=True)
    ]
    return UserConnection(
        edges=edges,
        nodes=nodes,
        page_info=PageInfo(
            has_next_page=page.has_next_page,
            has_previous_page=after is not None,
            start_cursor=edges[0].cursor if edges else None,
            end_cursor=page.end_cursor,
        ),
    )
