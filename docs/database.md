# Database

## Stack

PostgreSQL 17 · SQLAlchemy 2 async · psycopg 3 · Alembic. Rationale in
[ADR 0004](adr/0004-postgresql.md).

## Sessions & transactions

```mermaid
sequenceDiagram
    participant R as Resolver
    participant U as Use case
    participant W as UnitOfWork
    participant S as AsyncSession
    R->>U: execute(command)
    U->>W: async with uow_factory()
    W->>S: open session (from pool)
    U->>S: repository calls (SELECT/INSERT/UPDATE)
    U->>W: commit()  ← only here, never in repositories
    W->>S: COMMIT (IntegrityError → domain error)
    W->>S: close (returns connection to pool)
```

Rules enforced by the code layout:
- one engine per process (lifespan), one short-lived session per unit of work;
- **never** one session per GraphQL request — sibling resolvers run
  concurrently and `AsyncSession` is not task-safe; DataLoader batches open
  their own sessions;
- no network calls inside an open transaction (Argon2 hashing happens before
  the UoW opens);
- no unbounded SELECTs — every list query is keyset-paginated with a clamped
  limit;
- no lazy loading: repositories return plain entities, related data loads
  through explicit batch queries (DataLoader), so N+1 can't hide (guarded by
  query-count tests in `tests/api/test_n_plus_one.py`).

## Pool arithmetic

Per replica: `DB_POOL_SIZE` (10) + `DB_MAX_OVERFLOW` (5). With 2 replicas:
≤30 connections; PostgreSQL default `max_connections=100` leaves comfortable
headroom for migrations, backups and psql. Scaling replicas multiplies this —
recompute before every scale-up.

**PgBouncer** (stage 2, not enabled by default): put it in transaction-pooling
mode between API and PostgreSQL when connection count, not query time, becomes
the limit. Requirements: no session state, and disable psycopg's prepared
statements (`connect_args={"prepare_threshold": None}`) because transaction
pooling breaks them. Local development never needs it.

## Migrations

- Autogenerate with a stable naming convention (deterministic constraint
  names): `make migration m="add orders"` — always review the generated file.
- Applied by a **one-shot job** (`compose run --rm migrate`) before new code
  receives traffic; API containers never migrate at startup (N replicas racing
  DDL is how you corrupt a deploy).
- CI proves: migrations apply to an empty database, `downgrade base` works,
  and `Base.metadata` matches migrations exactly (drift test).

### Expand/contract (zero-downtime changes)

During a rolling deploy old and new code run simultaneously; rollback keeps
the newer schema. Therefore every change ships in compatible phases:

| Change | Expand (release N) | Contract (release N+1+) |
|---|---|---|
| add column | add as NULL-able / with DEFAULT | tighten to NOT NULL after backfill |
| rename column | add new column, dual-write, backfill | drop old column when no code reads it |
| drop column | stop reading/writing it | drop in a later release |
| add index | `CREATE INDEX CONCURRENTLY` (non-transactional migration) | — |

Never in one release: rename in place, type changes that rewrite the table,
NOT NULL without a default on a populated table.

## Conventions

- UUIDv7 PKs (time-ordered → b-tree friendly); `TIMESTAMPTZ` UTC everywhere.
- Unique constraints are the source of truth (`uq_users_email`); the
  duplicate-email race resolves at COMMIT and maps to a typed `CONFLICT`
  error — the pre-check only improves the common-case message.
- Keyset pagination index: `ix_users_created_at_id (created_at, id)` scanned
  backwards for the `DESC, DESC` ordering.
- Optimistic locking: `users.version` guarded by
  `UPDATE ... WHERE version = :expected`; a lost race raises `StaleUserError`
  → GraphQL `CONFLICT`.

## Slow-query workflow

Enable `pg_stat_statements` in postgres (add to compose command:
`-c shared_preload_libraries=pg_stat_statements`), then:

```sql
SELECT round(total_exec_time) AS ms, calls, query
FROM pg_stat_statements ORDER BY total_exec_time DESC LIMIT 10;
```

`EXPLAIN (ANALYZE, BUFFERS)` the offenders; add indexes for **measured**
access paths only.
