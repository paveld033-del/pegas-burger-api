"""GraphQL HTTP endpoint wiring (FastAPI router + typed context)."""

import uuid

from fastapi import Request, Response
from strawberry.fastapi import GraphQLRouter

from app.bootstrap import Container
from app.core.security import TokenError
from app.graphql.context import GraphQLContext, Principal
from app.graphql.schema import build_schema


def _resolve_principal(request: Request, container: Container) -> Principal | None:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    token = header[7:].strip()
    try:
        claims = container.token_service.decode_access_token(token)
    except TokenError:
        # Invalid/expired token → anonymous; protected fields will return
        # UNAUTHENTICATED. Access tokens are short-lived by design.
        return None
    return Principal(user_id=claims.user_id, session_id=claims.session_id, role=claims.role)


def build_graphql_router(
    container: Container, *, known_operations: frozenset[str] = frozenset()
) -> GraphQLRouter[GraphQLContext, None]:
    settings = container.settings
    schema = build_schema(settings, known_operations=known_operations)

    async def get_context(request: Request, response: Response) -> GraphQLContext:
        request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
        context = GraphQLContext(
            container=container,
            principal=_resolve_principal(request, container),
            request_id=request_id,
        )
        context.request = request
        context.response = response
        return context

    return GraphQLRouter(
        schema,
        path="/graphql",
        context_getter=get_context,
        graphql_ide="graphiql" if settings.graphql_ide_enabled else None,
        allow_queries_via_get=False,  # mutations-via-GET impossible; CSRF surface smaller
        multipart_uploads_enabled=False,  # uploads go through pre-signed URLs, not GraphQL
    )
