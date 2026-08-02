# ADR 0001: Modular monolith, not microservices

Status: accepted · Date: 2026-08-02

## Context
Target scale is thousands of active users and hundreds of concurrent
connections on a single VPS, built by a small team, with multi-year evolution
expected.

## Decision
One deployable FastAPI application organised as business modules
(`users`, `auth`, …), each with internal clean-architecture layers.
Modules communicate through application-layer interfaces in-process.

## Consequences
- One image, one deploy, one database: minimal infra and cognitive cost.
- Horizontal scaling by container replicas behind Traefik (app is stateless).
- Module boundaries (own domain, own schema slice, ports between modules)
  keep later extraction into services possible — see docs/scaling.md stage 4.
- We accept: a bad deploy affects the whole API (mitigated by health-gated
  start-first deploys and rollback), and modules share one PostgreSQL.

## Alternatives rejected
- **Microservices**: network boundaries, distributed transactions, per-service
  CI/CD and observability — unjustifiable overhead at this scale.
- **Single-layer "flat" app**: cheaper to start, but couples business rules to
  frameworks, making tests slower and future changes riskier.
