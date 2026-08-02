#!/usr/bin/env bash
# Compressed logical backup of the production database with retention.
# Run manually or from cron, e.g.:
#   0 3 * * * /opt/pegas/backup-postgres.sh >> /opt/pegas/backups/backup.log 2>&1
set -Eeuo pipefail

APP_DIR="${APP_DIR:-/opt/pegas}"
BACKUP_DIR="${BACKUP_DIR:-$APP_DIR/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"

# shellcheck disable=SC1091
set -a; . "$APP_DIR/.env"; set +a

COMPOSE=(docker compose -f "$APP_DIR/compose.yml" -f "$APP_DIR/compose.prod.yml" --env-file "$APP_DIR/.env")

timestamp=$(date -u +%Y%m%dT%H%M%SZ)
target="$BACKUP_DIR/pegas-${timestamp}.dump"

mkdir -p "$BACKUP_DIR"

echo "==> Dumping database to $target"
# Custom format (-Fc): compressed, supports selective/parallel restore.
"${COMPOSE[@]}" exec -T postgres pg_dump \
  -U "${POSTGRES_USER:-pegas}" -d "${POSTGRES_DB:-pegas}" -Fc > "$target"

[ -s "$target" ] || { echo "backup file is empty" >&2; rm -f "$target"; exit 1; }

echo "==> Verifying archive is readable"
"${COMPOSE[@]}" exec -T postgres pg_restore --list /dev/stdin < "$target" >/dev/null

chmod 600 "$target"

echo "==> Pruning backups older than ${RETENTION_DAYS} days"
find "$BACKUP_DIR" -name 'pegas-*.dump' -mtime "+${RETENTION_DAYS}" -delete

echo "==> Backup complete: $target ($(du -h "$target" | cut -f1))"
echo "REMINDER: copy backups off this server (rclone/borg/S3) — a backup on"
echo "the same disk does not survive a dead VPS. See docs/runbook.md."
