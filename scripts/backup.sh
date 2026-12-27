#!/usr/bin/env bash
# Encrypted logical backup. Needs PGURL, BACKUP_KEY_FILE and BACKUP_DIR. Keeps 14 days.
set -euo pipefail
: "${PGURL:?}" "${BACKUP_KEY_FILE:?}" "${BACKUP_DIR:?}"
umask 077
mkdir -p "$BACKUP_DIR"
out="$BACKUP_DIR/pos-$(date -u +%Y%m%dT%H%M%SZ).dump.enc"
pg_dump --format=custom "$PGURL" | openssl enc -aes-256-cbc -pbkdf2 -salt -pass "file:$BACKUP_KEY_FILE" -out "$out.tmp"
mv "$out.tmp" "$out"
find "$BACKUP_DIR" -name 'pos-*.dump.enc' -mtime +14 -delete
echo "$out"
