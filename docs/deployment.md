# Deployment (Hetzner or any Ubuntu/Debian VPS)

## Overview

```mermaid
sequenceDiagram
    participant GH as GitHub Actions
    participant R as GHCR
    participant S as VPS (deploy user)
    GH->>GH: CI green → build image
    GH->>R: push ghcr.io/owner/repo:<git-sha> (+provenance, SBOM)
    GH->>S: SSH: ./deploy.sh ghcr.io/owner/repo:<git-sha>
    S->>R: docker login (read-only PAT) + pull
    S->>S: one-shot migrate job (alembic upgrade head)
    S->>S: compose up -d --wait (start-first, health-gated)
    S->>S: verify-deployment.sh (readiness + gitSha match)
    S-->>GH: exit code
    GH->>S: on failure → deploy.sh auto-rolled back already
    GH->>GH: smoke test: persisted CurrentUser + /health/live sha check
```

## 1. Provision the server (once)

```bash
# as root on a fresh Ubuntu 22.04/24.04
curl -fsSLO https://raw.githubusercontent.com/<owner>/<repo>/main/deploy/bootstrap-server.sh
bash bootstrap-server.sh
```

What it does (idempotent): installs Docker Engine + Compose plugin from the
official repo, creates a `deploy` user in the `docker` group, creates
`/opt/pegas/{backups,releases}`, configures UFW (SSH/80/443 only — PostgreSQL
and Redis are never exposed), enables unattended security upgrades and Docker
log rotation.

It deliberately does **not** disable SSH password login — verify key-based
access as `deploy` first, then set `PasswordAuthentication no` in
`/etc/ssh/sshd_config` and `systemctl reload ssh`.

## 2. DNS

Create an `A` record: `api.example.com → <server IP>` (proxy/CDN off for the
first deploy so Let's Encrypt HTTP-01 can pass). Traefik requests and renews
certificates automatically once traffic reaches port 80.

## 3. Server files

```bash
scp compose.yml compose.prod.yml deploy@HOST:/opt/pegas/
scp deploy/deploy.sh deploy/rollback.sh deploy/verify-deployment.sh \
    deploy/backup-postgres.sh deploy/restore-postgres.sh deploy@HOST:/opt/pegas/
ssh deploy@HOST 'chmod +x /opt/pegas/*.sh'
```

Create `/opt/pegas/.env` (mode 600) from [.env.example](../.env.example):

```bash
POSTGRES_PASSWORD=$(openssl rand -hex 24)
JWT_SECRET_KEYS=["<python -c 'import secrets;print(secrets.token_urlsafe(48))'>"]
APP_DOMAIN=api.example.com
ACME_EMAIL=ops@example.com
CORS_ORIGINS=["https://app.example.com"]
APP_VERSION=0.1.0
```

## 4. GitHub configuration

Repo → Settings:

- **Environments**: `production` (add *required reviewers* for a manual
  approval gate).
- **Environment secrets**: `PROD_SSH_HOST`, `PROD_SSH_USER` (=`deploy`),
  `PROD_SSH_KEY` (private key), `GHCR_PULL_TOKEN` (fine-grained PAT,
  `read:packages` only).
- **Environment variables**: `PROD_DOMAIN`.

## 5. Deploy

- **Production**: after a successful image build for a merge to `main`, or by
  running the *Deploy production* workflow manually with a full git SHA.
- **Manual/emergency** from the server:

```bash
ssh deploy@HOST
cd /opt/pegas && ./deploy.sh ghcr.io/<owner>/<repo>:<git-sha>
```

The scripts accept only `ghcr.io/<owner>/<repo>:<full-git-sha>` and reject
`:latest`, short SHAs and arbitrary tags: production always runs an immutable
image reference.

## 6. Rollback

Automatic on any failed step (migration, health gate, verification). Manual:

```bash
ssh deploy@HOST 'cd /opt/pegas && ./rollback.sh'                     # previous release
ssh deploy@HOST 'cd /opt/pegas && ./rollback.sh ghcr.io/o/r:<sha>'   # explicit tag
```

Migrations are **not** auto-downgraded; expand/contract discipline
(docs/database.md) keeps the previous app version compatible with the newer
schema, which is what makes instant rollback safe.

## 7. Scaling on the same server

```bash
docker compose -f compose.yml -f compose.prod.yml up -d --scale api=4
```

Stateless API + Traefik docker provider make this a one-liner; watch DB pool
arithmetic in [database.md](database.md).

## Zero-downtime honesty

`update_config.order: start-first` + health-gated `--wait` gives a rolling
replace with overlap — in practice no dropped requests, but this template does
not claim formal blue-green guarantees (see
[ADR 0005](adr/0005-deployment-strategy.md)).

One VPS is still a single point of failure: its host, network, Traefik and
PostgreSQL can all become unavailable together. For high availability, run at
least two API hosts behind an external load balancer and use a managed,
replicated PostgreSQL service with tested point-in-time recovery.
