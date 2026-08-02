# Persisted (trusted) operations

Production accepts **only** operations from a build-time manifest — arbitrary
query text is rejected before parsing. This shrinks the attack surface to the
exact set of operations the first-party clients ship.

## Layout

```text
graphql/operations/
├── manifest.json      # generated — name, sha256, canonical document
└── examples/*.graphql # source of truth, one named operation per file
```

## Workflow

1. Add or edit an operation in `graphql/operations/examples/`.
2. `make manifest` — rebuilds `manifest.json` (deterministic: sorted by name,
   LF newlines, hash = sha256 of the canonical document) and validates every
   operation against the current schema.
3. Commit both; CI re-validates (invalid or stale manifests fail the build).
4. The manifest ships **inside the image**, so a deploy atomically updates
   code, schema and the allowed-operations set. Staging exercises the new
   manifest before production promotes the same artifact.

## Request forms

```jsonc
// Apollo-style persisted query
{
  "operationName": "CurrentUser",
  "variables": {},
  "extensions": { "persistedQuery": { "sha256Hash": "<sha256>" } }
}
// documentId form
{ "documentId": "sha256:<sha256>", "variables": {} }
```

A known hash makes the guard substitute the canonical text and execution
proceeds — this works in every environment, which is why deployment smoke
tests use it. Unknown hash → 400 `UNKNOWN_OPERATION`. Raw `query` text is
allowed in dev/staging and rejected in production
(`GRAPHQL_TRUSTED_DOCUMENTS_ONLY=true`).

## Modes

| Mode | Raw queries | IDE | Introspection |
|---|---|---|---|
| development | allowed | on | on |
| staging | allowed (to test new manifests) | opt-in | opt-in |
| production | rejected | off | off |

## Limits of the mechanism

Trusted documents are **not** authorization, rate limiting or cost control —
those layers stay active: a trusted operation can still be sent too often or
with hostile variables. If a public third-party GraphQL API is ever offered,
disable trusted-only mode for those clients and rely on the remaining layers.
