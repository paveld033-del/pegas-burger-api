"""Deterministic schema composition.

Each business module contributes its Query/Mutation part; this file merges
them and wires demand-control extensions.  The schema builds without any
runtime state, so `export_schema` produces identical SDL on every run.
"""

import strawberry
from graphql.validation import NoSchemaIntrospectionCustomRule
from strawberry.extensions import (
    AddValidationRules,
    MaxAliasesLimiter,
    MaxTokensLimiter,
    ParserCache,
    QueryDepthLimiter,
    ValidationCache,
)
from strawberry.schema.config import StrawberryConfig
from strawberry.tools import merge_types

from app.core.config import Settings
from app.graphql.extensions.error_masking import ErrorMaskingExtension
from app.graphql.extensions.operation_logging import OperationLoggingExtension
from app.graphql.validation_rules import (
    create_max_root_fields_rule,
    create_require_operation_name_rule,
)
from app.modules.auth.presentation.graphql.mutations import AuthMutation
from app.modules.users.presentation.graphql.mutations import UsersMutation
from app.modules.users.presentation.graphql.queries import UsersQuery
from graphql import ASTValidationRule

Query = merge_types("Query", (UsersQuery,))
Mutation = merge_types("Mutation", (AuthMutation, UsersMutation))


def build_schema(
    settings: Settings, *, known_operations: frozenset[str] = frozenset()
) -> strawberry.Schema:
    validation_rules: list[type[ASTValidationRule]] = [
        create_max_root_fields_rule(settings.graphql_max_root_fields)
    ]
    if settings.graphql_require_operation_name:
        validation_rules.append(create_require_operation_name_rule())
    if not settings.graphql_allow_introspection:
        validation_rules.append(NoSchemaIntrospectionCustomRule)

    extensions = [
        lambda: ParserCache(maxsize=128),
        lambda: ValidationCache(maxsize=128),
        lambda: MaxTokensLimiter(max_token_count=settings.graphql_max_tokens),
        lambda: QueryDepthLimiter(max_depth=settings.graphql_max_depth),
        lambda: MaxAliasesLimiter(max_alias_count=settings.graphql_max_aliases),
        lambda: AddValidationRules(validation_rules),
        lambda: OperationLoggingExtension(
            known_operations=known_operations, slow_ms=settings.slow_operation_ms
        ),
        ErrorMaskingExtension,
    ]

    return strawberry.Schema(
        query=Query,
        mutation=Mutation,
        config=StrawberryConfig(auto_camel_case=True),
        extensions=extensions,
    )


def build_export_schema() -> strawberry.Schema:
    """Schema without runtime extensions — used only for SDL export/diff."""
    return strawberry.Schema(
        query=Query, mutation=Mutation, config=StrawberryConfig(auto_camel_case=True)
    )
