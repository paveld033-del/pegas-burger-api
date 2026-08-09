#!/usr/bin/env bash
# Compressed logical backup of an external production PostgreSQL database.
# Run manually or from cron, e.g.:
#   0 3 * * * /opt/pegas/backup-postgres.sh >> /opt/pegas/backups/backup.log 2>&1
set -Eeuo pipefail

APP_DIR="${APP_DIR:-/opt/pegas}"
BACKUP_DIR="${BACKUP_DIR:-$APP_DIR/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"

set -a
# shellcheck disable=SC1091
. "$APP_DIR/.env"
set +a

POSTGRES_CLIENT_IMAGE="${POSTGRES_CLIENT_IMAGE:-postgres:17-alpine}"
DATABASE_DSN="${DATABASE_URL/postgresql+psycopg/postgresql}"

[ "$DATABASE_DSN" != "$DATABASE_URL" ] \
  || { echo "DATABASE_URL must use the postgresql+psycopg scheme" >&2; exit 1; }

timestamp=$(date -u +%Y%m%dT%H%M%SZ)
target="$BACKUP_DIR/pegas-${timestamp}.dump"

mkdir -p "$BACKUP_DIR"

echo "==> Dumping database to $target"
# Custom format (-Fc): compressed, supports selective/parallel restore.
docker run --rm "$POSTGRES_CLIENT_IMAGE" \
  pg_dump --dbname="$DATABASE_DSN" -Fc > "$target"

[ -s "$target" ] || { echo "backup file is empty" >&2; rm -f "$target"; exit 1; }

echo "==> Verifying archive is readable"
docker run --rm -i "$POSTGRES_CLIENT_IMAGE" \
  pg_restore --list /dev/stdin < "$target" >/dev/null

chmod 600 "$target"

echo "==> Pruning backups older than ${RETENTION_DAYS} days"
find "$BACKUP_DIR" -name 'pegas-*.dump' -mtime "+${RETENTION_DAYS}" -delete

echo "==> Backup complete: $target ($(du -h "$target" | cut -f1))"
echo "REMINDER: copy backups off this server (rclone/borg/S3) — a backup on"
echo "the same disk does not survive a dead VPS. See docs/runbook.md."
