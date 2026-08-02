"""Users mutation resolvers with typed error payloads."""

import strawberry
from strawberry.types import Info

from app.graphql.errors import UserError, to_user_error
from app.graphql.permissions import IsAuthenticated
from app.modules.users.application.dto import UpdateUserCommand
from app.modules.users.domain.exceptions import UsersDomainError
from app.modules.users.presentation.graphql.inputs import UpdateUserInput
from app.modules.users.presentation.graphql.mappers import to_user_type
from app.modules.users.presentation.graphql.types import UserType


@strawberry.type
class UpdateUserPayload:
    user: UserType | None
    errors: list[UserError]


@strawberry.type
class DeactivateUserPayload:
    user: UserType | None
    errors: list[UserError]


@strawberry.type
class UsersMutation:
    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def update_current_user(self, info: Info, input: UpdateUserInput) -> UpdateUserPayload:
        principal = info.context.principal
        assert principal is not None  # guaranteed by IsAuthenticated  # noqa: S101
        command = UpdateUserCommand(
            user_id=principal.user_id,
            full_name=input.full_name,
            expected_version=input.expected_version,
        )
        try:
            dto = await info.context.container.update_user().execute(command)
        except UsersDomainError as exc:
            return UpdateUserPayload(user=None, errors=[to_user_error(exc)])
        info.context.loaders.prime_user(dto)
        return UpdateUserPayload(user=to_user_type(dto), errors=[])

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    async def deactivate_current_user(self, info: Info) -> DeactivateUserPayload:
        principal = info.context.principal
        assert principal is not None  # noqa: S101
        try:
            dto = await info.context.container.deactivate_user().execute(principal.user_id)
        except UsersDomainError as exc:
            return DeactivateUserPayload(user=None, errors=[to_user_error(exc)])
        # Deactivation invalidates every session: tokens must stop working.
        await info.context.container.revoke_all_sessions().execute(principal.user_id)
        info.context.loaders.invalidate_user(dto.id)
        return DeactivateUserPayload(user=to_user_type(dto), errors=[])
