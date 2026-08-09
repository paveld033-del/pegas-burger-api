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
    S->>S: compose up -d --wait (health-gated)
    S->>S: verify-deployment.sh (readiness + gitSha match)
    S-->>GH: exit code
    GH->>S: on failure → deploy.sh auto-rolled back already
    GH->>GH: smoke test: persisted CurrentUser + /health/live sha check
```

## 1. Provision the server (once)

```bash
# On a fresh Ubuntu 22.04/24.04/26.04, create a dedicated key for GitHub Actions.
# Keep the private half on your workstation and later put it in PROD_SSH_KEY.
ssh-keygen -t ed25519 -f ~/.ssh/pegas-deploy -C "pegas-github-actions"
curl -fsSLO https://raw.githubusercontent.com/<owner>/<repo>/main/deploy/bootstrap-server.sh
sudo env DEPLOY_SSH_PUBLIC_KEY="$(cat ~/.ssh/pegas-deploy.pub)" bash bootstrap-server.sh
```

`DEPLOY_SSH_PUBLIC_KEY` is important for EC2 and other cloud images that make
the initial instance key available through cloud-init instead of
`authorized_keys`. It installs the dedicated public key for the `deploy`
account; do not reuse the personal EC2 key in GitHub.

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
# Use the direct connection URL from Supabase. Keep sslmode=require.
DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:<port>/<database>?sslmode=require
JWT_SECRET_KEYS=["<python -c 'import secrets;print(secrets.token_urlsafe(48))'>"]
APP_DOMAIN=api.example.com
ACME_EMAIL=ops@example.com
CORS_ORIGINS=["https://app.example.com"]
APP_VERSION=0.1.0
API_REPLICAS=2
CELERY_WORKER_REPLICAS=1
CELERY_WORKER_CONCURRENCY=1
```

## 4. GitHub configuration

Repo → Settings:

- **Environments**: `production` (add *required reviewers* for a manual
  approval gate).
- **Environment secrets**: `PROD_SSH_HOST`, `PROD_SSH_USER` (=`deploy`) and
  `PROD_SSH_KEY` (private key). The workflow uses its ephemeral,
  repository-scoped `GITHUB_TOKEN` with `packages: read` to pull from GHCR;
  no long-lived registry PAT is needed.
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

`docker compose up` waits for container health, but it is not an orchestrator
and does not honour Swarm's `update_config.order: start-first`. Two API
replicas reduce the chance that a single process restart interrupts all
traffic, yet Compose alone cannot promise a zero-downtime rolling replacement.
For that guarantee, move the production deployment to Docker Swarm, Nomad, or
Kubernetes, with at least two VPS hosts behind an external load balancer.

## Validation

The repeatable CI, observability, load, backup, and recovery gates are listed
in [production-validation.md](production-validation.md). Run destructive load
and restore checks only against a disposable production-like environment.

One VPS is still a single point of failure: its host, network, Traefik and
PostgreSQL can all become unavailable together. For high availability, run at
least two API hosts behind an external load balancer and use a managed,
replicated PostgreSQL service with tested point-in-time recovery.
