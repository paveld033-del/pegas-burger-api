# Error contract

One pipeline: domain/application error → GraphQL-safe representation.
Implemented in `app/graphql/errors.py` (mapping) and
`app/graphql/extensions/error_masking.py` (masking).

## Three channels

1. **Expected business outcomes** → typed payload errors, part of `data`:

```graphql
type UserError { code: String!  message: String!  field: String }
type UpdateUserPayload { user: User  errors: [UserError!]! }
```

   Clients branch on `payload.errors[].code`, render `message`, highlight
   `field`. The mutation still returns HTTP 200 — this is not a transport
   failure.

2. **Auth / transport-level failures** → top-level GraphQL `errors` with
   `extensions.code` (UNAUTHENTICATED, FORBIDDEN, plus guard rejections:
   QUERY_TOO_COMPLEX, UNKNOWN_OPERATION, OPERATION_TIMEOUT, RATE_LIMITED).

3. **Unexpected errors** → masked. The client sees exactly
   `{"message": "Internal server error", "extensions": {"code": "INTERNAL_ERROR", "requestId": "..."}}`;
   full details (with stack trace) go to server logs keyed by that requestId.

## Stable codes

UNAUTHENTICATED · FORBIDDEN · NOT_FOUND · VALIDATION_ERROR · CONFLICT ·
RATE_LIMITED · QUERY_TOO_COMPLEX · OPERATION_TIMEOUT · UNKNOWN_OPERATION ·
INTERNAL_ERROR — machine-readable, never renamed silently (treated as schema
contract).

## Rules

- Never expose: exception class names, tracebacks, SQL, constraint/table
  names, hostnames, file paths, third-party error bodies (tested in
  tests/api/test_security_api.py).
- Auth failures are deliberately uniform: unknown email and wrong password
  produce identical errors (no enumeration).
- Mutations with important atomicity fail whole: one transaction per mutation
  use case, so a payload either reflects the committed state or carries
  errors — never a half-applied operation.
- Not every failure becomes a union type: one `UserError` shape keeps the
  frontend contract small; unions can be introduced per-mutation later if a
  client genuinely needs discriminated handling.
