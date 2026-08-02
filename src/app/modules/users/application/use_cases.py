"""Users use cases: the only entry points into the users business logic."""

import uuid

from app.modules.users.application.dto import (
    ListUsersQuery,
    RegisterUserCommand,
    UpdateUserCommand,
    UserDTO,
    UserPage,
)
from app.modules.users.application.interfaces import UsersUnitOfWorkFactory
from app.modules.users.domain.entities import User
from app.modules.users.domain.exceptions import (
    EmailAlreadyExistsError,
    UserNotFoundError,
)
from app.modules.users.domain.value_objects import Email, RawPassword
from app.shared.cursor import Cursor, InvalidCursorError
from app.shared.interfaces import PasswordHasher


class RegisterUserUseCase:
    def __init__(self, uow_factory: UsersUnitOfWorkFactory, hasher: PasswordHasher) -> None:
        self._uow_factory = uow_factory
        self._hasher = hasher

    async def execute(self, command: RegisterUserCommand) -> UserDTO:
        email = Email(command.email)
        password = RawPassword(command.password)
        # Hash outside the transaction: Argon2 is CPU-heavy on purpose and
        # must not extend the DB transaction lifetime.
        password_hash = self._hasher.hash(password.value)
        async with self._uow_factory() as uow:
            if await uow.users.get_by_email(str(email)) is not None:
                raise EmailAlreadyExistsError
            user = User.register(
                id=uuid.uuid7(),
                email=email,
                password_hash=password_hash,
                full_name=command.full_name,
            )
            uow.users.add(user)
            # A concurrent duplicate registration slips past the pre-check;
            # the unique constraint is the real guard (mapped in the repo).
            await uow.commit()
        return UserDTO.from_entity(user)


class GetUserUseCase:
    def __init__(self, uow_factory: UsersUnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(self, user_id: uuid.UUID) -> UserDTO:
        async with self._uow_factory() as uow:
            user = await uow.users.get_by_id(user_id)
        if user is None:
            raise UserNotFoundError
        return UserDTO.from_entity(user)


class ListUsersUseCase:
    def __init__(self, uow_factory: UsersUnitOfWorkFactory, max_page_size: int) -> None:
        self._uow_factory = uow_factory
        self._max_page_size = max_page_size

    async def execute(self, query: ListUsersQuery) -> UserPage:
        if query.first < 1:
            raise InvalidCursorError("page size must be positive")
        limit = min(query.first, self._max_page_size)
        after = Cursor.decode(query.after_cursor) if query.after_cursor else None
        async with self._uow_factory() as uow:
            # Fetch one extra row to learn whether a next page exists.
            users = await uow.users.list_page(
                limit=limit + 1,
                after=after,
                search=query.search,
                include_inactive=query.include_inactive,
            )
        has_next = len(users) > limit
        page = users[:limit]
        end_cursor = (
            Cursor(created_at=page[-1].created_at, id=page[-1].id).encode() if page else None
        )
        return UserPage(
            items=[UserDTO.from_entity(u) for u in page],
            end_cursor=end_cursor,
            has_next_page=has_next,
        )


class UpdateUserUseCase:
    def __init__(self, uow_factory: UsersUnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(self, command: UpdateUserCommand) -> UserDTO:
        async with self._uow_factory() as uow:
            user = await uow.users.get_by_id(command.user_id)
            if user is None:
                raise UserNotFoundError
            expected_version = (
                command.expected_version if command.expected_version is not None else user.version
            )
            if command.full_name is not None:
                user.rename(command.full_name)
            await uow.users.save(user, expected_version=expected_version)
            await uow.commit()
        return UserDTO.from_entity(user)


class DeactivateUserUseCase:
    def __init__(self, uow_factory: UsersUnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(self, user_id: uuid.UUID) -> UserDTO:
        async with self._uow_factory() as uow:
            user = await uow.users.get_by_id(user_id)
            if user is None:
                raise UserNotFoundError
            user.deactivate()
            await uow.users.save(user, expected_version=user.version)
            await uow.commit()
        return UserDTO.from_entity(user)


class GetUsersByIdsUseCase:
    """Read-side batch fetch used by the GraphQL DataLoader."""

    def __init__(self, uow_factory: UsersUnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(self, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, UserDTO]:
        async with self._uow_factory() as uow:
            users = await uow.users.get_many_by_ids(user_ids)
        return {u.id: UserDTO.from_entity(u) for u in users}
