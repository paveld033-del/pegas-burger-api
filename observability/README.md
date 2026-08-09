# Production observability

The `observability` Compose profile runs Grafana Alloy and Redis exporter. It
does not publish a port. Alloy discovers only this Compose project, sends
Docker logs to Grafana Loki, and remotely writes API, Flower, Redis, and Docker
container metrics to Grafana Cloud.

## Enable it

Create Grafana Cloud Loki and Prometheus/Mimir API keys with write-only scopes.
Put their endpoints, tenant usernames, and keys in `/opt/pegas/.env`, set
`OBSERVABILITY_ENABLED=true`, then run:

```bash
docker compose -f compose.yml -f compose.prod.yml --env-file .env \
  --profile observability up -d --wait
```

Once enabled, `deploy.sh`, `rollback.sh`, and `restore-postgres.sh` include
this profile automatically. Keep `OBSERVABILITY_ENABLED=false` until the six
Grafana connection values are present.

Check `docker compose ... logs alloy` for successful remote writes, then use
Grafana Explore to query `{service="api"}` in Loki and `up{job="pegas"}` in
Prometheus. Import `dashboards/pegas-overview.json` and create alert rules from
`alerts/prometheus-rules.yaml` in Grafana Cloud Alerting.

## Security

Alloy needs Docker API access to read container logs and discover replica
metrics. A read-only Docker socket mount still grants broad host visibility;
treat the Alloy image and its configuration as privileged production code.
It has no public port, only outbound HTTPS to Grafana Cloud. Do not add raw
request bodies, GraphQL variables, emails, user IDs, or tokens as Loki labels.

## Sentry

Set `SENTRY_DSN` and a conservative `SENTRY_TRACES_SAMPLE_RATE` (start at
`0.05` to `0.1`) in the same protected server environment. The API and Celery
worker send exceptions and sampled traces. The SDK removes request bodies,
cookies, credential headers, and user context before an event leaves the VPS.
