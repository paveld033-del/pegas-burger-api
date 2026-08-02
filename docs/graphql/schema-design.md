# Schema design

The schema models the business domain, not database tables. `schema/schema.graphql`
is generated from code (`make schema`) and is the reviewed public contract.

## Conventions

- `camelCase` fields / `PascalCase` types in SDL; `snake_case` in Python
  (Strawberry auto-converts).
- Types are nouns (`User`, `AuthSession`); mutations are verbs
  (`registerUser`, `deactivateCurrentUser`).
- Booleans read as predicates: `isActive`, `isRevoked`, `hasNextPage`.
- Inputs end in `Input`; mutation results end in `Payload`; list contracts are
  `*Connection`/`*Edge` + `PageInfo`.
- Scalars: `DateTime` (ISO-8601, always timezone-aware UTC), `ID` (opaque —
  currently UUIDv7 text; clients must not parse it). Money, if it ever
  appears, will be `{amount: Int (minor units), currency: CurrencyCode}` —
  never Float.
- Nullability is a promise: non-null means "cannot fail per-field". New fields
  ship nullable unless a value provably exists for every historical row.
  `User.sessions` is deliberately nullable so a FORBIDDEN error nulls the
  field, not the whole parent (partial data by design).
- No unbounded lists anywhere: every list field is a connection or has a
  clamped page size.

## Ownership

Each module owns its slice (`modules/<m>/presentation/graphql/`): users owns
`User`, `UserConnection`, user queries/mutations; auth owns auth payloads and
`AuthSession`. `app/graphql/schema.py` only merges. A field that reaches
across modules (e.g. `User.sessions`, owned by users but reading auth data)
needs review from both owners. Breaking changes are blocked by CI regardless
of owner (schema-evolution.md).

## IDs and client caching

UUIDv7 ids are globally unique and stable across deployments — sufficient for
Apollo/urql normalized caches (`id` field present on every cacheable type).
The Relay `Node` interface / global base64 ids are deferred until a client
actually adopts Relay: adding them later is additive (implement `node(id:)`
alongside existing fields), while carrying them unused is dead weight.

## File uploads (extension point)

GraphQL multipart uploads are disabled (`multipart_uploads_enabled=False`).
When files arrive, the flow is: `createUpload` mutation → validate
name/type/size + permission → short-lived pre-signed PUT URL (S3-compatible:
Hetzner Object Storage, S3, R2; MinIO profile locally) → client uploads
directly → `completeUpload` mutation verifies object existence/size before
the file becomes visible; virus scanning hooks into a background worker.
Binary bytes never transit the GraphQL worker.
