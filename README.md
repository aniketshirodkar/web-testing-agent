# Web testing agent

## What this repo is

Autonomous black-box tester for the work trial. This repo holds the agent, the baselines, and the evaluation harness. It does not hold the app under test. The agent may only receive a URL and the one-page product brief.

### Two repos

| Repo | What it is |
| --- | --- |
| [aniketshirodkar/plane](https://github.com/aniketshirodkar/plane) | Private snapshot of Plane v1.5.1. The target app (Target A). |
| this repo | The tester. It may only receive a URL and a one-page product brief. |

Plane's running data and `plane.env` live in `~/plane-selfhost` and stay out of both git repos. That file contains generated secrets. Account passwords stay in `brief/product-brief.md`.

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
brief/                 product-brief.md, the only product page the agent may read
seeds/                 catalog.yaml and oracle scripts (not for the agent)
schema/                step.schema.json
viewer/                index.html trace browser and sample.jsonl
target/                reset.sh and notes for the running Plane
CONTRACT.md            shared build contract
requirements.txt
```

Tests sit next to the code as `test_*.py`, except `agent/memory/tests/`. `runs/` is gitignored.

## Architecture

The agent is a black-box loop. It does not read the app source. Phases, in order: plan, explore, journey, adversarial, review, report.

Each run writes one JSONL trace, one JSON object per line. Screenshots are files the trace points at. `docs/how-it-works.md` is the plain-language walkthrough. `viewer/index.html` is the run UI the assignment asked for: a static page that loads a run folder and shows each step's screenshot.

The browser sends bounded accessibility snapshots to the model and resolves controls by accessible name.

Memory is two Markdown layers, `app` and `policy`, 32 KB each. Cold runs use a fresh run-local store. Warm runs load the shared store. The run folder holds before and after copies in `memory-start/` and `memory/`.

Each run writes complete reports to `findings.json` and candidate verdicts to `replay-results.json`. Replays start a fresh browser session and return 42 on the recorded symptom, 0 on absence, and 2 on setup failure. The gate also classifies crashes and timeouts as inconclusive.

The budget is $4 and 40 minutes. If a run stops early, it still writes a partial summary.

Baselines are the one-prompt naive runner and a no-model crawler.

The eval harness scores recall, precision, replay rate, journey coverage, page coverage, cost, and wall-clock. It writes recall-vs-cost and learning-curve charts.

## Setup

Setup assumes a separately running Plane instance at http://localhost:8080.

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

Set `XAI_API_KEY` in the runtime environment and choose a mode.

```bash
python -m agent.run --mode warm --url http://localhost:8080 --live
```

`warm` loads memory. `cold` loads empty memory. `naive` is the one-prompt baseline.

Docker, from the repo root:

```bash
docker build -t web-testing-agent .
docker run --rm -e XAI_API_KEY -v "$PWD/runs:/app/runs" -v "$PWD/memory:/app/memory" web-testing-agent python -m agent.run --url http://host.docker.internal:8080 --mode warm --live
```

The image build does not need `XAI_API_KEY`. `seeds/` is not copied into the image.

`python -m agent.smoke` remains the no-model sign-in check. It signs in as the member, writes `runs/smoke/trace.jsonl` and `runs/smoke/summary.md`, and does not call a model.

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

## Design decisions

- Traces are JSONL, one file per run, so a person can read a step and the viewer can load it without a server.
- Plane v1.5.1 is Target A.
- The tester is a separate repo from the app. The agent is not given the app source.
- `grok-4.3` chooses actions. `grok-4.6` reviews the run. `grok-4.7` writes the closing report.
- Replays use recorded browser actions and a symptom observed in the trace. The runner generates the Python script from those data.
- Memory is Markdown, not a database, so a person can diff it.
- Defects live on the Plane branch `defects/target-a`. That branch is not visible to the agent.

## Known limits

- `python -m eval.matrix --execute` returns `NOT_RUN` and exit 2. The scoring path accepts recorded, triaged runs.
- `eval/results.md` on main is fixture output until a real matrix replaces it. The recall-vs-cost and learning-curve files next to it come from that fixture. No scored 12-run matrix has been made.
- The running web and api containers are `plane-frontend:defects-target-a` and `plane-backend:defects-target-a`. Target A v2 is source on `defects/target-a-v2` and is not the running app. Worker and beat-worker are still the official v1.5.1 backend image.
- Coverage uses authenticated, same-origin Plane traffic. Unobserved postconditions receive no credit.
- The scripted crawler folder mode does not execute JavaScript. Browser mode is the live check. This tree's URL path fetches static HTML with urllib and is not that browser mode.
- Target A v2 and a second app are not scored yet.
- The web container allows 5000 static requests per minute so a fresh browser can sign in. Recreating `plane-app-web-1` from the official image restores 300. `target/README.md` has the command.
