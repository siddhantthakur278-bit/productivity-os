#!/usr/bin/env bash
# Usage: PGURL=<empty database> BACKUP_KEY_FILE=... scripts/restore.sh <file>
set -euo pipefail
: "${PGURL:?}" "${BACKUP_KEY_FILE:?}"
openssl enc -d -aes-256-cbc -pbkdf2 -pass "file:$BACKUP_KEY_FILE" -in "$1" \
  | pg_restore --no-owner --exit-on-error --dbname "$PGURL"
