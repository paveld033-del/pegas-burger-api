# pegas-burger-api

Production-ready **GraphQL backend template**: FastAPI + Strawberry GraphQL,
pragmatic Clean Architecture in a modular monolith, managed PostgreSQL 17,
Docker/Traefik deployment to any VPS (Hetzner-class), full CI/CD on GitHub
Actions. Built for thousands of active users on one server with a clean path
to horizontal scale — no premature microservices, no cargo-cult
infrastructure.

## Technology stack

| Layer | Choice | Why (full rationale in docs/adr/) |
|---|---|---|
| Language | Python 3.14 (uv-managed) | stdlib `uuid.uuid7`, modern typing |
| Package manager | **uv** (`uv.lock` committed) | reproducible `uv sync --locked` everywhere |
| Web framework | FastAPI + Uvicorn (`standard`) | ADR 0003 |
| API | **Strawberry GraphQL** — single `/graphql` endpoint | ADR 0006 |
| Database | PostgreSQL 17 · SQLAlchemy 2 async · psycopg 3 · Alembic | ADR 0004 |
| Auth | Argon2id passwords, 15-min JWT access + rotating refresh tokens (HttpOnly cookie), reuse detection | docs/security.md |
| Observability | structlog JSON, Prometheus `/metrics`, optional OpenTelemetry | docs/observability.md |
| Lint/type/test | Ruff (lint+format) · mypy strict · pytest (85% coverage gate) | |
| Edge | Traefik 3 — TLS (Let's Encrypt), rate limit, security headers | |
| CI/CD | GitHub Actions → GHCR (immutable Git-SHA tags) → SSH deploy with auto-rollback | docs/ci-cd.md |

Infrastructure endpoints stay plain HTTP: `GET /health/live`,
`GET /health/ready`, `GET /metrics`. Everything else is GraphQL.

## Quick start (local, Docker)

```bash
git clone <repo> && cd pegas-burger-api
docker compose -f compose.yml -f compose.dev.yml up --build
# apply migrations (one-shot job):
docker compose -f compose.yml -f compose.dev.yml run --rm migrate
```

GraphiQL IDE: <http://localhost:8000/graphql> · liveness:
<http://localhost:8000/health/live>

```graphql
mutation RegisterUser {
  registerUser(input: {email: "a@example.com", password: "correct-horse-battery", fullName: "Ada"}) {
    user { id email }
    errors { code message field }
  }
}
```

## Local development without Docker

```bash
# install uv: https://docs.astral.sh/uv/getting-started/installation/
uv sync --locked --all-extras     # creates .venv with Python 3.14
make docker-test                  # PostgreSQL on :5433 for tests
cp .env.example .env              # adjust DATABASE_URL if needed
uv run alembic upgrade head
make dev                          # uvicorn --reload
```

> Windows note: psycopg async needs a selector event loop; tests and alembic
> handle this automatically — for the dev server itself prefer Docker or WSL.

## Everyday commands

```bash
make lint typecheck test     # ruff + mypy strict + pytest (unit/integration/API)
make test-unit               # fast tests, no database
make coverage                # enforces the 85% gate
make schema                  # regenerate schema/schema.graphql + validate
make manifest                # rebuild persisted-operations manifest
make migration m="add x"     # alembic autogenerate (review the output!)
uv run pre-commit install    # hooks: ruff, mypy, SDL sync, secrets scan
```

## Project structure

```text
src/app/
├── main.py                # create_app() factory (lifespan, middleware)
├── bootstrap.py           # composition root (the only wiring file)
├── core/                  # config, db, security, logging, metrics, health
├── shared/                # cross-module ports, cursor codec
├── graphql/               # transport: schema merge, ASGI guard (trusted
│                          # docs, cost limits, timeout), context, loaders
└── modules/{users,auth}/  # domain / application / infrastructure / presentation
tests/                     # unit · graphql · integration · api (real PG)
migrations/                # alembic (one-shot job in deploys)
schema/schema.graphql      # committed SDL — CI blocks drift & breaking changes
graphql/operations/        # persisted-operations manifest (prod allow-list)
load-tests/graphql/        # k6: smoke, baseline, stress, spike, cost-guard
deploy/                    # bootstrap-server, deploy, rollback, backup, restore
docs/                      # architecture, deployment, scaling, security,
                           # database, observability, runbook, ADRs, GraphQL contract
```

Dependency rule: `presentation → application → domain`, infrastructure
implements application ports, domain imports nothing external. Details and
diagrams: [docs/architecture.md](docs/architecture.md).

## Configuration

Typed `pydantic-settings`; every variable documented in
[.env.example](.env.example). Startup **refuses** unsafe production
configs (debug on, weak/example secrets, wildcard CORS with credentials,
GraphQL IDE/introspection on, trusted-documents off, insecure cookies).

## GraphQL contract

- Relay-style cursor pagination (keyset underneath, opaque cursors, `first`
  ≤ 100) — [docs/graphql/pagination.md](docs/graphql/pagination.md)
- Typed mutation payloads + stable error codes, internals masked with a
  request ID — [docs/graphql/error-contract.md](docs/graphql/error-contract.md)
- Demand control: cost budget (stricter anonymous), depth/aliases/tokens
  caps, 10 s timeout, batching rejected, 100 KiB body cap —
  [docs/graphql/security.md](docs/graphql/security.md)
- Production executes **persisted operations only** —
  [docs/graphql/persisted-operations.md](docs/graphql/persisted-operations.md)
- DataLoaders per request; N+1 is blocked by query-count tests —
  `tests/api/test_n_plus_one.py`

## Deployment (Hetzner or any Ubuntu/Debian VPS)

One-time: `deploy/bootstrap-server.sh` (Docker, deploy user, UFW 22/80/443,
unattended upgrades) → DNS A-record → server `.env` → GitHub environment
secrets. Then production deploys are: successful `main` image build (with an
optional approval gate) → immutable `ghcr.io/<owner>/<repo>:<git-sha>` → SSH →
one-shot migration → health-gated Compose replacement → verification → smoke
test; any failure auto-rolls back to the previous release. Full guide:
[docs/deployment.md](docs/deployment.md) · operations:
[docs/runbook.md](docs/runbook.md) (logs, scaling, backups+restore,
cert issues, connection exhaustion, secret rotation).

Operational validation and capacity test gates are in
[docs/production-validation.md](docs/production-validation.md).

## Scaling

Stage 1: this template (2 replicas, one VPS) → Stage 2: separate/managed
PostgreSQL, PgBouncer, Redis and Celery workers → Stage 3: multi-server via
Swarm/Nomad/K8s (same image, same health checks) → Stage 4: extract a module
only with proof. Read [docs/scaling.md](docs/scaling.md) before buying
anything.

## Load testing

k6 scenarios with per-operation thresholds that treat GraphQL `errors` as
failures even on HTTP 200 — [load-tests/graphql/README.md](load-tests/graphql/README.md).
No fabricated benchmark numbers: run the baseline on your hardware and record
your own.

## License

MIT — see [LICENSE](LICENSE).
