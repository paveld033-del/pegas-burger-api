# Observability

## Logs

structlog → stdout. Development: colored console. Production: JSON lines
(`LOG_JSON=true`) ready for Loki/ELK/CloudWatch.

Every HTTP log line: ISO UTC timestamp, level, `service`, `environment`,
`request_id`, method, **route template** (never raw URLs with IDs), status,
duration. Every GraphQL line: operation name/type, duration, error count and
codes, slow-operation flag (`SLOW_OPERATION_MS`, default 500).

Never logged: passwords, tokens, cookies, query documents, variables, emails
in structured fields — a redaction processor scrubs sensitive keys
defensively, and the GraphQL logger simply never receives raw
documents/variables.

Correlation: `x-request-id` is accepted from the edge or generated, bound to
the logging context, returned in the response header, and embedded in masked
`INTERNAL_ERROR` GraphQL errors so a user report maps to exact log lines.

## Metrics — `GET /metrics` (Prometheus)

| Metric | Type | Labels |
|---|---|---|
| `http_requests_total` | counter | method, route (template), status |
| `http_request_duration_seconds` | histogram | method, route |
| `http_requests_active` | gauge | — |
| `graphql_operations_total` | counter | operation_name*, operation_type, status |
| `graphql_operation_duration_seconds` | histogram | operation_name*, operation_type |
| `db_pool_size` / `db_pool_connections_checked_out` | gauge | — |
| `celery_queue_depth` | gauge | queue (use `max` across API replicas) |
| `process_*`, `python_gc_*` | default client metrics | — |

\* bounded cardinality: names outside the persisted-operations manifest are
collapsed to `other`; no user IDs, cursors, arguments or raw errors ever
become label values.

Flower's internal-only `/metrics` reports live workers, task throughput,
failures, and runtime. `celery_queue_depth` reports waiting work from Redis;
it does not include a task already executing. Starter alerts: p99 latency,
`rate(graphql_operations_total{status="error"})`, pool checked_out ≈ pool
size, readiness failures, worker absent, task failures, queue depth, and
restarts.

## Grafana Cloud collection

The production `observability` Compose profile adds Grafana Alloy and Redis
exporter. Alloy discovers each API replica through Docker, scrapes API, Flower
and Redis metrics every 15 seconds, collects Docker logs, and sends them over
outbound HTTPS to Grafana Cloud Prometheus and Loki. No observability port is
public. Configuration, dashboard, and portable alert rules live in
[`observability/`](../observability/README.md).

The profile requires Grafana Cloud write credentials in the protected server
environment. It is deliberately disabled until those credentials exist; API
availability does not depend on Grafana Cloud. Alert rules cover missing API
or worker, queue backlog, task failures, and Redis memory above 85 percent.

## Sentry

`SENTRY_DSN` enables Sentry in both FastAPI and Celery. `SENTRY_TRACES_SAMPLE_RATE`
controls performance sampling. Request bodies, cookies, auth headers, API keys,
and user context are removed before sending events; Sentry is optional and a
network failure never makes API readiness fail.

## Tracing (optional, off by default)

`uv sync --extra observability` + `OTEL_ENABLED=true` (+`OTEL_ENDPOINT`,
`OTEL_SAMPLE_RATIO`). Wires TracerProvider with ratio sampling and OTLP/HTTP
export plus FastAPI, HTTPX and SQLAlchemy auto-instrumentation:

```text
HTTP request → GraphQL operation → resolver/use case → SQL / outbound HTTP
```

Health endpoints are excluded from tracing. With the flag off (or the extra
not installed) the module is a no-op — telemetry is removable without code
changes, and no per-scalar-field spans are created in production.

For local experimentation run any OTLP collector (e.g. `grafana/otel-lgtm`)
and point `OTEL_ENDPOINT` at it — deliberately not part of the dev compose so
`docker compose up` stays light.

## Readiness as observability

`/health/ready` actively probes PostgreSQL and returns 503 until it answers —
Traefik removes the replica from rotation, Compose `--wait` gates deploys on
it, and its failure rate is itself a useful alert signal.
