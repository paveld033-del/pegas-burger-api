# GraphQL security & demand control

One HTTP request is not one unit of work in GraphQL — a single document can
be arbitrarily expensive. Controls are layered; each is configured by env
vars with safe production defaults and covered by tests
(`tests/graphql/test_guard.py`, `tests/api/test_security_api.py`).

## Layer 0 — edge (Traefik)

Per-IP rate limit (avg 50 rps, burst 100), request body buffering cap
(100 KiB), TLS, security headers.

## Layer 1 — ASGI guard (before parsing; `app/graphql/guard.py`)

| Control | Default | Rejection |
|---|---|---|
| Body size | 100 KiB (`GRAPHQL_MAX_BODY_BYTES`) | 413 `VALIDATION_ERROR` |
| JSON batching | always rejected | 400 `VALIDATION_ERROR` |
| Trusted documents | prod: only known sha256 hashes execute | 400 `UNKNOWN_OPERATION` |
| Cost estimate | ≤1000 authed / ≤100 anonymous | 400 `QUERY_TOO_COMPLEX` |
| Wall-clock timeout | 10 s (`GRAPHQL_OPERATION_TIMEOUT_SECONDS`) | 504 `OPERATION_TIMEOUT` |

Cost model (`app/graphql/complexity.py`): scalar = 1; object = 1 + children;
list field with `first` = 1 + first × children (first clamped to the max page
size, variables resolved, fragments expanded). Deliberately simple and
documented — it bounds amplification (`users(first:100){...{...}}` blowups)
without a full type-aware analyzer. Limits are per-operation; per-client
budgets (points/hour, GitHub-style) are an extension point once client
identity exists at the guard.

## Layer 2 — validation rules (parse/validate, before execution)

- `MaxTokensLimiter` 1000 tokens; `QueryDepthLimiter` depth 10;
  `MaxAliasesLimiter` 10 aliases (Strawberry built-ins).
- Max 10 root fields; anonymous operations rejected in production
  (custom rules, `app/graphql/validation_rules.py`).
- Introspection disabled in production (`NoSchemaIntrospectionCustomRule`) —
  a hardening layer, not the security boundary; the schema is not the secret,
  the data is.

## Layer 3 — resolvers & application

- Field permissions (`IsAuthenticated`/`IsAdmin`) are coarse gates only;
  object-level authorization re-checks inside resolvers/use cases (sessions
  visible to owner/admin only), and repository queries scope data — never
  "load everything, filter in Python".
- Page size re-validated in the resolver (defense in depth vs the cost
  estimate).
- Login/refresh throttling + Argon2 cost make credential stuffing expensive.

## Layer 4 — output

Error masking with correlation IDs (see error-contract.md); logs and metrics
never contain documents, variables or unbounded label values
(docs/observability.md).

## Production posture (enforced at startup by Settings)

Trusted-documents-only, named operations only, IDE off, introspection off,
Secure cookies, strong keys — a violating configuration refuses to boot,
fails its health gate, and the deploy auto-rolls back.
