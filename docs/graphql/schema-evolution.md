# Schema evolution

One endpoint, one version, forever: `/graphql`. No `/graphql/v2`.

## How change ships

- **Additive** (new types, new nullable fields, new optional arguments): ship
  freely.
- **Behavioural change**: add a new field next to the old one; never silently
  change what an existing field returns.
- **Removal**: deprecate first —

  ```graphql
  fullName: String! @deprecated(reason: "Use displayName. Removal after 2026-12-01.")
  ```

  then verify nothing selects it. Because production executes only
  persisted-manifest operations, grepping the manifest answers "does any
  shipped client still use this field" definitively; `graphql_operations_total`
  tells you whether old clients still run at all. Remove after the announced
  window as an explicit, reviewed breaking change.

## CI enforcement (every PR)

1. **SDL drift**: `schema/schema.graphql` must equal the code-generated SDL —
   every schema change is visible in review.
2. **Breaking-change gate**: `@graphql-inspector/cli diff` against `main`
   fails on: field/type removal, nullable→non-null, field type change, enum
   value removal, incompatible argument changes. (Node-based tool, pinned to
   an exact version, CI-only — it never enters the production image.)
3. **Manifest validity**: every persisted operation must validate against the
   new schema — a break that would strand a shipped client operation fails
   here even if the diff gate were bypassed.

An intentional break therefore requires updating the SDL and the manifest in
the same PR — the break is explicit, reviewed, and accompanied by a release
note (what changed, deprecations, removal dates).
