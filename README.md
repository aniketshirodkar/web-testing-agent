# Web testing agent

Autonomous black-box tester for the work trial. This repo holds the agent, the baselines, and the evaluation harness. It does not hold the app under test.

## Two repos

| Repo | What it is |
| --- | --- |
| [aniketshirodkar/plane](https://github.com/aniketshirodkar/plane) | Private snapshot of Plane v1.5.1. The target app. |
| this repo | The tester. It may only receive a URL and a one-page product brief. |

Plane's running data and `plane.env` live in `~/plane-selfhost` and stay out of both git repos. That file contains generated secrets.

The running app is the upstream v1.5.1 Docker images, the same release as the snapshot. Later defect seeding means building images from the Plane repo. Until then the agent treats the app as a black box.

## Traces

Every run writes JSONL, one JSON object per line, one file per run. A step has `run_id`, `step`, `ts`, `phase`, `intent`, `action`, `observation`, `model_call`, `budget_remaining_usd`, `outcome`, and `finding_ids`. Screenshots are files the observation points at. A static HTML page reads the JSONL.

## Layout

```
agent/        browser, loop, findings, memory, JSONL trace
baselines/    one-prompt agent, and the no-model crawler
eval/         metric definitions, harness, sample charts
brief/        the one-page product brief the agent is allowed to read
seeds/        planted defects and oracle scripts (not for the agent to read)
viewer/       static HTML trace browser
target/       snapshot and restore for the running Plane
```

Runs and screenshots go under `runs/`, which is gitignored.

## Use it

Plane must already be running at http://localhost:8080. Accounts and journeys are in `brief/product-brief.md`. Restore the database from `target/README.md` before a scored run. That page also has the static-file rate limit the fresh browser needs.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
.venv/bin/python -m unittest discover -s . -p 'test_*.py'
.venv/bin/python -m agent.smoke
```

`agent.smoke` signs in as the member, writes `runs/smoke/trace.jsonl` and `runs/smoke/summary.md`, and does not call a model. Open `viewer/index.html` in a browser and load that JSONL file.

A model run needs `XAI_API_KEY`. Action choice uses `grok-4.3`. Review uses `grok-4.7`. The cap is $4 and 40 minutes. There is no scored model run until that key is set. The defect patches on `defects/target-a` in the Plane repo are not in the running app.
