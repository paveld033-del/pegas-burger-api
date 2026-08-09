#!/usr/bin/env bash
# Restore a backup produced by backup-postgres.sh.
#   ./restore-postgres.sh /opt/pegas/backups/pegas-20260801T030000Z.dump
#
# DESTRUCTIVE: drops and recreates application objects in the external target DB.
# Test this procedure regularly — an unrestorable backup is not a backup.
set -Eeuo pipefail

APP_DIR="${APP_DIR:-/opt/pegas}"
DUMP="${1:?usage: restore-postgres.sh <dump-file>}"

[ -f "$DUMP" ] || { echo "no such file: $DUMP" >&2; exit 1; }
[ -f "$APP_DIR/.env" ] || { echo "$APP_DIR/.env is missing" >&2; exit 1; }

set -a
# shellcheck disable=SC1091
. "$APP_DIR/.env"
set +a

COMPOSE=(docker compose -f "$APP_DIR/compose.yml" -f "$APP_DIR/compose.prod.yml" --env-file "$APP_DIR/.env")
if grep -qx 'OBSERVABILITY_ENABLED=true' "$APP_DIR/.env"; then
  COMPOSE+=(--profile observability)
fi
POSTGRES_CLIENT_IMAGE="${POSTGRES_CLIENT_IMAGE:-postgres:17-alpine}"
DATABASE_DSN="${DATABASE_URL/postgresql+psycopg/postgresql}"
writers_stopped=false

[ "$DATABASE_DSN" != "$DATABASE_URL" ] \
  || { echo "DATABASE_URL must use the postgresql+psycopg scheme" >&2; exit 1; }

database_name=$(docker run --rm "$POSTGRES_CLIENT_IMAGE" \
  psql --dbname="$DATABASE_DSN" -Atqc 'SELECT current_database()')

recover_api() {
  local status=$?
  trap - ERR
  if [ "$writers_stopped" = true ]; then
    echo "==> Restore failed; attempting to restart application services" >&2
    "${COMPOSE[@]}" up -d --wait --remove-orphans \
      || echo "ERROR: application restart failed; recover it manually" >&2
  fi
  exit "$status"
}

echo "!!! This will OVERWRITE external database '${database_name}'."
read -r -p "Type '${database_name}' to confirm: " answer
[ "$answer" = "$database_name" ] || { echo "aborted"; exit 1; }

echo "==> Stopping API, workers, and scheduler so no writes race the restore"
"${COMPOSE[@]}" stop api worker beat
writers_stopped=true
trap recover_api ERR

echo "==> Restoring $DUMP"
docker run --rm -i "$POSTGRES_CLIENT_IMAGE" \
  pg_restore --dbname="$DATABASE_DSN" \
  --clean --if-exists --no-owner < "$DUMP"

echo "==> Starting application services"
"${COMPOSE[@]}" up -d --wait --remove-orphans
writers_stopped=false
trap - ERR

echo "==> Restore complete. Verify application behaviour before announcing recovery."
