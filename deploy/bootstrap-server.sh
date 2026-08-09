#!/usr/bin/env bash
# One-time provisioning of a fresh Ubuntu 22.04/24.04 (or Debian 12) VPS.
# Run as root:  bash bootstrap-server.sh
#
# Idempotent: safe to re-run. Never disables SSH password login by itself —
# do that manually AFTER confirming key-based access works (see docs/deployment.md).
set -Eeuo pipefail

DEPLOY_USER="${DEPLOY_USER:-deploy}"
APP_DIR="${APP_DIR:-/opt/pegas}"

log() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }
die() { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "run as root"

# shellcheck disable=SC1091
. /etc/os-release

log "Installing Docker Engine + Compose plugin from the official repository"
if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  apt-get update
  apt-get install -y ca-certificates curl gnupg jq
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL "https://download.docker.com/linux/${ID}/gpg" \
    -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/${ID} \
${VERSION_CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
else
  apt-get install -y jq
  echo "docker and Compose already installed: $(docker --version)"
fi

log "Creating deploy user '${DEPLOY_USER}'"
if ! id "$DEPLOY_USER" >/dev/null 2>&1; then
  useradd --create-home --shell /bin/bash "$DEPLOY_USER"
fi
usermod -aG docker "$DEPLOY_USER"

log "Copying root's authorized SSH keys to ${DEPLOY_USER} (if any)"
if [ -f /root/.ssh/authorized_keys ]; then
  install -d -m 700 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "/home/${DEPLOY_USER}/.ssh"
  install -m 600 -o "$DEPLOY_USER" -g "$DEPLOY_USER" \
    /root/.ssh/authorized_keys "/home/${DEPLOY_USER}/.ssh/authorized_keys"
fi

log "Creating application directories under ${APP_DIR}"
install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" \
  "$APP_DIR" "$APP_DIR/backups" "$APP_DIR/releases"

log "Configuring UFW firewall: allow SSH, HTTP, HTTPS only"
apt-get install -y ufw
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable
# PostgreSQL/Redis are never exposed: they live on the internal Docker
# network and no compose file publishes their ports in production.

log "Enabling unattended security updates"
apt-get install -y unattended-upgrades
dpkg-reconfigure -f noninteractive unattended-upgrades

log "Enabling Docker log rotation"
daemon_defaults=$(mktemp)
daemon_merged=$(mktemp)
cat > "$daemon_defaults" <<'JSON'
{
  "log-driver": "json-file",
  "log-opts": { "max-size": "20m", "max-file": "5" }
}
JSON
if [ -f /etc/docker/daemon.json ]; then
  jq -s '.[0] * .[1]' /etc/docker/daemon.json "$daemon_defaults" > "$daemon_merged"
else
  cp "$daemon_defaults" "$daemon_merged"
fi
install -m 0644 "$daemon_merged" /etc/docker/daemon.json
rm -f "$daemon_defaults" "$daemon_merged"
systemctl restart docker

cat <<EOF

Bootstrap complete. Next steps (see docs/deployment.md for details):

 1. DNS: create an A record for your domain pointing to this server's IP.
 2. Copy compose.yml, compose.prod.yml and deploy/*.sh into ${APP_DIR} once.
    Later production deploys synchronize their exact versions from GitHub.
 3. Create ${APP_DIR}/.env with production values (POSTGRES_PASSWORD,
    JWT_SECRET_KEYS, APP_DOMAIN, ACME_EMAIL, ...). chmod 600 it.
 4. In GitHub: set Environment secrets PROD_SSH_HOST/USER/KEY and
    GHCR_PULL_TOKEN (a fine-grained PAT with read:packages only).
 5. Verify you can SSH as '${DEPLOY_USER}' with your key, and ONLY THEN
    disable password authentication in /etc/ssh/sshd_config.
EOF
