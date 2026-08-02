# ADR 0004: PostgreSQL 17 + SQLAlchemy 2 async + psycopg 3 + Alembic

Status: accepted · Date: 2026-08-02

## Context
The system needs one durable relational store for users and sessions with
room to grow (indexes, constraints, migrations, later read replicas).

## Decision
- PostgreSQL 17 (official image locally, any managed PG later).
- SQLAlchemy 2.x async engine, typed declarative models, one engine per
  process, sessions per unit of work.
- psycopg 3 (async, actively maintained, official successor of psycopg2;
  binary wheels for painless installs). asyncpg was the runner-up — faster in
  microbenchmarks, but psycopg3 has first-class SQLAlchemy support and one
  driver for sync (alembic) and async (app) simplifies operations.
- Alembic migrations, run as a one-shot job before traffic switches, never by
  API containers at startup.
- UUIDv7 primary keys via stdlib `uuid.uuid7()` (Python 3.14): time-ordered →
  index-friendly inserts, no sequence contention, safe to expose.
- Timestamps: `TIMESTAMPTZ`, UTC only, timezone-aware `datetime` end to end.
- Optimistic locking (`version` int column) on conflict-prone rows (users).

## Consequences
- Pool sizing is explicit configuration (`DB_POOL_SIZE` × replicas must stay
  under PostgreSQL `max_connections`; see docs/database.md for the arithmetic
  and the PgBouncer escape hatch).
- Repositories map rows ⇆ entities by hand — a few lines each, in exchange
  for a framework-free domain.
