# Architecture

Pragmatic Clean Architecture in a **modular monolith**: one deployable, strict
module and layer boundaries inside. GraphQL is the single public business API;
health/metrics stay plain HTTP for infrastructure.

## System context

```mermaid
graph LR
    Browser[Web / Mobile client] -->|HTTPS| Traefik
    Traefik -->|/graphql| API1[API replica 1]
    Traefik -->|/graphql| API2[API replica 2]
    API1 --> PG[(Managed PostgreSQL)]
    API2 --> PG
    API1 --> Redis[(Redis)]
    API2 --> Redis
    Worker[Celery workers] --> Redis
    Beat[Celery Beat] --> Redis
    Prometheus[Prometheus] -->|/metrics| API1
    Traefik -->|/health/ready| API1
```

## Containers

```mermaid
graph TB
    subgraph VPS
        subgraph docker[Docker internal network]
            T[Traefik 3<br/>TLS, rate limit, headers]
            A1[api ×2 replicas<br/>Uvicorn, non-root, read-only fs]
            M[migrate one-shot job<br/>alembic upgrade head]
            R[(redis:7<br/>queue broker, result backend, throttle)]
            W[Celery worker x N]
            B[Celery Beat x 1]
            F[Flower<br/>internal metrics :5555]
        end
    end
    subgraph DBP[Managed database provider]
        P[(PostgreSQL)]
    end
    Internet((Internet)) -->|80/443 only| T
    T --> A1
    A1 --> P
    A1 --> R
    W --> R
    B --> R
    M --> P
```

Only Traefik publishes ports. PostgreSQL is external and reached over TLS with
the provider connection URL. Redis is internal-only and is used for the
Celery broker, task result backend, and shared login throttle; it is never
published to the internet. Flower exposes worker/task Prometheus metrics only
inside the Docker network on port 5555.

## Layers and dependency rule

```mermaid
graph TD
    P[presentation<br/>GraphQL types, resolvers] --> A[application<br/>use cases, DTOs, ports]
    A --> D[domain<br/>entities, value objects, domain errors]
    I[infrastructure<br/>SQLAlchemy repos, models] --> A
    I --> D
    CR[bootstrap.py — composition root] --> P & A & D & I
```

- `domain` imports nothing external — no FastAPI, no SQLAlchemy, no Pydantic,
  no Strawberry. Enforced by review + the module layout.
- ORM models (`infrastructure/models.py`) are **not** domain entities;
  repositories map between them explicitly.
- Use cases receive ports (`Protocol`s) and never see HTTP or GraphQL.
- Domain errors carry no status codes; mapping to the GraphQL error contract
  happens in `app/graphql/errors.py` (presentation).
- The composition root [`src/app/bootstrap.py`](../src/app/bootstrap.py) is the
  only place that knows concrete classes. FastAPI `Depends` is used only at
  the boundary (GraphQL context getter). No DI container — constructors.

## Module layout

```text
src/app/
├── main.py            # create_app() factory, middleware, lifespan
├── bootstrap.py       # composition root + SqlAlchemyUnitOfWork
├── core/              # config, db, security, logging, metrics, health
├── shared/            # cross-module ports (PasswordHasher), cursor codec
├── graphql/           # transport layer: schema assembly, guard, context,
│                      # loaders, demand control, error masking
└── modules/
    ├── users/         # domain / application / infrastructure / presentation
    └── auth/          # domain / application / infrastructure / presentation
```

Each module owns its slice of the GraphQL schema
(`modules/<name>/presentation/graphql/`); `app/graphql/schema.py` merges the
parts deterministically and exports SDL to `schema/schema.graphql`.

## Request flow (GraphQL query)

```mermaid
sequenceDiagram
    participant C as Client
    participant T as Traefik
    participant G as GraphQL guard (ASGI)
    participant S as Strawberry schema
    participant U as Use case
    participant DB as PostgreSQL

    C->>T: POST /graphql (TLS)
    T->>G: forwarded (rate-limited, body-capped)
    G->>G: size / batching / trusted-document / cost checks
    G->>S: rewritten request, wall-clock timeout armed
    S->>S: parse+validate (depth, aliases, tokens, root fields)
    S->>U: resolver → use case (thin)
    U->>DB: short-lived session / transaction
    DB-->>U: rows
    U-->>S: DTO
    S-->>C: {"data": ...} (errors masked, request-id attached)
```

## Transactions and concurrency

- **One session per unit of work**, opened inside the use case, never shared
  across a whole GraphQL request: sibling resolvers may run concurrently and
  `AsyncSession` is not task-safe.
- DataLoaders are **request-scoped** (`app/graphql/loaders.py`) and open their
  own session per batch.
- Mutations run in a single transaction; `commit()` lives in the unit of work,
  never in repositories.
- Users carry a `version` column for optimistic locking; concurrent updates
  lose cleanly with a `CONFLICT` payload error.

## What is deliberately absent

Microservices, Kafka/RabbitMQ, CQRS/event sourcing, a DI container, generic
base repositories, a mandatory Redis, Kubernetes. Each becomes justified only
at scale stages described in [scaling.md](scaling.md); the module boundaries
are what make extraction possible later without a rewrite.
