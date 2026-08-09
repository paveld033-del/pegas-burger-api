#!/usr/bin/env bash
# Restore a backup produced by backup-postgres.sh.
#   ./restore-postgres.sh /opt/pegas/backups/pegas-20260801T030000Z.dump
#
# DESTRUCTIVE: drops and recreates application objects in the target DB.
# Test this procedure regularly — an unrestorable backup is not a backup.
set -Eeuo pipefail

APP_DIR="${APP_DIR:-/opt/pegas}"
DUMP="${1:?usage: restore-postgres.sh <dump-file>}"

[ -f "$DUMP" ] || { echo "no such file: $DUMP" >&2; exit 1; }

set -a
# shellcheck disable=SC1091
. "$APP_DIR/.env"
set +a

COMPOSE=(docker compose -f "$APP_DIR/compose.yml" -f "$APP_DIR/compose.prod.yml" --env-file "$APP_DIR/.env")
api_stopped=false

recover_api() {
  local status=$?
  trap - ERR
  if [ "$api_stopped" = true ]; then
    echo "==> Restore failed; attempting to restart API" >&2
    "${COMPOSE[@]}" up -d --wait api || echo "ERROR: API restart failed; recover it manually" >&2
  fi
  exit "$status"
}

echo "!!! This will OVERWRITE database '${POSTGRES_DB:-pegas}'."
read -r -p "Type the database name to confirm: " answer
[ "$answer" = "${POSTGRES_DB:-pegas}" ] || { echo "aborted"; exit 1; }

echo "==> Stopping API so no writes race the restore"
"${COMPOSE[@]}" stop api
api_stopped=true
trap recover_api ERR

echo "==> Restoring $DUMP"
"${COMPOSE[@]}" exec -T postgres pg_restore \
  -U "${POSTGRES_USER:-pegas}" -d "${POSTGRES_DB:-pegas}" \
  --clean --if-exists --no-owner < "$DUMP"

echo "==> Starting API"
"${COMPOSE[@]}" up -d --wait api
api_stopped=false
trap - ERR

echo "==> Restore complete. Verify application behaviour before announcing recovery."
