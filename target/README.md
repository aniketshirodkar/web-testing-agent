# Target A

Plane v1.5.1 is already running at http://localhost:8080. Do not stop the Docker stack, rebuild images, or change ports for ordinary scored runs. Do not `docker compose down` Plane in order to work on Twenty.

Default live web and api images are `plane-frontend:defects-target-a` and `plane-backend:defects-target-a` (v1). They were swapped to the v2 tags for `v2_warm_1`–`v2_warm_3`, then put back. Worker, beat-worker, and migrator stay on `makeplane/plane-backend:v1.5.1`. The v2 tags (`plane-frontend:defects-target-a-v2` / `plane-backend:defects-target-a-v2`) still exist. Recreating `web` restores Caddy 300; the running container was put back to 5000/minute after the v1 swap. The v2 api image will not start unless `plane.env` is loaded in the shell that runs compose, because an empty `SECRET_KEY` makes `configure_instance` exit.

The web container's Caddyfile allows 300 static requests per minute per IP. A fresh browser loads more than that after sign-in, Caddy answers 429, and Plane reloads itself onto a blank page. The running container was raised to 5000/minute. Recreating `plane-app-web-1` from the official image restores 300. Put it back with:

```bash
docker exec plane-app-web-1 sh -c 'sed -i "s/events 300/events 5000/" /etc/caddy/Caddyfile && caddy reload --config /etc/caddy/Caddyfile'
```

The clean database snapshot is:

`/Users/aniketshirodkar/plane-selfhost/snapshots/target-a-clean.dump`

Trial accounts are in `/Users/aniketshirodkar/plane-selfhost/accounts.env` (outside this git repo) and in `brief/product-brief.md`.

Restore that dump before a scored run.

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
