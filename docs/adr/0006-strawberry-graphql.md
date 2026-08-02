# ADR 0006: Strawberry GraphQL as the only public business API

Status: accepted · Date: 2026-08-02

## Context

The product requirement is GraphQL-first: one `/graphql` endpoint for all
business operations, consumed primarily by first-party web/mobile clients.
Only infrastructure endpoints (`/health/live`, `/health/ready`, `/metrics`)
remain plain HTTP, because Docker healthchecks, Traefik and Prometheus must
not depend on the GraphQL layer being healthy.

## Decision

**Strawberry GraphQL** (`strawberry-graphql[fastapi]`) on FastAPI/Uvicorn.

Why Strawberry over the alternatives:

- **Type-annotation-first** design matches a fully typed Python 3.14 codebase;
  the schema is generated from the same type hints mypy checks.
- First-class FastAPI integration (`GraphQLRouter`, typed context), async
  resolvers, built-in `DataLoader`.
- Built-in security extensions we rely on: `QueryDepthLimiter`,
  `MaxAliasesLimiter`, `MaxTokensLimiter`, parser/validation caches.
- Active maintenance and a mypy plugin.

**Graphene** was rejected: its class-based/metaclass API predates modern
typing and its FastAPI story is weaker. **Ariadne** (schema-first) was
rejected because SDL-first splits the source of truth away from the typed
Python code; we still get reviewable SDL by exporting it deterministically to
`schema/schema.graphql` and gating drift in CI ("schema-first thinking,
code-first tooling").

## GraphQL is presentation only

Resolvers live in `modules/*/presentation/graphql/`, are a few lines each,
and only: read typed context → call one use case → map DTO to GraphQL type.
Strawberry never appears in domain or application code, `Info` is never
passed inward, and repositories know nothing about selection sets. This keeps
the transport swappable and the business logic testable without GraphQL.

## Why no REST business endpoints

Two public contracts for the same operations double the testing, security
review, documentation and deprecation surface. First-party clients get
everything they need from GraphQL (typed contract, field selection, one
round-trip composition). Webhooks/integrations, if ever needed, can be added
as explicit endpoints with their own contract at that time.

## Why no federation (yet)

Federation solves multi-team/multi-service schema composition. There is one
team and one service. Module ownership of schema slices
(docs/graphql/schema-design.md) preserves the boundaries a future subgraph
split would need; adding a router today would be pure overhead.

## Why no subscriptions (yet)

No product feature needs server push today. Subscriptions bring WebSocket
session management, per-connection auth re-validation, a shared broker for
multi-replica fan-out, and missed-event semantics. Polling named queries
covers current needs. The extension point and requirements checklist live in
docs/graphql/subscriptions.md; this decision should be revisited only against
a concrete realtime feature.
