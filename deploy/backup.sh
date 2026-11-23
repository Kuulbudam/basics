#!/bin/sh
# Nightly PostgreSQL backup, encrypted when BACKUP_PASSPHRASE is set.
# Keeps BACKUP_KEEP_DAYS days. Runs inside the "backup" container.
#
# Restore (on the server):
#   gunzip -c backups/basics-YYYY-MM-DD.sql.gz | docker compose exec -T db psql -U basics -d basics
#   (encrypted: openssl enc -d -aes-256-cbc -pbkdf2 -in FILE.enc -pass env:BACKUP_PASSPHRASE | gunzip | ...)
set -eu
apk add --no-cache openssl >/dev/null 2>&1 || true
mkdir -p /backups

while true; do
  stamp=$(date -u +%Y-%m-%d)
  out="/backups/basics-$stamp.sql.gz"
  if pg_dump -h db -U basics -d basics --no-owner | gzip -9 > "$out.tmp"; then
    if [ -n "${BACKUP_PASSPHRASE:-}" ]; then
      openssl enc -aes-256-cbc -pbkdf2 -salt -in "$out.tmp" -out "$out.enc" -pass env:BACKUP_PASSPHRASE
      rm -f "$out.tmp"
      chmod 600 "$out.enc"
      echo "backup written: $out.enc"
    else
      mv "$out.tmp" "$out"
      chmod 600 "$out"
      echo "backup written: $out"
    fi
  else
    echo "BACKUP FAILED at $(date -u)" >&2
    rm -f "$out.tmp"
  fi
  find /backups -name 'basics-*.sql.gz*' -mtime +"${BACKUP_KEEP_DAYS:-14}" -delete
  sleep 86400
done
