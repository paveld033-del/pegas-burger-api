"""Heuristic query cost estimation.

Cost model (documented in docs/graphql/security.md):

    cost(scalar field)     = 1
    cost(object field)     = 1 + sum(children)
    cost(list field)       = 1 + page_size * sum(children)

`page_size` is the field's `first` argument (literal or variable value),
falling back to the configured default.  The estimate runs on the parsed
AST before execution, so an over-budget operation costs almost nothing.
"""

from dataclasses import dataclass
from typing import Any

from graphql import (
    DocumentNode,
    FieldNode,
    FragmentDefinitionNode,
    FragmentSpreadNode,
    InlineFragmentNode,
    IntValueNode,
    OperationDefinitionNode,
    SelectionSetNode,
    VariableNode,
)


@dataclass(frozen=True, slots=True)
class CostSettings:
    default_page_size: int
    max_page_size: int


def estimate_cost(
    document: DocumentNode,
    variables: dict[str, Any] | None,
    settings: CostSettings,
    operation_name: str | None = None,
) -> int:
    fragments: dict[str, FragmentDefinitionNode] = {
        d.name.value: d for d in document.definitions if isinstance(d, FragmentDefinitionNode)
    }
    variables = variables or {}
    total = 0
    for definition in document.definitions:
        if not isinstance(definition, OperationDefinitionNode):
            continue
        if operation_name and definition.name and definition.name.value != operation_name:
            continue
        if definition.selection_set:
            total += _selection_set_cost(
                definition.selection_set, fragments, variables, settings, depth=0
            )
    return total


_MAX_FRAGMENT_DEPTH = 32


def _selection_set_cost(
    selection_set: SelectionSetNode,
    fragments: dict[str, FragmentDefinitionNode],
    variables: dict[str, Any],
    settings: CostSettings,
    depth: int,
) -> int:
    if depth > _MAX_FRAGMENT_DEPTH:  # cyclic fragments are invalid anyway
        return 0
    cost = 0
    for selection in selection_set.selections:
        if isinstance(selection, FieldNode):
            children = (
                _selection_set_cost(
                    selection.selection_set, fragments, variables, settings, depth + 1
                )
                if selection.selection_set
                else 0
            )
            multiplier = _list_multiplier(selection, variables, settings)
            cost += 1 + multiplier * children
        elif isinstance(selection, FragmentSpreadNode):
            fragment = fragments.get(selection.name.value)
            if fragment and fragment.selection_set:
                cost += _selection_set_cost(
                    fragment.selection_set, fragments, variables, settings, depth + 1
                )
        elif isinstance(selection, InlineFragmentNode) and selection.selection_set:
            cost += _selection_set_cost(
                selection.selection_set, fragments, variables, settings, depth + 1
            )
    return cost


def _list_multiplier(field: FieldNode, variables: dict[str, Any], settings: CostSettings) -> int:
    for argument in field.arguments or ():
        if argument.name.value != "first":
            continue
        value: Any = None
        if isinstance(argument.value, IntValueNode):
            value = int(argument.value.value)
        elif isinstance(argument.value, VariableNode):
            value = variables.get(argument.value.name.value)
        if isinstance(value, int):
            return max(1, min(value, settings.max_page_size))
        return settings.default_page_size
    return 1
