"""GraphQL input types owned by the users module."""

from enum import Enum

import strawberry


@strawberry.input
class UserFilterInput:
    search: str | None = strawberry.field(
        default=None, description="Case-insensitive substring match on the full name."
    )
    include_inactive: bool = strawberry.field(
        default=False, description="Admins only: include deactivated accounts."
    )


@strawberry.enum(name="UserOrder")
class UserOrderType(Enum):
    """Stable orderings supported by the users connection."""

    CREATED_AT_DESC = "created_at_desc"


@strawberry.input
class UpdateUserInput:
    full_name: str | None = None
    expected_version: int | None = strawberry.field(
        default=None,
        description="Optimistic-locking guard; pass the last seen user.version.",
    )
