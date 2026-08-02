"""Users query resolvers. Thin: parse args → use case → map to GraphQL types."""

import uuid

import strawberry
from strawberry.types import Info

from app.graphql.errors import VALIDATION_ERROR
from app.graphql.permissions import IsAuthenticated
from app.modules.users.application.dto import ListUsersQuery
from app.modules.users.domain.exceptions import UserNotFoundError
from app.modules.users.presentation.graphql.connections import (
    UserConnection,
    to_user_connection,
)
from app.modules.users.presentation.graphql.inputs import UserFilterInput, UserOrderType
from app.modules.users.presentation.graphql.mappers import to_user_type
from app.modules.users.presentation.graphql.types import UserType
from app.shared.cursor import InvalidCursorError
from graphql import GraphQLError


@strawberry.type
class UsersQuery:
    @strawberry.field(description="The authenticated user, or null when anonymous.")
    async def current_user(self, info: Info) -> UserType | None:
        principal = info.context.principal
        if principal is None:
            return None
        try:
            dto = await info.context.container.get_user().execute(principal.user_id)
        except UserNotFoundError:
            return None
        return to_user_type(dto)

    @strawberry.field(
        permission_classes=[IsAuthenticated],
        description="Look up a single user by ID (batched via DataLoader).",
    )
    async def user(self, info: Info, id: strawberry.ID) -> UserType | None:
        try:
            user_id = uuid.UUID(str(id))
        except ValueError as exc:
            raise GraphQLError(
                "id is not a valid UUID", extensions={"code": VALIDATION_ERROR}
            ) from exc
        dto = await info.context.loaders.user_by_id.load(user_id)
        if dto is None:
            return None
        principal = info.context.principal
        # Non-admins can't discover deactivated accounts (object-level rule).
        if not dto.is_active and principal is not None and not principal.is_admin:
            return None
        return to_user_type(dto)

    @strawberry.field(
        permission_classes=[IsAuthenticated],
        description="Cursor-paginated user list ordered by (createdAt, id) DESC.",
    )
    async def users(
        self,
        info: Info,
        first: int = 20,
        after: str | None = None,
        filter: UserFilterInput | None = None,
        order_by: UserOrderType = UserOrderType.CREATED_AT_DESC,
    ) -> UserConnection:
        settings = info.context.settings
        if first < 1 or first > settings.graphql_max_page_size:
            raise GraphQLError(
                f"first must be between 1 and {settings.graphql_max_page_size}",
                extensions={"code": VALIDATION_ERROR},
            )
        principal = info.context.principal
        include_inactive = bool(
            filter and filter.include_inactive and principal is not None and principal.is_admin
        )
        query = ListUsersQuery(
            first=first,
            after_cursor=after,
            search=filter.search if filter else None,
            include_inactive=include_inactive,
        )
        try:
            page = await info.context.container.list_users().execute(query)
        except InvalidCursorError as exc:
            raise GraphQLError(str(exc), extensions={"code": VALIDATION_ERROR}) from exc
        return to_user_connection(page, after=after)
