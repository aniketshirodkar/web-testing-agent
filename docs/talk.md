# Talk notes (local only — not in git)

15 minutes. Show saved runs. Do not start a live agent run unless they ask. Spec coverage for the repo is `docs/trial.md`.

Repo: https://github.com/aniketshirodkar/web-testing-agent (private)

## Before you walk in

```bash
cd ~/web-testing-agent
export PLAYWRIGHT_BROWSERS_PATH="$HOME/Library/Caches/ms-playwright"
docker inspect plane-app-web-1 plane-app-api-1 --format '{{.Config.Image}}'
docker exec plane-app-web-1 grep -o "events [0-9]*" /etc/caddy/Caddyfile
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/
./target/reset.sh restore
python3 -m http.server 8765
```

Want: `plane-frontend:defects-target-a`, `plane-backend:defects-target-a`, `events 5000`, `200`.

Viewer: http://localhost:8765/viewer/?run=clean_cold_2  
Pack copies are under `eval/pack/` — use the folder picker if the menu is empty.

Caddy at 300 blanks the page after sign-in:

```bash
docker exec plane-app-web-1 sh -c 'sed -i "s/events 300/events 5000/" /etc/caddy/Caddyfile && caddy reload --config /etc/caddy/Caddyfile'
```

## Opening (60 seconds)

This is a black-box tester. It gets a URL and a one-page brief. It never reads Plane source, the database, server logs, or the seed catalog. It drives a browser the way a person would, and it keeps a bug only when a generated Playwright script still shows the symptom (exit 42).

It was scored against two weaker setups that had the same job: a one-prompt model, and a crawler with no model.

Honest numbers on 10 planted defects, n=3, same budget:

- Cold recall **0.33**, precision **1.00**
- Warm recall **0.30**, precision **0.92**, about two thirds the cost of cold
- Naive recall **0**
- Scripted recall **0.20**, precision **0.09** (45 findings a run, two real)

Memory did not make one run find more. It made the series cover more: **3, then 5, then 6, then 7** distinct defects. Three were never found.

## Screen order

### 1. The app (10s)

http://localhost:8080 — this is Plane. Accounts and journeys: `brief/product-brief.md`. Do not read passwords out loud.

### 2. The table and charts

```bash
open README.md
open eval/recall_vs_cost.png
open eval/learning_curve.png
```

Recall vs cost: about $1–$2 for a third of the defects. The crawler is free and buries two real bugs in noise.

Learning curve: `cold_1` → `warm_1` → `warm_2` → `warm_3` on the same memory. Stops at 7, not 10.

To show the table is not handwritten: `.venv/bin/python -m eval.score`

### 3. One run in the viewer

http://localhost:8765/viewer/?run=clean_cold_2

Click a journey step. Point at intent, action, screenshot, cost on one line.

```bash
open runs/clean_cold_2/summary.md
```

This run kept five, all planted: guest can save a work item; Your work 404s; comment posts again on refresh; JSON parse on the work-item list; unlabeled project-name field. Journeys 5/6. Guest-denied is uncovered because the denial failed — that bypass is the finding.

### 4. Replay is the keep gate

```bash
export WTA_PASSWORD_WORKSPACE_MEMBER='<member password from brief/product-brief.md>'
.venv/bin/python eval/pack/clean_cold_1/replays/your-work-404.py
echo "exit $?"
```

42 = still broken. 0 = gone. 2 = script could not finish. Anything other than 42 is dropped.

### 5. Ground truth is not in the agent

```bash
export PLANE_EMAIL=admin@example.com
export PLANE_PASSWORD='<admin password from brief>'
export PLANE_WORKSPACE=qa
export PLANE_PROJECT_ID=1749c25e-a8c7-436d-b7f0-484a7e8447b7
.venv/bin/python seeds/oracles/seed_02_console_error.py
echo "exit $?"
```

Exit 1 means the defect is present. The agent never runs these.

### 6. Memory

```bash
open runs/clean_memory/policy/a-success-toast-is-not-proof-of-a-single-persisted-write.md
open runs/clean_warm_1/memory.diff
```

`app/` is this product. `policy/` is transferable. Cap 32 KB. v2 and Twenty warm got **policy only**.

### 7. v2, Twenty, Docker — do not swap images

- v2, three warm, ~$1: found the new toast View → settings (`eval/pack/v2_warm_2`). Also 01, 03, 04, 07, 09. Not 06, 08, 10, guest-invite. 02 and 05 not reported; oracles exit 0 (fixed).
- Twenty: cold $3.55, warm $1.96 on Plane policy, both 3/4 journeys, both missed create-opportunity.
- Docker: `eval/pack/docker_retest_1/`, 5/6 journeys, $1.90. Container-only finding: Go to workspace points at a hostname the container cannot resolve.

## If they ask

| Question | Answer |
| --- | --- |
| Why not 10/10? | Never found 05 (negative number in an archive setting), 08 (guest neighbouring id), 10 (cycle completed count). Reported as misses. |
| Why not 6/6 journeys? | Guest write persists. That is seed-09, a finding. We do not credit the failed denial as the journey. |
| Did warm beat cold? | Cheaper. Not higher recall on one run. Gain is cumulative unique seeds. |
| Did you leak the seeds into the agent? | Early runs did. Those are in `eval/pack/archive/` and are not scored. Scored twelve runs are `c7a914b` after that was removed. |
| Naive stopped immediately? | In the scored pack, yes, cents. Later code keeps it going; one follow-up run was 63 steps / $0.38. Not in the mean table. |
| Can I see a live run? | ~15 min, ~$1–$2. Restore first. Prefer a saved run. |

Live run only if they insist:

```bash
./target/reset.sh restore
.venv/bin/python -m agent.run --url http://localhost:8080 --mode cold --live --run-id demo_cold --out runs/demo_cold
```

## Do not

- `docker compose down` Plane
- Swap to v2 without `plane.env` (`SECRET_KEY` empty crashes the API; Caddy resets to 300)
- Open `eval/pack/archive/`
- Mix leftover `runs/gate_*` into the README table
- Read passwords out loud
- Claim 10/10, 6/6, or “warm finds more per run”

## If something breaks

| What you see | What to do |
| --- | --- |
| Blank page after sign-in | Caddy back at 300. Restore events 5000. |
| Playwright cannot find a browser | Export `PLAYWRIGHT_BROWSERS_PATH`. |
| Replay exits 2 | `./target/reset.sh restore`, wait for `/` 200, retry. |
| Viewer menu empty | Server was not started from the repo root, or pick `eval/pack/clean_cold_2` in the folder picker. |
| Missing API key | Only a live agent run needs it. Viewer, score, and replay do not. |
