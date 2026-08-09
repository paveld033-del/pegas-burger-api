# syntax=docker/dockerfile:1.7
# ---------------------------------------------------------------------------
# Stage 1: build the virtualenv with uv (deps first for layer caching)
# ---------------------------------------------------------------------------
FROM python:3.14-slim AS builder

COPY --from=ghcr.io/astral-sh/uv@sha256:2d890623d310b57771ce840f0da5eed5fc6d657da05ffaa45d82797b53fa3abc /uv /uvx /usr/local/bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Dependency layer: reinstalled only when the lockfile changes.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=README.md,target=README.md \
    uv sync --locked --no-install-project --no-dev

# Application layer.
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable

# ---------------------------------------------------------------------------
# Stage 2: runtime — no uv, no compilers, non-root
# ---------------------------------------------------------------------------
FROM python:3.14-slim AS runtime

# curl is required by the container healthcheck only. The final image runs the
# prebuilt application virtualenv, so it does not need base-image packaging
# tooling (or its vendored dependencies) at runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /usr/local/lib/python3.14/ensurepip \
        /usr/local/lib/python3.14/site-packages/pip \
        /usr/local/lib/python3.14/site-packages/pip-*.dist-info \
        /usr/local/lib/python3.14/site-packages/setuptools \
        /usr/local/lib/python3.14/site-packages/setuptools-*.dist-info \
        /usr/local/lib/python3.14/site-packages/pkg_resources \
        /usr/local/lib/python3.14/site-packages/msgpack \
        /usr/local/lib/python3.14/site-packages/msgpack-*.dist-info \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 1001 app \
    && useradd --system --uid 1001 --gid app --no-create-home app

ENV PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

COPY --from=builder --chown=app:app /app/.venv /app/.venv
# Migrations + alembic config ship in the image so the one-shot migration
# job can run `alembic upgrade head` from the same immutable artifact.
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app migrations ./migrations
COPY --chown=app:app graphql/operations ./graphql/operations
COPY --chown=app:app schema ./schema

ARG GIT_SHA=unknown
ENV GIT_SHA=${GIT_SHA}

LABEL org.opencontainers.image.source="https://github.com/OWNER/pegas-burger-api" \
      org.opencontainers.image.description="pegas-burger-api GraphQL backend" \
      org.opencontainers.image.revision=${GIT_SHA} \
      org.opencontainers.image.licenses="MIT"

USER app

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD curl -fsS http://localhost:8000/health/ready || exit 1

# One Uvicorn process per container; replicas are scaled by the orchestrator.
# exec-form CMD → PID 1 receives SIGTERM → graceful shutdown.
CMD ["uvicorn", "app.main:create_app", "--factory", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*", \
     "--timeout-graceful-shutdown", "20"]
