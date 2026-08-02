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
| `process_*`, `python_gc_*` | default client metrics | — |

\* bounded cardinality: names outside the persisted-operations manifest are
collapsed to `other`; no user IDs, cursors, arguments or raw errors ever
become label values.

Starter alerts: p99 latency, `rate(graphql_operations_total{status="error"})`,
pool checked_out ≈ pool size, readiness failures, restarts.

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
