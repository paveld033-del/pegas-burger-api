"""Auth mutations: register, login, refresh (rotation), logout.

The refresh token travels in an HttpOnly cookie for browser clients and is
also returned in the payload for native/mobile clients.  CSRF exposure is
limited because every mutation requires a JSON POST (non-simple request →
CORS preflight) and the cookie is SameSite=Strict.
"""

import strawberry
from strawberry.types import Info

from app.core.config import Settings
from app.graphql.errors import UserError, to_user_error
from app.graphql.permissions import IsAuthenticated
from app.modules.auth.application.dto import LoginCommand
from app.modules.auth.domain.exceptions import AuthDomainError
from app.modules.users.application.dto import RegisterUserCommand
from app.modules.users.domain.exceptions import UsersDomainError
from app.modules.users.presentation.graphql.mappers import to_user_type
from app.modules.users.presentation.graphql.types import UserType


@strawberry.input
class RegisterUserInput:
    email: str
    password: str
    full_name: str


@strawberry.input
class LoginInput:
    email: str
    password: str


@strawberry.type
class RegisterUserPayload:
    user: UserType | None
    errors: list[UserError]


@strawberry.type
class LoginPayload:
    user: UserType | None
    access_token: str | None
    errors: list[UserError]


@strawberry.type
class RefreshSessionPayload:
    user: UserType | None
    access_token: str | None
    errors: list[UserError]


@strawberry.type
class LogoutPayload:
    success: bool
    errors: list[UserError]


def _set_refresh_cookie(info: Info, refresh_token: str, settings: Settings) -> None:
    info.context.response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        max_age=settings.refresh_token_ttl_seconds,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="strict",
        path="/graphql",
    )


def _clear_refresh_cookie(info: Info, settings: Settings) -> None:
    info.context.response.delete_cookie(key=settings.refresh_cookie_name, path="/graphql")


def _client_key(info: Info) -> str:
    request = info.context.request
    client = getattr(request, "client", None)
    return client.host if client else "unknown"


def _user_agent(info: Info) -> str:
    return str(info.context.request.headers.get("user-agent", ""))


@strawberry.type
class AuthMutation:
    @strawberry.mutation(description="Create an account. Does not log the user in.")
    async def register_user(self, info: Info, input: RegisterUserInput) -> RegisterUserPayload:
        command = RegisterUserCommand(
            email=input.email, password=input.password, full_name=input.full_name
        )
        try:
            dto = await info.context.container.register_user().execute(command)
        except UsersDomainError as exc:
            return RegisterUserPayload(user=None, errors=[to_user_error(exc)])
        return RegisterUserPayload(user=to_user_type(dto), errors=[])

    @strawberry.mutation(description="Authenticate and start a session.")
    async def login(self, info: Info, input: LoginInput) -> LoginPayload:
        command = LoginCommand(
            email=input.email,
            password=input.password,
            user_agent=_user_agent(info),
            client_key=_client_key(info),
        )
        try:
            result = await info.context.container.login().execute(command)
        except (AuthDomainError, UsersDomainError) as exc:
            return LoginPayload(user=None, access_token=None, errors=[to_user_error(exc)])
        _set_refresh_cookie(info, result.refresh_token, info.context.settings)
        return LoginPayload(
            user=to_user_type(result.user), access_token=result.access_token, errors=[]
        )

    @strawberry.mutation(description="Rotate the refresh token (read from the HttpOnly cookie).")
    async def refresh_session(self, info: Info) -> RefreshSessionPayload:
        settings = info.context.settings
        refresh_token = info.context.request.cookies.get(settings.refresh_cookie_name)
        if not refresh_token:
            return RefreshSessionPayload(
                user=None,
                access_token=None,
                errors=[UserError(code="UNAUTHENTICATED", message="refresh cookie is missing")],
            )
        try:
            result = await info.context.container.refresh_session().execute(
                refresh_token, user_agent=_user_agent(info)
            )
        except AuthDomainError as exc:
            _clear_refresh_cookie(info, settings)
            return RefreshSessionPayload(user=None, access_token=None, errors=[to_user_error(exc)])
        _set_refresh_cookie(info, result.refresh_token, settings)
        return RefreshSessionPayload(
            user=to_user_type(result.user), access_token=result.access_token, errors=[]
        )

    @strawberry.mutation(
        permission_classes=[IsAuthenticated],
        description="Revoke the current session and clear the refresh cookie.",
    )
    async def logout(self, info: Info) -> LogoutPayload:
        principal = info.context.principal
        assert principal is not None  # noqa: S101
        success = await info.context.container.logout().execute(principal.session_id)
        _clear_refresh_cookie(info, info.context.settings)
        return LogoutPayload(success=success, errors=[])
