# Pagination

Relay-style connections over **keyset (seek) pagination** — no OFFSET.

```graphql
users(first: Int = 20, after: String, filter: UserFilterInput,
      orderBy: UserOrder = CREATED_AT_DESC): UserConnection!
```

## Why keyset

OFFSET N scans and discards N rows (cost grows with page depth) and pages
drift when rows are inserted/deleted concurrently. The keyset predicate
`(created_at, id) < (:c, :i)` is a pure index seek on
`ix_users_created_at_id` — O(page) at any depth, stable under writes.

## Contract

- Ordering is total and deterministic: `created_at DESC, id DESC` — `id` is
  the tie-breaker for equal timestamps, and both fields are inside the cursor.
- Cursors are **opaque** (base64 JSON of the ordering key): clients must not
  parse or fabricate them. Malformed cursors → `VALIDATION_ERROR`.
- `first`: default 20, hard max 100 (`GRAPHQL_MAX_PAGE_SIZE`), non-positive
  rejected. The repository fetches `limit+1` rows to compute `hasNextPage`
  without a COUNT.
- `totalCount` exists in the type but is null by default — counting a large
  table on every page is an easy self-DoS; expose it deliberately (estimate or
  cached count) if a product feature demands it.
- Filters are typed inputs (`UserFilterInput`), orderings are enum values —
  never raw SQL fragments from clients.
- Backward pagination (`last/before`) is not implemented until a UI needs it;
  the cursor format already carries everything required.

Adding a new ordering = new enum value + matching composite index + cursor
fields for that ordering. Do not ship the enum value before the index.
