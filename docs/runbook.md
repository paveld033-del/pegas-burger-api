# Production runbook

All commands run on the server as `deploy`, from `/opt/pegas`. Define once:

```bash
alias dc='docker compose -f compose.yml -f compose.prod.yml --env-file .env'
```

## Daily driving

| Task | Command |
|---|---|
| Status | `dc ps` |
| Logs (follow) | `dc logs -f --tail=200 api` |
| Logs (errors only) | `dc logs api \| grep '"level": "error"'` |
| Restart API | `dc restart api` |
| Scale up/down | `dc up -d --scale api=4` |
| Apply migrations | `dc run --rm migrate` |
| Deploy a version | `./deploy.sh ghcr.io/<owner>/<repo>:<sha>` |
| Roll back | `./rollback.sh` |
| Backup now | `./backup-postgres.sh` |
| Restore | `./restore-postgres.sh backups/pegas-<ts>.dump` |
| psql shell | `dc exec postgres psql -U pegas -d pegas` |

## Scheduled jobs (crontab -e as deploy)

```cron
0 3 * * * /opt/pegas/backup-postgres.sh >> /opt/pegas/backups/backup.log 2>&1
```

Backups are only real once restore is rehearsed: **quarterly**, restore the
latest dump into a scratch database (`createdb pegas_verify` + `pg_restore`)
and run a sanity query. Ship dumps off-site (rclone to object storage) — same
disk is not a backup strategy.

## Incidents

### API not ready / 503 from Traefik
1. `dc ps` — is postgres healthy? `dc logs --tail=50 postgres`
2. `dc exec api curl -s localhost:8000/health/ready` — readiness explains
   which dependency failed.
3. Bad deploy suspected → `./rollback.sh`.

### Database connection exhaustion
Symptoms: readiness flapping, `db_pool_connections_checked_out` pinned,
`FATAL: sorry, too many clients`.
1. `dc exec postgres psql -U pegas -c "SELECT state, count(*) FROM pg_stat_activity GROUP BY 1;"`
2. Long `idle in transaction` sessions → find the offending query/code path;
   kill with `SELECT pg_terminate_backend(pid)`.
3. Structural fix: pool arithmetic in docs/database.md, then PgBouncer.

### High CPU
`docker stats` → which container?
- **api** + spike in login traffic: expected (Argon2); check Traefik rate
  limit is active, scale replicas.
- **api** + normal traffic: profile the slow operation
  (`graphql_operation_duration_seconds`), look for a missing index.
- **postgres**: slow-query workflow in docs/database.md.

### High memory
`docker stats`; a leaking api replica can be bounced one at a time
(`dc restart api`) with no downtime at 2+ replicas. Investigate via
`/metrics` process gauges over time.

### Certificate problems
1. `dc logs traefik | grep -i acme`
2. Checklist: DNS A record → this IP; port 80 open (HTTP-01 travels over it);
   `letsencrypt` volume intact; ACME rate limits not exhausted.
3. Nuclear option: `dc stop traefik && docker volume rm pegas-burger-api_letsencrypt && dc up -d traefik` (re-issues certs).

### Emergency stop of a deployment
GitHub → Actions → cancel the run (production concurrency group blocks
parallel deploys; a run past the SSH step will auto-rollback on failure).
Worst case on the server: `./rollback.sh <known-good-tag>`.

### Secret rotation
- **JWT keys**: prepend a new key to `JWT_SECRET_KEYS` in `.env`,
  `dc up -d api`; old tokens stay valid until TTL; remove the old key after
  ≥ access-token TTL (15 min).
- **DB password**: `ALTER USER pegas PASSWORD '...'` in psql, update `.env`,
  `dc up -d api migrate` (postgres container itself keeps the old env until
  recreated — it only reads POSTGRES_PASSWORD at first init).
- **GHCR PAT / SSH keys**: rotate in GitHub Environment secrets; nothing on
  the server stores them.

### Disk usage
```bash
df -h && docker system df
docker image prune -af --filter "until=168h"   # keeps the last week's images
dc logs --no-log-prefix api | wc -c            # runaway logs? rotation is on (daemon.json)
```
Never prune volumes blindly: `postgres-data` and `letsencrypt` live there.
