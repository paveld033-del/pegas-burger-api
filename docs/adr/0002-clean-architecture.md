# ADR 0002: Pragmatic Clean Architecture without a DI container

Status: accepted · Date: 2026-08-02

## Context
Business logic must stay testable without a database or HTTP stack, and the
team wants to swap infrastructure (e.g. add PgBouncer, change token storage)
without touching domain code.

## Decision
Four layers per module: domain → application → infrastructure/presentation,
with the dependency rule pointing inward. Ports are `typing.Protocol`s defined
where the application layer needs them; infrastructure satisfies them
structurally. All wiring lives in one composition root (`app/bootstrap.py`)
using plain constructors.

## Consequences
- Domain and use cases are tested with in-memory fakes (fast, no DB).
- No DI framework to learn, debug or fight; wiring is greppable Python.
- Protocols exist only at real boundaries (repositories, unit of work,
  password hasher, token issuer) — not one interface per class.
- We accept a little constructor boilerplate in bootstrap.py as the price of
  explicitness.

## Alternatives rejected
- **dependency-injector / punq**: powerful but adds indirection and a runtime
  container for a graph small enough to read in one file.
- **Repository-per-query / generic base repository**: cargo cult; repositories
  here expose only methods use cases actually need.
