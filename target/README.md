# Target A

Plane v1.5.1 is already running at http://localhost:8080. Do not stop the Docker stack, rebuild images, or change ports.

The clean database snapshot is:

`/Users/aniketshirodkar/plane-selfhost/snapshots/target-a-clean.dump`

Trial accounts are in `/Users/aniketshirodkar/plane-selfhost/accounts.env` (outside this git repo) and in `brief/product-brief.md`.

## Snapshot

From this worktree:

```bash
./target/reset.sh snapshot
```

That runs `pg_dump -Fc` inside `plane-app-plane-db-1` and writes the dump path above. It does not restore.

## List the dump

```bash
./target/reset.sh list
```

Equivalent:

```bash
docker cp /Users/aniketshirodkar/plane-selfhost/snapshots/target-a-clean.dump plane-app-plane-db-1:/tmp/target-a-clean.dump
docker exec plane-app-plane-db-1 pg_restore --list /tmp/target-a-clean.dump
docker exec plane-app-plane-db-1 rm -f /tmp/target-a-clean.dump
```

## Restore

This replaces the data in the live database. The containers stay up; other database sessions are disconnected so `pg_restore --clean` can run. The app reconnects on its own.

```bash
./target/reset.sh restore
```

Equivalent:

```bash
docker cp /Users/aniketshirodkar/plane-selfhost/snapshots/target-a-clean.dump plane-app-plane-db-1:/tmp/target-a-clean.dump
docker exec plane-app-plane-db-1 sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" psql -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid();"'
docker exec plane-app-plane-db-1 sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_restore -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --no-acl /tmp/target-a-clean.dump'
docker exec plane-app-plane-db-1 rm -f /tmp/target-a-clean.dump
```
