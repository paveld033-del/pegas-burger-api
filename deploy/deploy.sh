#!/usr/bin/env bash
# Deploy an immutable image tag on this server.
#
#   ./deploy.sh ghcr.io/<owner>/<repo>:<git-sha>
#
# Sequence: login → pull → one-shot migration → start new version →
# readiness gate → record release. Any failure triggers rollback to the
# previously recorded release and exits non-zero.
#
# Environment (usually provided by CI over SSH):
#   GHCR_PULL_USER / GHCR_PULL_TOKEN  registry credentials (read:packages)
set -Eeuo pipefail

APP_DIR="${APP_DIR:-/opt/pegas}"
[ -f "$APP_DIR/.env" ] || { echo "$APP_DIR/.env is missing (see bootstrap-server.sh step 3)" >&2; exit 1; }
COMPOSE=(docker compose -f "$APP_DIR/compose.yml" -f "$APP_DIR/compose.prod.yml" --env-file "$APP_DIR/.env")
if grep -qx 'OBSERVABILITY_ENABLED=true' "$APP_DIR/.env"; then
  COMPOSE+=(--profile observability)
fi
RELEASES_FILE="$APP_DIR/releases/history"
IMAGE_TAG="${1:-}"
IMAGE_REF_RE='^ghcr\.io/[a-zA-Z0-9._-]+/[a-zA-Z0-9._-]+:[0-9a-f]{40}$'

log() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }
die() { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

[ -n "$IMAGE_TAG" ] || die "usage: deploy.sh <image:tag>"
[[ "$IMAGE_TAG" != *:latest ]] || die "refusing mutable tag: $IMAGE_TAG"
[[ "$IMAGE_TAG" =~ $IMAGE_REF_RE ]] \
  || die "expected ghcr.io/<owner>/<repo>:<full-lowercase-git-sha>"
mkdir -p "$APP_DIR/releases"

previous_tag=""
[ -f "$RELEASES_FILE" ] && previous_tag=$(tail -n 1 "$RELEASES_FILE" || true)

rollback() {
  local status=$?
  if [ -n "$previous_tag" ] && [ "$previous_tag" != "$IMAGE_TAG" ]; then
    printf '\033[1;31mDeployment failed (exit %s) — rolling back to %s\033[0m\n' \
      "$status" "$previous_tag" >&2
    IMAGE_TAG="$previous_tag" "${COMPOSE[@]}" up -d --wait --remove-orphans || true
  else
    printf '\033[1;31mDeployment failed and no previous release to roll back to\033[0m\n' >&2
  fi
  exit "$status"
}
trap rollback ERR

if [ -n "${GHCR_PULL_TOKEN:-}" ]; then
  log "Logging in to GHCR"
  printf '%s' "$GHCR_PULL_TOKEN" | docker login ghcr.io \
    --username "${GHCR_PULL_USER:?GHCR_PULL_USER required}" --password-stdin
fi

log "Pulling $IMAGE_TAG"
docker pull "$IMAGE_TAG"

export IMAGE_TAG
export GIT_SHA="${IMAGE_TAG##*:}"

log "Running one-shot database migration"
"${COMPOSE[@]}" run --rm migrate

log "Starting API and background services (health-gated)"
"${COMPOSE[@]}" up -d --wait --remove-orphans

log "Verifying deployment"
"$APP_DIR/verify-deployment.sh" "$IMAGE_TAG"

log "Recording release"
echo "$IMAGE_TAG" >> "$RELEASES_FILE"
tail -n 10 "$RELEASES_FILE" > "$RELEASES_FILE.tmp" && mv "$RELEASES_FILE.tmp" "$RELEASES_FILE"

log "Pruning images older than the last two releases"
docker image prune -f --filter "until=168h" >/dev/null || true

log "Deployed $IMAGE_TAG successfully"
