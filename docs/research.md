# Research notes

What was consulted while building this template, which decisions came from
where, and what was rejected. Versions were verified against the actual
resolver (`uv lock`, 2026-08) rather than copied from blog posts.

## Sources consulted (primary only)

| Area | Source |
|---|---|
| Python 3.14 | docs.python.org release notes (uuid.uuid7 in stdlib, asyncio.Runner loop_factory) |
| FastAPI | fastapi.tiangolo.com — app factory, lifespan (startup/shutdown deprecated), deployment docs ("one process per container" guidance), middleware ordering |
| Starlette | starlette.io — TrustedHost/CORS middleware semantics, pure-ASGI middleware contract |
| Pydantic v2 / pydantic-settings | docs.pydantic.dev — model_validator, settings sources precedence (init kwargs > env > .env) |
| Uvicorn | uvicorn.org — proxy headers, graceful shutdown flags, uvloop/httptools in `standard` |
| uv | docs.astral.sh/uv — lockfile workflow (`uv sync --locked`, `uv lock --check`), dependency-groups, Docker integration guide (cache mounts, `--no-install-project` layer split, compile bytecode) |
| Ruff | docs.astral.sh/ruff — rule groups, flake8-type-checking caveats with runtime-evaluated annotations |
| SQLAlchemy 2 | docs.sqlalchemy.org — asyncio notes ("AsyncSession is not safe for concurrent tasks"), pooling parameters, 2.0 typed declarative |
| Alembic | alembic.sqlalchemy.org — async env template, autogenerate + naming conventions, batch/online DDL caveats |
| psycopg 3 | psycopg.org — async support, ProactorEventLoop limitation on Windows, prepared statements vs PgBouncer transaction pooling |
| PostgreSQL 17 | postgresql.org/docs — keyset pagination patterns, pg_dump custom format, pg_stat_statements, CREATE INDEX CONCURRENTLY |
| Strawberry | strawberry.rocks — FastAPI integration, DataLoader, extensions (QueryDepthLimiter, MaxAliasesLimiter, MaxTokensLimiter, MaskErrors, parser/validation cache), `graphql_ide=None`, mypy plugin; source of 0.323 checked directly for extension factory deprecation |
| GraphQL over HTTP | graphql.github.io/graphql-over-http — media types, GET restrictions, status-code guidance (draft parts intentionally not implemented — see below) |
| Relay pagination spec | relay.dev/graphql/connections.htm — Connection/Edge/PageInfo contract |
| GraphQL security | OWASP GraphQL Cheat Sheet — depth/amplification/batching/introspection controls; graphql.org persisted-documents guidance |
| Traefik 3 | doc.traefik.io — docker provider, exposedByDefault=false, ACME HTTP-01, middlewares (headers, ratelimit, buffering), service health checks |
| Docker | docs.docker.com — BuildKit cache mounts, multi-stage, HEALTHCHECK, compose `!reset`, provenance/SBOM in buildx |
| GitHub Actions | docs.github.com — minimal permissions, environments/required reviewers, pinning actions to SHAs, service containers, GHCR auth |
| OWASP ASVS / password storage | Argon2id recommendation |
| OpenTelemetry Python | opentelemetry.io — SDK wiring, ratio sampler, FastAPI/HTTPX/SQLAlchemy instrumentations |
| k6 | grafana.com/docs/k6 — scenarios/stages, thresholds, tags |

On "how the big companies do it": public engineering material (GitHub's and
Shopify's GraphQL API docs for persisted queries/rate-limit cost models,
Relay's connection spec originating at Meta) informed the persisted-documents
and cost-budget designs. No claims are made about any company using this
exact stack — those systems are primary sources for the *patterns* (opaque
cursors, operation cost budgets, trusted documents), which is how they're
used here.

## Decisions taken from research

- **uv-native Docker layering** (deps layer via bind-mounted lockfile +
  `--no-install-project`, then project layer) — straight from Astral's Docker
  guide; gives lockfile-keyed dependency caching.
- **One Uvicorn per container**, replicas at the orchestrator — FastAPI
  deployment docs + ADR 0003.
- **Session-per-unit-of-work, never per request** — SQLAlchemy asyncio
  warnings + Strawberry's concurrent resolver execution model.
- **Trusted documents at the edge** (ASGI guard rewriting persisted hashes) —
  GraphQL Foundation persisted-documents guidance; implemented
  transport-level so Strawberry internals stay swappable.
- **Cost model on the AST with `first`-multipliers** — OWASP + public API
  cost models (GitHub/Shopify style points systems, simplified).
- **Expand/contract migrations + one-shot migration job** — standard
  zero-downtime literature, PostgreSQL docs for CONCURRENTLY caveats.

## Considered and rejected (with reasons)

| Option | Rejected because |
|---|---|
| Poetry / Pipenv / requirements.txt | uv covers lock+sync+python-install faster and with one tool; PEP 723/621 native |
| Graphene, Ariadne | ADR 0006 — typing story and FastAPI fit |
| asyncpg | psycopg3 unifies sync (alembic) + async (app), first-class SA support; perf delta irrelevant vs query cost at this scale |
| Gunicorn supervisor | redundant under Docker restart policies + replicas (ADR 0003) |
| Celery (+RabbitMQ) | no queue workload exists yet; `LoginThrottle`-style ports keep the seam; Taskiq/Dramatiq listed as candidates in scaling docs when a real job appears |
| Redis as hard dependency | single-replica template needs none; profile + protocol seam instead |
| Kubernetes for stage 1 | one VPS; Swarm/K8s deferred to scaling stage 3 |
| Draft HTTP status nuances of GraphQL-over-HTTP (e.g. exotic codes) | spec portions still draft; documented actual behaviour (200 for executed operations, 4xx/5xx from the guard) and covered it with tests instead |
| strawberry.relay Node/global IDs | no Relay client today; UUIDv7 ids are stable and opaque enough; revisit with a normalized-cache client (docs/graphql/schema-design.md) |
