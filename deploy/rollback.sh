#!/usr/bin/env bash
# Roll back to the previous recorded release (or an explicit tag).
#   ./rollback.sh                 # previous release from history
#   ./rollback.sh ghcr.io/o/r:sha # explicit tag
set -Eeuo pipefail

APP_DIR="${APP_DIR:-/opt/pegas}"
[ -f "$APP_DIR/.env" ] || { echo "$APP_DIR/.env is missing" >&2; exit 1; }
RELEASES_FILE="$APP_DIR/releases/history"
COMPOSE=(docker compose -f "$APP_DIR/compose.yml" -f "$APP_DIR/compose.prod.yml" --env-file "$APP_DIR/.env")
if grep -qx 'OBSERVABILITY_ENABLED=true' "$APP_DIR/.env"; then
  COMPOSE+=(--profile observability)
fi

TARGET="${1:-}"
IMAGE_REF_RE='^ghcr\.io/[a-zA-Z0-9._-]+/[a-zA-Z0-9._-]+:[0-9a-f]{40}$'
if [ -z "$TARGET" ]; then
  [ -f "$RELEASES_FILE" ] || { echo "no release history at $RELEASES_FILE" >&2; exit 1; }
  # Last line = current, the one before = previous.
  TARGET=$(tail -n 2 "$RELEASES_FILE" | head -n 1)
  current=$(tail -n 1 "$RELEASES_FILE")
  if [ -z "$TARGET" ] || [ "$TARGET" = "$current" ]; then
    echo "no previous release recorded to roll back to" >&2
    exit 1
  fi
fi

[[ "$TARGET" != *:latest ]] || { echo "refusing mutable tag: $TARGET" >&2; exit 1; }
[[ "$TARGET" =~ $IMAGE_REF_RE ]] || {
  echo "expected ghcr.io/<owner>/<repo>:<full-lowercase-git-sha>" >&2
  exit 1
}

echo "==> Rolling back to $TARGET"
export IMAGE_TAG="$TARGET"
"${COMPOSE[@]}" up -d --wait --remove-orphans
"$APP_DIR/verify-deployment.sh" "$TARGET"
echo "$TARGET" >> "$RELEASES_FILE"
echo "==> Rollback to $TARGET complete"
echo "NOTE: database migrations are NOT downgraded automatically."
echo "This template uses expand/contract migrations so the previous app"
echo "version keeps working against the newer schema (docs/database.md)."
