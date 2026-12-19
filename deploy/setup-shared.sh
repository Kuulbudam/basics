#!/usr/bin/env bash
# Install Basics on a server that already runs another site behind Caddy (for
# example the Oracle server hosting Atelier), without touching that site.
# Run from this folder:
#
#   bash setup-shared.sh you@example.com basics.atlcandela.name.ng
#
# First run: installs Docker if needed and writes .env (fill in your keys).
# Second run: builds and starts Basics, and adds its address to the server's Caddy.
# Safe to run again at any time (for example if the other site's setup rewrote
# /etc/caddy/Caddyfile and Basics stopped answering).
set -euo pipefail
EMAIL="${1:?Usage: bash setup-shared.sh you@example.com basics.yourdomain.com}"
DOMAIN="${2:?Usage: bash setup-shared.sh you@example.com basics.yourdomain.com}"
cd "$(dirname "$0")"
PORT=8090

command -v caddy >/dev/null || { echo "No Caddy on this server. Use setup-server.sh instead (it brings its own)." >&2; exit 1; }

if ! command -v docker >/dev/null; then
  echo "==> Installing Docker"
  curl -fsSL https://get.docker.com | sudo sh
fi
sudo systemctl enable --now docker >/dev/null

if ! swapon --show | grep -q .; then
  echo "==> Adding 2 GB of swap"
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile >/dev/null && sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

if [ ! -f .env ]; then
  cp .env.example .env
  sed -i "s|^BASICS_DOMAIN=.*|BASICS_DOMAIN=$DOMAIN|" .env
  sed -i "s|^BASICS_PUBLIC_URL=.*|BASICS_PUBLIC_URL=https://$DOMAIN|" .env
  sed -i "s|^BASICS_TRUSTED_HOSTS=.*|BASICS_TRUSTED_HOSTS=$DOMAIN|" .env
  sed -i "s|^ACME_EMAIL=.*|ACME_EMAIL=$EMAIL|" .env
  sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(openssl rand -hex 32)|" .env
  sed -i "s|^BACKUP_PASSPHRASE=.*|BACKUP_PASSPHRASE=$(openssl rand -hex 32)|" .env
  # Shared server: lighter settings, and both compose files for every command.
  sed -i "s|^BASICS_WEB_WORKERS=.*|BASICS_WEB_WORKERS=2|; s|^BASICS_WORKER_THREADS=.*|BASICS_WORKER_THREADS=2|" .env
  cat >> .env <<ENV

# ---- Sharing this server with another site (set by setup-shared.sh)
COMPOSE_FILE=docker-compose.yml:docker-compose.shared.yml
BASICS_LOCAL_PORT=$PORT
PG_SHARED_BUFFERS=256MB
PG_CACHE=1GB
ENV
  chmod 600 .env
  echo
  echo "    Basics will live at https://$DOMAIN"
  echo "    1. Point a DNS A record for $DOMAIN at this server's IP."
  echo "    2. nano .env  and fill in your keys (copy them from Render if you are moving)."
  echo "    3. Run this script again:  bash setup-shared.sh $EMAIL $DOMAIN"
  echo "    Copy BACKUP_PASSPHRASE from .env somewhere safe (a password manager)."
  exit 0
fi

echo "==> Building and starting Basics (the first build takes a few minutes)"
mkdir -p backups && chmod 700 backups
sudo docker compose up -d --build

echo "==> Adding https://$DOMAIN to the server's Caddy"
SITE=/etc/caddy/basics.caddy
sudo tee "$SITE" >/dev/null <<CADDY
# Basics (added by basics/deploy/setup-shared.sh). The app runs in Docker on 127.0.0.1:$PORT.
$DOMAIN {
	encode zstd gzip
	request_body {
		max_size 320MB
	}
	header -Server
	@private path /docs* /openapi.json /redoc* /engine* /analysis* /transcription* /script-analysis*
	respond @private 404
	reverse_proxy 127.0.0.1:$PORT {
		transport http {
			response_header_timeout 300s
		}
	}
}
CADDY
grep -qxF "import $SITE" /etc/caddy/Caddyfile || printf '\nimport %s\n' "$SITE" | sudo tee -a /etc/caddy/Caddyfile >/dev/null
sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null
sudo systemctl reload caddy

for i in $(seq 1 45); do
  if curl -fsS "http://127.0.0.1:$PORT/ready" >/dev/null 2>&1; then
    echo "==> Basics is running at https://$DOMAIN (the certificate arrives within a minute)."
    echo "    Moving from Render?  bash import-from-render.sh '<Render DATABASE_URL>'"
    echo "    Starting fresh?      sudo docker compose exec web python -m app.cli create-school --name \"Your School\" --admin-name \"Your Name\" --admin-email you@school.edu"
    exit 0
  fi
  sleep 2
done
echo "Basics did not become ready. Check: sudo docker compose logs --tail=100 web" >&2
exit 1
