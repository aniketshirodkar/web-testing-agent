# Twenty carry-over

Twenty is the second app. It is not installed. This page is the procedure for moving testing policy from Plane to Twenty. It does not start containers, clone Twenty, or pull images.

## Install later

Install happens later, outside this repo. The official path is the Twenty docker compose from the project [twentyhq/twenty](https://github.com/twentyhq/twenty), file `packages/twenty-docker/docker-compose.yml`. The local app is the CRM at the port in that compose file. Do not guess a host port here, and do not write accounts down until that install has created them.

Do not clone Twenty into this repo. Do not `docker pull`.

## Runs

The agent run uses the same entrypoint as Plane:

```bash
python -m agent.run --memory-dir <store>
```

Give the agent `targets/twenty/product-brief.md`. Do not give it `brief/product-brief.md`.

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

Do not read Twenty's source during the run. The human may read it to write or correct `targets/twenty/product-brief.md`. That brief is a draft until the instance exists.
