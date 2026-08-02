from app.graphql.complexity import CostSettings, estimate_cost
from graphql import parse

SETTINGS = CostSettings(default_page_size=20, max_page_size=100)


def cost(query: str, variables: dict | None = None) -> int:
    return estimate_cost(parse(query), variables, SETTINGS)


def test_flat_query_counts_fields():
    assert cost("query Q { currentUser { id email } }") == 3  # root + 2 scalars


def test_list_field_multiplies_children():
    q = "query Q { users(first: 10) { nodes { id } } }"
    # users=1 + 10 * (nodes=1 + 1*(id=1)) = 21
    assert cost(q) == 21


def test_variable_first_is_respected():
    q = "query Q($n: Int) { users(first: $n) { nodes { id } } }"
    assert cost(q, {"n": 50}) == 101
    # unknown variable value falls back to the default page size
    assert cost(q, {}) == 41


def test_first_is_clamped_to_max_page_size():
    q = "query Q { users(first: 100000) { nodes { id } } }"
    assert cost(q) == 201  # clamped to 100


def test_fragments_are_counted():
    q = """
    query Q { currentUser { ...Fields } }
    fragment Fields on User { id email fullName }
    """
    assert cost(q) == 4


def test_nested_selections_amplify():
    shallow = cost("query Q { users(first: 10) { nodes { id } } }")
    nested = cost("query Q { users(first: 10) { nodes { sessions { id userAgent } } } }")
    assert nested > shallow


def test_only_named_operation_is_counted():
    q = """
    query A { currentUser { id } }
    query B { users(first: 100) { nodes { id } } }
    """
    assert estimate_cost(parse(q), None, SETTINGS, "A") == 2
