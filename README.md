# Web testing agent

## What this repo is

Autonomous black-box tester for the work trial. This repo holds the agent, the baselines, and the evaluation harness. It does not hold the app under test. The agent receives a URL and the one-page product brief only — not `seeds/`, Plane source, or server logs.

### Two repos

| Repo | What it is |
| --- | --- |
| [aniketshirodkar/plane](https://github.com/aniketshirodkar/plane) | Private snapshot of Plane v1.5.1. The target app (Target A). |
| this repo | The tester. It may only receive a URL and a one-page product brief. |

Plane's running data and `plane.env` live in `~/plane-selfhost` and stay out of both git repos. That folder is runtime, not git. Account passwords stay in `brief/product-brief.md`. `memory/` and `runs/` are gitignored. `eval/pack/` is the redacted deliverable 3.

### Layout

```
agent/                 loop, browser, findings, memory, JSONL trace, smoke.py
  browser/             Playwright session
  findings/            replay gate
  loop/                phases and runner
  memory/              Markdown store (code only; notes are not kept here)
  trace/               step model, budget, cost
  smoke.py             no-model sign-in check
baselines/
  naive/               one-prompt runner
  scripted/            no-model crawler and HTML fixtures
eval/                  metric definitions, harness, fixture charts, results.md
  pack/                redacted traces for deliverable 3
  live_results.md      live Plane numbers
  results.md           fixture table from eval/fixtures/sample_runs.json
brief/                 product-brief.md, the only product page the agent may read
seeds/                 catalog.yaml and oracle scripts (not for the agent; dockerignored)
schema/                step.schema.json
viewer/                index.html trace browser and sample.jsonl
target/                reset.sh and notes for the running Plane
targets/twenty/        Twenty CRM transfer target
docs/                  how-it-works.md walkthrough
Dockerfile             one-command image
CONTRACT.md            shared build contract
requirements.txt
```

Tests sit next to the code as `test_*.py`, except `agent/memory/tests/`.

## Architecture

The agent is a black-box loop. It does not read the app source. Phases, in order: plan, explore, journey, adversarial, review, report.

Each run writes one JSONL trace, one JSON object per line. Screenshots are files the trace points at. `docs/how-it-works.md` is the plain-language walkthrough. `viewer/index.html` is the run UI the assignment asked for: a static page that loads a run folder and shows each step's screenshot.

The browser sends bounded accessibility snapshots to the model and resolves controls by accessible name.

Memory is two Markdown layers, `app` and `policy`, 32 KB each. Cold runs use a fresh run-local store. Warm runs load the shared store. The run folder holds before and after copies in `memory-start/` and `memory/`.

Each run writes complete reports to `findings.json` and candidate verdicts to `replay-results.json`. Replays start a fresh browser session and return 42 on the recorded symptom, 0 on absence, and 2 on setup failure. The gate also classifies crashes and timeouts as inconclusive.

The budget is $4 and 40 minutes. If a run stops early, it still writes a partial summary.

Baselines are the one-prompt naive runner and a no-model crawler.

The eval harness scores recall, precision, replay rate, journey coverage, page coverage, cost, and wall-clock. Fixture charts from `eval/fixtures/sample_runs.json` live next to `eval/results.md`. Live Plane numbers and charts are `eval/live_results.md`, `eval/live_coverage_vs_cost.png`, and `eval/live_learning_curve.png`.

## Setup

Setup assumes a separately running Plane instance at http://localhost:8080. Default live web and api images are `plane-frontend:defects-target-a` and `plane-backend:defects-target-a` (v1). Worker and beat-worker stay on the official v1.5.1 backend image.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
```

Restore the database before a scored run:

```bash
./target/reset.sh restore
```

Journeys and accounts are in `brief/product-brief.md`.

## One-command run

Set `XAI_API_KEY` in the runtime environment and choose a mode: `warm`, `cold`, or `naive`.

```bash
python -m agent.run --mode warm --url http://localhost:8080 --live
```

`warm` loads memory. `cold` loads empty memory (cold vs warm is agent memory, not app load). `naive` is the one-prompt baseline: no brief, no passwords, no memory.

Docker, from the repo root:

```bash
docker build -t web-testing-agent .
docker run --rm \
  -e XAI_API_KEY \
  --shm-size=1g \
  -v "$PWD/runs:/app/runs" \
  -v "$PWD/memory:/app/memory" \
  web-testing-agent \
  python -m agent.run --url http://host.docker.internal:8080 --mode warm --live
```

The image build does not need `XAI_API_KEY`. Pass the key at run time. `seeds/` is dockerignored and is not copied into the image. `docker_warm_1` already completed this path.

`python -m agent.smoke` remains the no-model sign-in check. It signs in as the member, writes `runs/smoke/trace.jsonl` and `runs/smoke/summary.md`, and does not call a model.

Models: `grok-4.3` chooses actions, `grok-4.6` reviews, `grok-4.7` writes the closing report.

## Browse a run

The assignment asked for a way to browse a run and view screenshots. A static HTML page is enough. That page is `viewer/index.html`.

```bash
python3 -m http.server 8765
```

Open http://localhost:8765/viewer/. Under **Run folder with screenshots**, choose `runs/<run_id>` (the folder that contains `trace.jsonl` and `shots/`). Click a step to see intent, action, cost, console, and the PNG. Details are in `viewer/README.md`.

```bash
.venv/bin/python -m agent.smoke
.venv/bin/python -m unittest discover -s . -p 'test_*.py'
```

## Target A v2 and Twenty

Default live stack is v1 `defects-target-a` after the v2 warm n=3 (`warm_v2_n1`–`n3`). v2 images exist and can be swapped. An earlier `warm_v2` pilot (Cycles nav reads Sprints; two project-ID collision findings) is extra n=1. Catalog flags for v2 extras stay `not_deployed`.

Twenty CRM is a second target at http://localhost:3000. Do not `docker compose down` Plane.

```bash
python -m agent.run --target twenty --brief targets/twenty/product-brief.md --url http://localhost:3000 --mode cold --live
```

`twenty_policy_3` (policy memory from Plane `live_warm_7`, empty `app/`) completed with **3/4 journeys**: Sign in, Create a company, Create a person and link it. Create an opportunity fired GraphQL `createOpportunity` but was not credited (row had no `companyId`). Earlier `twenty_cold_2` / `twenty_policy_2` signed in with 0 credit before capture was fixed.

## Design decisions

- Traces are JSONL, one file per run, so a person can read a step and the viewer can load it without a server.
- Plane v1.5.1 is Target A. The tester is a separate repo from the app. The agent is not given the app source.
- `grok-4.3` chooses actions. `grok-4.6` reviews the run. `grok-4.7` writes the closing report.
- Replays use recorded browser actions and a symptom observed in the trace. The runner generates the Python script from those data.
- Memory is Markdown, not a database, so a person can diff it.
- Defects live on the Plane branch `defects/target-a`. That branch is not visible to the agent.
- Guest write persist is **seed-09**, a finding. The coverage cell **Guest is denied a change** stays uncovered on purpose. seed-12 (guest cannot create) is a decoy.

## Known limits

- Seeded recall is not a clean 10/10. Demonstrated kept and replayed: seed-01, 02, 03, 07, 09 (`hunt_v1` plus warm runs). Remaining unkept / unattempted: seed-04, 05, 06, 08, 10. seed-12 is a decoy.
- Spec-named `eval/recall_vs_cost.png` and `eval/learning_curve.png` stay fixtures from `eval/fixtures/sample_runs.json`. Live spec-axis plots are `eval/live_recall_vs_cost.png` and `eval/live_recall_learning_curve.png` (matched/10; unattempted seeds stay 0). Journey coverage and kept-count live charts remain.
- Target A v2 warm n=3 is `warm_v2_n1`–`n3` (not folded into the v1 warm mean). seed-02 was not kept on v2 (fixed). `warm_v2` remains an extra n=1 pilot.
- Twenty `twenty_policy_3` credited 3/4 journeys. Opportunity association still does not count.
- Scored scripted cells are logged-in `scripted_logged_in_r1`–`r3` (seed-02 at $0, precision 0.077). Logged-out `scripted_r1`–`r3` are extras (401s are not bugs).
- `python -m eval.matrix --execute` returns `NOT_RUN` by design. The scoring path accepts recorded, triaged runs.
- The 3×4 matrix is on disk with documented exclusions. Warm n=3: `live_warm_7`, `warm_complete_1`, `warm_complete_3`. Naive n=3 kept 0. See `eval/live_results.md`.
- Coverage uses authenticated, same-origin Plane traffic. Unobserved postconditions receive no credit.
- The scripted crawler folder mode does not execute JavaScript. Browser mode is the live check.
- The web container allows 5000 static requests per minute so a fresh browser can sign in. Recreating `plane-app-web-1` from the official image restores 300. `target/README.md` has the command.
