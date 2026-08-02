# Scaling roadmap

The application is stateless (tokens are self-contained or DB-backed, no
local session/file state, caches are request-scoped), so every stage below is
an infrastructure change, not a rewrite. Scale **only when measurements say
so** — load-tests/graphql/README.md explains how to find the actual
bottleneck first.

## Stage 1 — one VPS (this template's default)

Traefik + 2 API replicas + PostgreSQL + optional Redis profile + nightly
`backup-postgres.sh` cron. Handles thousands of registered users with
hundreds of concurrent connections on a mid-range VPS for typical
CRUD-with-auth workloads (verify with the baseline k6 scenario on your data).

Cheap headroom, in order:
1. `docker compose ... --scale api=3..4` (CPU permitting),
2. bigger VPS (vertical),
3. PostgreSQL tuning (`shared_buffers`, `work_mem`) + indexes from
   `pg_stat_statements` evidence.

## Stage 2 — split the database away

Move PostgreSQL to a second server or managed Postgres; keep everything else.

- Add **PgBouncer** (transaction pooling) when connection arithmetic breaks:
  `replicas × (DB_POOL_SIZE + DB_MAX_OVERFLOW)` approaching `max_connections`.
  Caveats: transaction pooling forbids session state; psycopg's default
  prepared statements must be disabled (`prepare_threshold=None` via
  `connect_args`) — documented, not enabled by default.
- Enable the Redis profile for shared cache / distributed login throttle
  (swap `InMemoryLoginThrottle` for a Redis implementation of the same
  `LoginThrottle` protocol — a bootstrap-only change).
- Object storage (Hetzner Object Storage / S3 / R2) for user files via
  pre-signed URLs (docs/graphql/schema-design.md, uploads section).
- Read replicas only after proving read-dominant load that caching can't
  absorb.

## Stage 3 — multiple app servers

Docker Swarm (smallest step: same compose files gain `deploy:` semantics),
Nomad, or Kubernetes if the team already operates one.

- Externalized PostgreSQL + Redis (stage 2 already did this).
- Centralized observability: ship the existing JSON logs (Loki/ELK), scrape
  the existing `/metrics`, flip `OTEL_ENABLED=true` and point the OTLP
  exporter at a collector — all configuration, no code.
- Rolling deploys and autoscaling on CPU/latency/queue depth become the
  orchestrator's job; the image, healthchecks and graceful shutdown already
  comply.

## Stage 4 — extracting services (only with proof)

Justified only by: an independent team, an independent release cadence, a
distinct scaling profile (e.g. CPU-bound Argon2 auth vs I/O-bound reads), an
isolation requirement, or a measured bottleneck that cheaper stages can't fix.

The seams already exist:
- **auth** module: own domain/application layers, own tables (`auth_sessions`),
  talks to users only through `UserRepository` — extractable behind a gRPC/HTTP
  port with token verification staying local (JWTs verify anywhere).
- **users** (and future modules): same shape; its GraphQL slice could become a
  federation subgraph, which is when a router (and not earlier) earns its keep.

Until then: better hardware is cheaper than distributed systems.

## Argon2/CPU note

Password hashing is deliberately expensive (~tens of ms of pure CPU). Login
spikes are the first thing to saturate a small VPS — which is why login is
rate-limited at two layers. If legitimate login volume grows, scale API
replicas (hashing parallelizes across containers) before touching hash
parameters.
