"""Validate committed SDL and the persisted-operations manifest.

Checks (used locally and in CI):

1. schema/schema.graphql matches the code-generated SDL (no drift);
2. every manifest operation parses, matches its SHA-256 hash and validates
   against the current schema;
3. every manifest operation has a name.

Usage:
    uv run python -m app.graphql.validate_schema
"""

import json
import sys
from pathlib import Path

from app.graphql.export_schema import render_sdl
from app.graphql.operation_registry import OperationRegistry
from app.graphql.schema import build_export_schema
from graphql import parse, validate

SCHEMA_PATH = Path("schema/schema.graphql")
MANIFEST_PATH = Path("graphql/operations/manifest.json")


def check_sdl_drift() -> list[str]:
    if not SCHEMA_PATH.exists():
        return [
            f"{SCHEMA_PATH} is missing; run: "
            f"uv run python -m app.graphql.export_schema {SCHEMA_PATH}"
        ]
    committed = SCHEMA_PATH.read_text(encoding="utf-8").replace("\r\n", "\n")
    generated = render_sdl()
    if committed != generated:
        return [
            f"{SCHEMA_PATH} is stale; regenerate with: "
            f"uv run python -m app.graphql.export_schema {SCHEMA_PATH}"
        ]
    return []


def check_manifest() -> list[str]:
    if not MANIFEST_PATH.exists():
        return [f"{MANIFEST_PATH} is missing"]
    problems: list[str] = []
    try:
        registry = OperationRegistry.load(MANIFEST_PATH)
    except (ValueError, KeyError) as exc:
        return [f"manifest is invalid: {exc}"]

    if not registry.known_names:
        problems.append("manifest contains no operations")

    schema = build_export_schema()._schema
    raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for entry in raw["operations"]:
        name = entry.get("name", "<unnamed>")
        try:
            document = parse(entry["document"])
        except Exception as exc:
            problems.append(f"operation {name!r} does not parse: {exc}")
            continue
        errors = validate(schema, document)
        problems.extend(f"operation {name!r} invalid: {e.message}" for e in errors)
    return problems


def main() -> int:
    problems = check_sdl_drift() + check_manifest()
    for problem in problems:
        sys.stderr.write(f"ERROR: {problem}\n")
    if problems:
        return 1
    sys.stdout.write("schema and persisted operations are valid\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
