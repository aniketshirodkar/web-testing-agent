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
agent/        loop, budget, memory
baselines/    naive one-prompt agent, and the no-model crawler
eval/         harness, metric definitions, charts
brief/        the one-page product brief the agent is allowed to read
viewer/       static HTML trace browser
```

Runs, screenshots, and memory snapshots are written under `runs/` when a run happens. `runs/` is gitignored until an evaluation run is ready to keep.
