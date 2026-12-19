#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu 22.04/24.04 server (Oracle Cloud Always Free,
# or any VPS). Run as the default user (ubuntu) from this folder:
#
#   bash setup-server.sh you@example.com            # uses <server-ip>.sslip.io
#   bash setup-server.sh you@example.com basics.yourschool.edu
#
# It installs Docker, turns on the firewall and automatic security updates,
# hardens SSH, generates secrets into .env, and starts Basics.
set -euo pipefail

EMAIL="${1:?Usage: bash setup-server.sh you@example.com [domain]}"
DOMAIN="${2:-}"
cd "$(dirname "$0")"

echo "==> Updating the system and installing Docker, firewall, automatic updates"
sudo apt-get update -y
sudo DEBIAN_FRONTEND=noninteractive apt-get upgrade -y
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y ca-certificates curl ufw fail2ban unattended-upgrades openssl
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sudo sh
fi
sudo usermod -aG docker "$USER" || true
sudo systemctl enable --now docker

echo "==> Automatic security updates"
sudo dpkg-reconfigure -f noninteractive unattended-upgrades

echo "==> Firewall: only SSH, HTTP and HTTPS"
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 443/udp
sudo ufw --force enable
# Oracle images also ship iptables rules that block 80/443; open them.
if sudo iptables -L INPUT -n 2>/dev/null | grep -q "REJECT"; then
  sudo iptables -I INPUT 1 -p tcp --dport 80 -j ACCEPT
  sudo iptables -I INPUT 1 -p tcp --dport 443 -j ACCEPT
  sudo iptables -I INPUT 1 -p udp --dport 443 -j ACCEPT
  sudo sh -c 'command -v netfilter-persistent >/dev/null && netfilter-persistent save' || true
fi

echo "==> SSH: keys only, no root login"
sudo sed -i -E 's/^#?PasswordAuthentication .*/PasswordAuthentication no/; s/^#?PermitRootLogin .*/PermitRootLogin no/' /etc/ssh/sshd_config
sudo systemctl restart ssh || sudo systemctl restart sshd || true
sudo systemctl enable --now fail2ban

echo "==> Swap (protects against running out of memory)"
if ! swapon --show | grep -q .; then
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo "==> Settings and secrets"
if [ ! -f .env ]; then
  cp .env.example .env
  IP=$(curl -fsS https://api.ipify.org || curl -fsS https://ifconfig.me)
  [ -z "$DOMAIN" ] && DOMAIN="$(echo "$IP" | tr '.' '-').sslip.io"
  sed -i "s|^BASICS_DOMAIN=.*|BASICS_DOMAIN=$DOMAIN|" .env
  sed -i "s|^BASICS_PUBLIC_URL=.*|BASICS_PUBLIC_URL=https://$DOMAIN|" .env
  sed -i "s|^BASICS_TRUSTED_HOSTS=.*|BASICS_TRUSTED_HOSTS=$DOMAIN|" .env
  sed -i "s|^ACME_EMAIL=.*|ACME_EMAIL=$EMAIL|" .env
  sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(openssl rand -hex 32)|" .env
  sed -i "s|^BACKUP_PASSPHRASE=.*|BACKUP_PASSPHRASE=$(openssl rand -hex 32)|" .env
  chmod 600 .env
  echo
  echo "    Address: https://$DOMAIN"
  echo "    Now edit .env: email (BASICS_BREVO_API_KEY, or BASICS_SMTP_USER / BASICS_SMTP_PASSWORD),"
  echo "    BASICS_SMTP_FROM and BASICS_AI_API_KEY, then run this script again:   bash setup-server.sh $EMAIL"
  echo "    Moving from Render? See docs/DEPLOY.md, 'Moving from Render to the Oracle server'."
  echo "    Copy BACKUP_PASSPHRASE from .env somewhere safe (a password manager)."
  exit 0
fi

mkdir -p backups && chmod 700 backups
sudo docker compose up -d --build
echo "==> Running. Create your first school with:"
echo "    sudo docker compose exec web python -m app.cli create-school --name \"Your School\" --admin-name \"Your Name\" --admin-email you@school.edu"
