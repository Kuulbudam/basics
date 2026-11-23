#!/usr/bin/env bash
# Get the newest code from GitHub, rebuild, and restart. The database keeps
# running throughout. Used by the deploy workflow over SSH, or by hand.
set -euo pipefail
cd "$(dirname "$0")"
git pull --ff-only
docker compose build web
docker compose up -d --remove-orphans
docker image prune -f >/dev/null
for i in $(seq 1 30); do
  if docker compose exec -T web python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=3).status == 200 else 1)" 2>/dev/null; then
    echo "Basics is up."; exit 0
  fi
  sleep 2
done
echo "Basics did not become ready. Check: docker compose logs --tail=100 web" >&2
exit 1
