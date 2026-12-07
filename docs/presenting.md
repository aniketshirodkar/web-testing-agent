# Presenting the web testing agent

A 15-minute walkthrough of the submitted repo. Do the checks before you start. During the talk, show saved runs. A fresh agent run takes 10 to 20 minutes and about $1 to $2, so start one only if someone asks to see it live.

Repo: https://github.com/aniketshirodkar/web-testing-agent (private)

Spec mapped onto this repo: [trial.md](trial.md). The app under test is Plane at http://localhost:8080. The agent never sees Plane's source, the database, the server logs, or `seeds/`.

## Before you walk in

From the repo root:

```bash
cd ~/web-testing-agent
export PLAYWRIGHT_BROWSERS_PATH="$HOME/Library/Caches/ms-playwright"
```

That browser path is required in this shell. Without it, Playwright looks in an empty cache and every browser command fails.

Confirm the stack, then the rate limit, then that the app answers:

```bash
docker inspect plane-app-web-1 plane-app-api-1 --format '{{.Config.Image}}'
docker exec plane-app-web-1 grep -o "events [0-9]*" /etc/caddy/Caddyfile
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/
```

You want `plane-frontend:defects-target-a`, `plane-backend:defects-target-a`, `events 5000`, and `200`. If Caddy says `events 300`, a fresh sign-in blanks the page. Put it back:

```bash
docker exec plane-app-web-1 sh -c 'sed -i "s/events 300/events 5000/" /etc/caddy/Caddyfile && caddy reload --config /etc/caddy/Caddyfile'
```

Restore the database so the demo matches the scored runs. This replaces whatever is in Plane right now.

```bash
./target/reset.sh restore
```

Open two terminals and leave them up:

```bash
python3 -m http.server 8765
```

Viewer: http://localhost:8765/viewer/?run=clean_cold_2

The menu only lists folders under `runs/`. Those are the local copies. The redacted copies you submitted are in `eval/pack/`. To show one of those, use the folder picker in the viewer and choose `eval/pack/clean_cold_2` (the folder that contains `trace.jsonl` and `shots/`).

Optional, about 25 seconds, no model call. Signs in as the member and writes `runs/smoke/`.

```bash
.venv/bin/python -m agent.smoke
```

## What to say first

One minute, then go to the screen.

This is a black-box tester. It gets a URL and a one-page brief, drives a browser, and keeps a bug only when a generated script can reproduce it. It was scored against two baselines that had the same job and less help: a one-prompt model, and a crawler with no model.

The honest result on the planted defects: cold recall 0.33, warm recall 0.30, naive 0, scripted 0.20. The agent's precision is 1.00 cold and 0.92 warm. The crawler's precision is 0.09. Warm runs cost about two thirds of cold runs. Memory did not make a single run recall more. It made the series cover more: 3, then 5, then 6, then 7 distinct defects out of 10.

Three defects were never found: a negative number accepted in an archive setting (seed-05), a guest opening someone else's work item by editing the id (seed-08), and a cycle's completed count (seed-10).

## The demo, in order

### 1. The app, ten seconds

Open http://localhost:8080. Say that this is Plane, and the agent is not allowed to read it. Accounts and the six journeys are in `brief/product-brief.md`. Do not read the passwords out loud.

### 2. The numbers

Open `README.md` and stop on the table and the two charts.

```bash
open README.md
open eval/recall_vs_cost.png
open eval/learning_curve.png
```

Say what each chart is. Recall against cost: the agent spends about $1 to $2 and finds a third of the defects. The crawler spends nothing and finds two, buried in noise. The learning curve is cumulative unique defects along cold_1, then warm_1, warm_2, warm_3 on the same memory. It climbs to 7. It is not 10.

Rebuild the table in front of them if you want to show it is not handwritten:

```bash
.venv/bin/python -m eval.score
```

That rewrites `eval/pack/results.md` and both charts from `eval/pack/triage.json`.

### 3. One run, in the viewer

http://localhost:8765/viewer/?run=clean_cold_2

Click a journey step and point at four things on one line: the intent, the action, the screenshot, and the cost. Then open the summary:

```bash
open runs/clean_cold_2/summary.md
```

Point at coverage (which journeys, and the pages linked but never opened) and the top findings. This run kept five, all planted: the guest who can save a work item, the Your work link that 404s, the comment that posts again on refresh, the console error on the work item list, and the unlabeled project-name field.

### 4. A finding is kept only if it replays

Show the script, then run it. The password placeholder in the script is filled from the environment. Use the member password from `brief/product-brief.md`.

```bash
export WTA_PASSWORD_WORKSPACE_MEMBER='<member password from brief/product-brief.md>'
.venv/bin/python eval/pack/clean_cold_1/replays/your-work-404.py
echo "exit $?"
```

Exit 42 means the defect is still there. Exit 0 would mean it is gone. Exit 2 means the script could not finish. Say that anything which does not exit 42 is dropped, which is why the crawler's 45 findings are not in the agent's report.

### 5. Ground truth, separate from the agent

The oracles are how recall is measured. The agent never runs them. On the v1 stack this one should exit 1, meaning the defect is present.

```bash
export PLANE_EMAIL=admin@example.com
export PLANE_PASSWORD='<admin password from brief/product-brief.md>'
export PLANE_WORKSPACE=qa
export PLANE_PROJECT_ID=1749c25e-a8c7-436d-b7f0-484a7e8447b7
.venv/bin/python seeds/oracles/seed_02_console_error.py
echo "exit $?"
```

### 6. What it remembered

```bash
open runs/clean_memory/policy/a-success-toast-is-not-proof-of-a-single-persisted-write.md
open runs/clean_warm_1/memory.diff
```

Two layers. `app` is notes about this product. `policy` is general lessons. Cold starts empty. Warm reads the store and writes back. The diff is what that run added. The cap is 32 KB, and the notes are Markdown so a person can read them.

The v2 runs and the Twenty warm run were given only the `policy` folder, not the Plane page notes, so a renamed screen could still be noticed.

### 7. The other two checks, from the pack

Do not swap images or start Twenty during the talk.

v2, three warm runs, about $1 each. New defect found: the success toast's View link opens workspace settings (`eval/pack/v2_warm_2`). Also found seed-01, 03, 04, 07, and 09. Not found: seed-06, 08, 10, and the guest invitation. seed-02 and seed-05 were not reported, and their oracles exit 0 on v2, so those two are fixed.

Twenty, no planted defects. Cold stopped on the budget at $3.55 with 3 of 4 journeys. Warm, using the Plane policy notes, finished at $1.96 with the same 3 journeys. Both missed "create an opportunity."

Docker: `eval/pack/docker_retest_1/run.json`. One warm run of the image, 5 of 6 journeys, $1.90. Open the summary and mention the container-only finding: "Go to workspace" points at a host name the container cannot resolve.

```bash
open eval/pack/v2_warm_2/summary.md
open eval/pack/twenty_warm_1/summary.md
open eval/pack/docker_retest_1/run.json
```

## If they ask to see a live run

Say it costs money and takes about fifteen minutes. Restore first so it does not test leftover demo data.

```bash
./target/reset.sh restore
export XAI_API_KEY='<the key already in your environment>'
export PLAYWRIGHT_BROWSERS_PATH="$HOME/Library/Caches/ms-playwright"
.venv/bin/python -m agent.run \
  --url http://localhost:8080 \
  --mode cold \
  --live \
  --run-id demo_cold \
  --out runs/demo_cold
```

`cold` starts with no memory. `warm` needs `--memory-dir runs/clean_memory`. `naive` is the one-sentence baseline. The scored pack naive runs stopped in cents; later code keeps it going until a step floor.

When it finishes, open http://localhost:8765/viewer/?run=demo_cold

A shorter, cheaper slice of the loop:

```bash
.venv/bin/python -m agent.run \
  --url http://localhost:8080 \
  --mode cold \
  --live \
  --phases explore,review \
  --max-steps 20 \
  --run-id demo_slice \
  --out runs/demo_slice
```

The scripted baseline, no model, about two minutes:

```bash
.venv/bin/python -m eval.scripted_run runs/demo_scripted http://localhost:8080
```

## Commands you should not run while presenting

- Do not `docker compose down` Plane. Twenty is a separate compose project and Plane has to stay up.
- Do not swap to the v2 images unless you have sourced `~/plane-selfhost/plane-app/plane.env` first. An empty `SECRET_KEY` makes the v2 API crash on startup. Recreating the web container also resets Caddy to 300, and you have to put 5000 back.
- Do not present anything in `eval/pack/archive/`. Those runs include the period when the agent was given seed-specific hints. The reported numbers are only the `clean_*` runs, plus the v2, Twenty, and Docker runs named above.

## If something breaks

| What you see | What to do |
| --- | --- |
| Blank page right after sign-in | Caddy is back at 300. Run the `events 5000` command above. |
| Playwright cannot find a browser | Export `PLAYWRIGHT_BROWSERS_PATH` as above. |
| Replay exits 2 | The database is dirty or the app is down. `./target/reset.sh restore`, wait until `/` returns 200, run it again. |
| Viewer menu is empty | The server was not started from the repo root, or you are looking at `eval/pack/` and need the folder picker. |
| `XAI_API_KEY is not set` | Only a live agent run needs it. The viewer, the score command, and a replay do not. |

## Where the pieces are

| Question | Open |
| --- | --- |
| What did a run cost, and which journeys finished? | `runs/<id>/run.json` or `eval/pack/<id>/run.json` |
| Why did it take step N? | The viewer, or `trace.jsonl` |
| What did it report? | `summary.md` and `findings.json` |
| Can a developer replay it? | `replays/<finding>.py`, exit 42 |
| What did it know at the start? | `memory-start/` versus `memory/`, and `memory.diff` |
| How is recall computed? | `eval/pack/triage.json` and `python -m eval.score` |
| What is a real defect, independent of the agent? | `seeds/catalog.yaml` and `seeds/oracles/` |
