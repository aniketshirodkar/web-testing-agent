# Twenty

Twenty CRM is running at [http://localhost:3000](http://localhost:3000) from the official docker compose in this directory (upstream [twentyhq/twenty](https://github.com/twentyhq/twenty) `packages/twenty-docker/docker-compose.yml`, image `twentycrm/twenty:v2.66.3`).

Do not clone Twenty into this repo. Compose, env, and accounts live here. The Plane stack on port 8080 is a different project; do not `docker compose down` anything named plane.

## Status

Reachable. Health: `http://localhost:3000/healthz`. Sign-in is email/password. There is no mail server; accounts were created in this workspace already.

Workspace: **WTA Twenty**. Sample records: five companies (Airbnb, Anthropic, Figma, Notion, Stripe), five people, six opportunities.

Trial emails and passwords: `targets/twenty/accounts.env` (gitignored). The same rows are in `product-brief.md` for the agent.

| Role | Email | Notes |
| --- | --- | --- |
| Admin | admin@twenty.local | Built-in Admin. Workspace creator. |
| Member | member@twenty.local | Built-in Member. Can create and edit records. |
| Guest | guest@twenty.local | Custom Guest role: can see records, cannot create or edit them. |

`twenty_policy_3` completed with 3/4 journeys (Sign in, Create a company, Create a person and link it) after GraphQL `crm_events` capture was fixed. Earlier `twenty_cold_2` / `twenty_policy_2` signed in with 0 credit because `currentUser` was dropped.

## Start / stop

From this directory (`targets/twenty/`):

```bash
cp .env.example .env   # first time only; fill ENCRYPTION_KEY, APP_SECRET, PG_DATABASE_PASSWORD
docker compose up -d
curl -sS http://localhost:3000/healthz
```

Stop Twenty only (leaves Plane alone):

```bash
docker compose -f targets/twenty/docker-compose.yml down
```

Do not pass `-v` unless you intend to wipe the Twenty database. Recreating accounts after a volume wipe is not automated.

Compose project name is `twenty`. Containers: `twenty-server-1` (host port 3000), `twenty-worker-1`, `twenty-db-1`, `twenty-redis-1`.

## Runs

The agent run uses the same entrypoint as Plane. Pass `--target twenty` and the Twenty brief. Do not give the agent `brief/product-brief.md`.

```bash
python -m agent.run --target twenty --brief targets/twenty/product-brief.md --url http://localhost:3000 --mode cold --live
```

`--target twenty` already defaults the brief to `targets/twenty/product-brief.md`. Caps stay $4 and 40 minutes.

`agent/memory/` is code, not a store. Notes live in the directory you pass as `--memory-dir`. A store has two layers: `app/` (facts about one product) and `policy/` (testing tactics that may move). See `agent/memory/README.md`.

### Warm store: policy only

Copy only the `policy/` layer from the Plane memory store (the directory that Plane run passed as `--memory-dir`). Start with an empty `app/` layer. Do not copy Plane `app/`, and do not copy `.before/`.

```bash
PLANE_STORE=<plane-memory-dir>
TWENTY_STORE=runs/twenty/memory

rm -rf "$TWENTY_STORE"
mkdir -p "$TWENTY_STORE/app" "$TWENTY_STORE/policy"
cp -R "$PLANE_STORE/policy/." "$TWENTY_STORE/policy/"
```

`app/` stays empty: no Plane routes, roles, or journeys. Do not add Twenty facts to `policy/`. Point `--memory-dir` at `$TWENTY_STORE`. A warm run loads `policy/` and that empty `app/`.

### Cold versus warm

A cold run on Twenty uses that same store and the same empty `app/` layer. Cold does not read `policy/` either: a cold load returns nothing and does not open the layer files. The comparison is warm-with-policy versus cold. It is not a comparison against Plane's `app/` layer.

## Source

Do not read Twenty's source during the run. The human may read it to write or correct `targets/twenty/product-brief.md`.
