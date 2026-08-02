#!/usr/bin/env bash
# Roll back to the previous recorded release (or an explicit tag).
#   ./rollback.sh                 # previous release from history
#   ./rollback.sh ghcr.io/o/r:sha # explicit tag
set -Eeuo pipefail

APP_DIR="${APP_DIR:-/opt/pegas}"
RELEASES_FILE="$APP_DIR/releases/history"
COMPOSE=(docker compose -f "$APP_DIR/compose.yml" -f "$APP_DIR/compose.prod.yml" --env-file "$APP_DIR/.env")

TARGET="${1:-}"
if [ -z "$TARGET" ]; then
  [ -f "$RELEASES_FILE" ] || { echo "no release history at $RELEASES_FILE" >&2; exit 1; }
  # Last line = current, the one before = previous.
  TARGET=$(tail -n 2 "$RELEASES_FILE" | head -n 1)
  current=$(tail -n 1 "$RELEASES_FILE")
  [ -n "$TARGET" ] && [ "$TARGET" != "$current" ] \
    || { echo "no previous release recorded to roll back to" >&2; exit 1; }
fi

echo "==> Rolling back to $TARGET"
export IMAGE_TAG="$TARGET"
"${COMPOSE[@]}" up -d --wait api
"$APP_DIR/verify-deployment.sh" "$TARGET"
echo "$TARGET" >> "$RELEASES_FILE"
echo "==> Rollback to $TARGET complete"
echo "NOTE: database migrations are NOT downgraded automatically."
echo "This template uses expand/contract migrations so the previous app"
echo "version keeps working against the newer schema (docs/database.md)."
