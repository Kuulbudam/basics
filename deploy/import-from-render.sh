#!/usr/bin/env bash
# Copy every school, account, payment and file from the Render setup (its Neon
# database) into this server's database. Run once on the Oracle server, from
# this folder, after setup-server.sh has run twice (Basics is installed):
#
#   bash import-from-render.sh 'postgresql://user:pass@ep-xxx.neon.tech/neondb?sslmode=require'
#
# The address is Render's DATABASE_URL (Render > your service > Environment).
# Files were kept inside the database on Render, so they come across too.
# The source is only read, never changed.
set -euo pipefail
cd "$(dirname "$0")"
SRC="${1:?Usage: bash import-from-render.sh 'postgresql://...neon.tech/...?sslmode=require'}"
FORCE="${2:-}"

echo "==> Starting the database"
sudo docker compose up -d db
for i in $(seq 1 30); do sudo docker compose exec -T db pg_isready -U basics -d basics >/dev/null 2>&1 && break; sleep 2; done

USERS=$(sudo docker compose exec -T db psql -U basics -d basics -tAc "SELECT to_regclass('public.users') IS NOT NULL AND (SELECT COUNT(*) FROM users) > 0" 2>/dev/null || echo f)
if [ "$USERS" = "t" ] && [ "$FORCE" != "--replace" ]; then
  echo "This server already has accounts. To replace everything here with the Render data, run:" >&2
  echo "  bash import-from-render.sh '<render DATABASE_URL>' --replace" >&2
  exit 1
fi

echo "==> Checking the Render database"
MAJOR=$(sudo docker run --rm postgres:17-alpine psql "$SRC" -tAc "SELECT current_setting('server_version_num')::int / 10000")
echo "    PostgreSQL $MAJOR"
[ "$MAJOR" -ge 14 ] || { echo "Unexpected PostgreSQL version: $MAJOR" >&2; exit 1; }

echo "==> Stopping Basics on this server while the data comes in"
sudo docker compose stop web worker >/dev/null 2>&1 || true

DUMP="$(mktemp /tmp/basics-import.XXXXXX.sql)"
trap 'shred -u "$DUMP" 2>/dev/null || rm -f "$DUMP"' EXIT
echo "==> Copying the data (this can take a few minutes)"
sudo docker run --rm "postgres:${MAJOR}-alpine" pg_dump "$SRC" --no-owner --no-privileges --format=plain > "$DUMP"
echo "    $(du -h "$DUMP" | cut -f1) copied"

echo "==> Loading it here"
sudo docker compose exec -T db psql -U basics -d basics -v ON_ERROR_STOP=1 -q \
  -c "DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;"
# Settings a newer pg_dump writes that this server may not know are dropped.
grep -v -E '^SET (transaction_timeout|default_table_access_method)' "$DUMP" \
  | sudo docker compose exec -T db psql -U basics -d basics -v ON_ERROR_STOP=1 -q >/dev/null

echo "==> Starting Basics"
sudo docker compose up -d
for i in $(seq 1 45); do
  if sudo docker compose exec -T web python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=3).status == 200 else 1)" 2>/dev/null; then
    COUNTS=$(sudo docker compose exec -T db psql -U basics -d basics -tAc "SELECT (SELECT COUNT(*) FROM organizations) || ' schools, ' || (SELECT COUNT(*) FROM users) || ' accounts'")
    echo "Done: $COUNTS. Open $(grep '^BASICS_PUBLIC_URL=' .env | cut -d= -f2) and sign in as before."
    exit 0
  fi
  sleep 2
done
echo "Basics did not become ready. Check: sudo docker compose logs --tail=100 web" >&2
exit 1
