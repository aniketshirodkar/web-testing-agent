#!/usr/bin/env bash
# Dump or restore the live Plane Postgres database.
# Does not stop or reconfigure the Docker stack.
set -euo pipefail

DB_CONTAINER="${DB_CONTAINER:-plane-app-plane-db-1}"
DUMP="${DUMP:-/Users/aniketshirodkar/plane-selfhost/snapshots/target-a-clean.dump}"
REMOTE_DUMP="/tmp/target-a-clean.dump"

usage() {
  echo "Usage: $0 snapshot|restore|list" >&2
  echo "  snapshot  pg_dump the live database to \$DUMP" >&2
  echo "  restore   pg_restore \$DUMP over the live database" >&2
  echo "  list      pg_restore --list on \$DUMP" >&2
  exit 2
}

snapshot() {
  mkdir -p "$(dirname "$DUMP")"
  tmp="${DUMP}.partial"
  docker exec "$DB_CONTAINER" sh -c \
    'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner --no-acl' \
    >"$tmp"
  mv "$tmp" "$DUMP"
  echo "Wrote $DUMP"
}

list_dump() {
  if [[ ! -f "$DUMP" ]]; then
    echo "Dump not found: $DUMP" >&2
    exit 1
  fi
  docker cp "$DUMP" "$DB_CONTAINER:$REMOTE_DUMP"
  docker exec "$DB_CONTAINER" pg_restore --list "$REMOTE_DUMP"
  docker exec "$DB_CONTAINER" rm -f "$REMOTE_DUMP"
}

restore() {
  if [[ ! -f "$DUMP" ]]; then
    echo "Dump not found: $DUMP" >&2
    exit 1
  fi
  echo "Restoring $DUMP into the live database ($DB_CONTAINER). This replaces current data."
  docker cp "$DUMP" "$DB_CONTAINER:$REMOTE_DUMP"
  # Drop other sessions so --clean can take locks. The app reconnects on its own.
  docker exec "$DB_CONTAINER" sh -c \
    'PGPASSWORD="$POSTGRES_PASSWORD" psql -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid();"' \
    >/dev/null
  docker exec "$DB_CONTAINER" sh -c \
    "PGPASSWORD=\"\$POSTGRES_PASSWORD\" pg_restore -h 127.0.0.1 -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" --clean --if-exists --no-owner --no-acl $REMOTE_DUMP"
  docker exec "$DB_CONTAINER" rm -f "$REMOTE_DUMP"
  echo "Restored $DUMP"
}

case "${1:-}" in
  snapshot) snapshot ;;
  restore) restore ;;
  list) list_dump ;;
  *) usage ;;
esac
