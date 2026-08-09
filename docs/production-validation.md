# Production validation matrix

No finite test suite proves that a service can never fail. This matrix turns
that vague goal into repeatable release gates and explicitly keeps destructive
tests away from production.

## Required before every merge

| Gate | Evidence |
|---|---|
| Static correctness | lockfile, Ruff, formatter, mypy strict |
| Behaviour and schema | pytest with isolated PostgreSQL, GraphQL schema contract |
| Container delivery | Docker image build, Trivy scan before GHCR push, Compose validation including the observability profile |
| Secret safety | GitHub Environment secrets only; no `.env` in Git |

## Required on a disposable production-like environment

| Test | Command or procedure | Acceptance criterion |
|---|---|---|
| Smoke | `k6 run .../smoke.js` | 100 percent checks, no HTTP/GraphQL errors |
| Baseline | `baseline.js` for 5 minutes | Record p95/p99, error rate, CPU and DB pool baseline |
| Capacity | `stress.js` staged ramp | Find the first violated latency/error SLO; do not call the last successful VU count a universal limit |
| Burst recovery | `spike.js` | Service returns to baseline after the burst |
| Soak | `soak.js` for 30-60 minutes | No rising memory, DB connections, queue depth, error rate, or p99 trend |
| DB capacity | `load-tests/postgres/pgbench.sh` | Record TPS, latency, connections and provider limits |
| Observability | Trigger a controlled API exception and Celery failure | Sentry issue, Loki log, Flower/API/Redis metrics and alert all appear |
| Runtime recovery | Kill one API replica, then one worker | Healthy replica serves traffic; worker recovers/requeues safely |
| Backup recovery | Restore latest dump to a separate database/project | Application migration and sanity query succeed |
| Deploy rollback | Deploy a deliberately unhealthy image to a test VPS | Deployment fails and known-good image returns |

## Load-test safety

Stress, spike, soak and pgbench require `LOAD_TEST_TARGET=disposable`. Use a
dedicated Supabase project or disposable PostgreSQL instance with data volume
close to production. Never test maximum load against the live customer API or
the real production database.

## What to record

For each run record Git SHA, VPS shape, Supabase compute tier, data volume,
API/worker replica counts, k6 scenario, VUs, request rate, p50/p95/p99,
error rate, CPU/RAM, database connections, Redis memory and queue depth. Those
measurements, not a guessed user count, define a trustworthy capacity limit.
