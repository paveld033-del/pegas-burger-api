#!/usr/bin/env bash
# Post-deployment verification, run on the server by deploy.sh.
#   ./verify-deployment.sh ghcr.io/<owner>/<repo>:<git-sha>
set -Eeuo pipefail

APP_DIR="${APP_DIR:-/opt/pegas}"
IMAGE_TAG="${1:?usage: verify-deployment.sh <image:tag>}"
EXPECTED_SHA="${IMAGE_TAG##*:}"

COMPOSE=(docker compose -f "$APP_DIR/compose.yml" -f "$APP_DIR/compose.prod.yml" --env-file "$APP_DIR/.env")

echo "==> Waiting for readiness (via internal network)"
for i in $(seq 1 30); do
  if "${COMPOSE[@]}" exec -T api curl -fsS http://localhost:8000/health/ready >/dev/null 2>&1; then
    break
  fi
  [ "$i" -eq 30 ] && { echo "readiness never became green" >&2; exit 1; }
  sleep 2
done

echo "==> Checking deployed version matches $EXPECTED_SHA"
live=$("${COMPOSE[@]}" exec -T api curl -fsS http://localhost:8000/health/live)
echo "$live"
echo "$live" | grep -q "$EXPECTED_SHA" || {
  echo "running gitSha does not match the deployed tag" >&2
  exit 1
}

echo "==> Verification passed"
