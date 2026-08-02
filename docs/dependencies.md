# Direct dependencies: what, where, removable?

## Runtime (required)

| Package | Why | Used in | Removable? |
|---|---|---|---|
| fastapi | ASGI app framework: routing, middleware, lifespan | `app/main.py`, health router | No — the application shell |
| strawberry-graphql[fastapi] | The public API layer | `app/graphql/*`, module presentation | No — GraphQL is the product API |
| pydantic / pydantic-settings | Typed settings + env parsing with startup validation | `app/core/config.py` | No — config safety depends on it (domain does **not** use it) |
| sqlalchemy[asyncio] | Async ORM core, pooling, typed models | `core/db.py`, infrastructure repos | No — persistence |
| psycopg[binary,pool] | Async PostgreSQL driver | via SQLAlchemy engine | Swappable for asyncpg with config change (ADR 0004) |
| alembic | Schema migrations | `migrations/` | No — schema lifecycle |
| uvicorn[standard] | ASGI server (uvloop/httptools on Linux) | Dockerfile CMD, `make dev` | Swappable (Granian/Hypercorn) — a CMD change (ADR 0003) |
| argon2-cffi | Argon2id password hashing | `core/security.py` | No — password storage |
| pyjwt | Access-token encode/verify | `core/security.py` | Only by replacing the token scheme |
| structlog | Structured JSON/console logging | `core/logging.py`, everywhere | Replaceable with stdlib at a DX cost |
| prometheus-client | `/metrics` | `core/metrics.py`, `core/health.py` | Yes, if you scrape nothing — keep it |
| httpx | Pooled outbound HTTP client (reused via lifespan) + test client | `main.py` lifespan, tests | Removable until the first outbound integration; tests rely on it |

## Optional extras

| Extra | Packages | Enable when |
|---|---|---|
| `redis` | redis | Multi-replica login throttle / shared cache / idempotency (scaling stage 2) |
| `observability` | opentelemetry-sdk + OTLP exporter + FastAPI/HTTPX/SQLAlchemy instrumentations | You run a trace collector; `OTEL_ENABLED=true` |

## Dev groups (never in the runtime image)

`lint`: ruff, mypy · `test`: pytest, pytest-cov, anyio, asgi-lifespan ·
`dev`: pre-commit + the above. CI-only Node tool:
`@graphql-inspector/cli@6.0.8` (schema diff), pinned in `ci.yml`.
