# GraphQL load tests (k6)

## Prerequisites

- [k6](https://grafana.com/docs/k6/latest/set-up/install-k6/) installed locally
  (or `docker run --rm -i grafana/k6 run - < script.js`).
- A running target. For a local run:
  `docker compose -f compose.yml -f compose.dev.yml up`.

**Never run stress/spike scenarios against production.** Use staging or a
disposable environment with production-like data volume.

## Scenarios

| Script | Purpose | Typical invocation |
|---|---|---|
| `smoke.js` | Deployment sanity: 1 VU, zero-error thresholds | `k6 run -e BASE_URL=https://staging.example.com load-tests/graphql/smoke.js` |
| `baseline.js` | Realistic mixed workload; the reference numbers | `k6 run -e VUS=20 -e DURATION=5m load-tests/graphql/baseline.js` |
| `stress.js` | Staged ramp to find the ceiling | `k6 run -e MAX_VUS=200 load-tests/graphql/stress.js` |
| `spike.js` | Sudden 10x burst + recovery check | `k6 run -e SPIKE_VUS=150 load-tests/graphql/spike.js` |
| `soak.js` | Sustained traffic: latency/memory/connection leak detection | `k6 run -e LOAD_TEST_TARGET=disposable load-tests/graphql/soak.js` |
| `complexity-guard.js` | Cost limits hold under load; rejections are cheap | `k6 run load-tests/graphql/complexity-guard.js` |

All parameters are environment variables: `BASE_URL`, `VUS`, `DURATION`,
`MAX_VUS`, `SPIKE_VUS`, `SEED_USERS`. `HOST_HEADER` is optional and lets an
internal Docker test use the public hostname accepted by `ALLOWED_HOSTS`.

## What the scripts get right about GraphQL

- **HTTP 200 is not success.** Every check inspects the `errors` array
  (`noGraphQLErrors` in `lib.js`).
- **Named operations only**, with per-operation latency thresholds via k6 tags.
- **Each VU authenticates as its own user** (`setupUser`), so authorization
  and DataLoader paths behave as they would with real traffic — a single
  shared token would produce unrealistically cache-friendly results.
- Cursor pagination is actually walked, not just requested once.
- Mutations run against per-user rows, so optimistic-lock conflicts stay rare
  but possible — exactly like production.

## Reading the results / finding the bottleneck

1. Look at `http_req_duration` p95/p99 per operation tag first; a single slow
   operation usually implicates one query plan, not the whole service.
2. Correlate with server metrics at `/metrics`:
   - `db_pool_connections_checked_out` pinned at the pool size → DB pool
     exhaustion; raise `DB_POOL_SIZE` cautiously or add replicas/PgBouncer.
   - `graphql_operation_duration_seconds` high while HTTP duration is higher
     still → time is spent queueing before the app (Traefik, TLS, network).
   - `http_requests_active` climbing without bound → backpressure failing;
     check the operation timeout and Traefik rate limits.
3. On the server: `docker stats` (CPU per container), and
   `pg_stat_statements` for slow queries (see docs/database.md).
4. Scale experiment: rerun the same scenario after
   `docker compose ... up -d --scale api=4` and compare — if p95 doesn't move,
   the bottleneck is PostgreSQL or the VPS itself, not the API tier.

## Honest caveats

- **Registered users ≠ concurrent users.** Thousands of accounts typically
  produce tens-to-hundreds of concurrent requests; size `VUS` from your real
  traffic model, not from the size of the users table.
- Numbers depend on hardware, data volume, and workload mix. This repo does
  not publish benchmark claims — run the scenarios on your target
  infrastructure and record your own baseline.
- The login path is intentionally excluded from high-VU loops: Argon2 is
  CPU-heavy by design and login is rate-limited; hammering it measures the
  throttle, not the API.

## Database capacity probe

`../postgres/pgbench.sh` measures PostgreSQL connection and simple read
capacity independently from the API. It refuses to start unless
`LOAD_TEST_TARGET=disposable` is explicit. Its optional initialization creates
`pgbench_*` tables, so use a separate disposable database/project only:

```bash
export TEST_DATABASE_URL='postgresql://.../loadtest'
LOAD_TEST_TARGET=disposable PG_BENCH_INITIALIZE=yes ../postgres/pgbench.sh
LOAD_TEST_TARGET=disposable PG_BENCH_CLIENTS=20 ../postgres/pgbench.sh
```

When the disposable database is reachable only through a Docker network, set
`PG_BENCH_DOCKER_NETWORK=<network-name>` as well.
