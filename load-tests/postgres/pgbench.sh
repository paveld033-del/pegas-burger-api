#!/usr/bin/env bash
# Database connection/capacity probe. Dedicated disposable PostgreSQL only.
#
# LOAD_TEST_TARGET=disposable PG_BENCH_INITIALIZE=yes ./pgbench.sh
# LOAD_TEST_TARGET=disposable ./pgbench.sh
set -Eeuo pipefail

: "${TEST_DATABASE_URL:?set TEST_DATABASE_URL to a disposable PostgreSQL URL}"
[ "${LOAD_TEST_TARGET:-}" = "disposable" ] || {
  echo "refusing to run: set LOAD_TEST_TARGET=disposable" >&2
  exit 1
}

CLIENTS="${PG_BENCH_CLIENTS:-10}"
THREADS="${PG_BENCH_THREADS:-2}"
DURATION="${PG_BENCH_DURATION_SECONDS:-300}"
SCALE="${PG_BENCH_SCALE:-10}"
IMAGE="${POSTGRES_CLIENT_IMAGE:-postgres:17-alpine}"
DATABASE_DSN="${TEST_DATABASE_URL/postgresql+psycopg/postgresql}"
DOCKER_NETWORK_ARGS=()

if [ -n "${PG_BENCH_DOCKER_NETWORK:-}" ]; then
  DOCKER_NETWORK_ARGS+=(--network "$PG_BENCH_DOCKER_NETWORK")
fi

[ "$DATABASE_DSN" != "$TEST_DATABASE_URL" ] || {
  echo "TEST_DATABASE_URL must use the postgresql+psycopg scheme" >&2
  exit 1
}

if [ "${PG_BENCH_INITIALIZE:-no}" = "yes" ]; then
  echo "==> Initializing pgbench tables in the disposable target"
  docker run --rm "${DOCKER_NETWORK_ARGS[@]}" "$IMAGE" \
    pgbench --initialize --scale="$SCALE" --dbname="$DATABASE_DSN"
fi

echo "==> Running pgbench: clients=$CLIENTS threads=$THREADS duration=${DURATION}s"
docker run --rm "${DOCKER_NETWORK_ARGS[@]}" "$IMAGE" pgbench --select-only --no-vacuum \
  --client="$CLIENTS" --jobs="$THREADS" --time="$DURATION" --progress=30 \
  --dbname="$DATABASE_DSN"
