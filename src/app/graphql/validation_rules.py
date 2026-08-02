"""Custom graphql-core validation rules (attached via AddValidationRules)."""

from graphql.validation import ValidationContext

from graphql import GraphQLError, OperationDefinitionNode, ValidationRule


def create_require_operation_name_rule() -> type[ValidationRule]:
    class RequireOperationNameRule(ValidationRule):
        def enter_operation_definition(self, node: OperationDefinitionNode, *_args: object) -> None:
            if node.name is None:
                self.report_error(
                    GraphQLError(
                        "anonymous operations are not allowed",
                        nodes=[node],
                        extensions={"code": "VALIDATION_ERROR"},
                    )
                )

    return RequireOperationNameRule


def create_max_root_fields_rule(max_root_fields: int) -> type[ValidationRule]:
    class MaxRootFieldsRule(ValidationRule):
        def __init__(self, context: ValidationContext) -> None:
            super().__init__(context)

        def enter_operation_definition(self, node: OperationDefinitionNode, *_args: object) -> None:
            count = len(node.selection_set.selections) if node.selection_set else 0
            if count > max_root_fields:
                self.report_error(
                    GraphQLError(
                        f"operation selects {count} root fields, maximum is {max_root_fields}",
                        nodes=[node],
                        extensions={"code": "QUERY_TOO_COMPLEX"},
                    )
                )

    return MaxRootFieldsRule
