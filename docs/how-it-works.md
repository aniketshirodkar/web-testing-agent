# How this system works

This is a tester that uses a browser the way a person would. It does not read Plane's source, database, or server logs. It gets a URL, a one-page brief, and what it can see on the page. `seeds/` is dockerignored and is not given to the agent.

The assignment asked for a way to browse a run and look at screenshots. That is `viewer/index.html`, a static page. It is not a product UI with accounts and dashboards. Open it, choose a run folder, and click through steps.

## The pieces

There are two private GitHub repos and one runtime folder that is not in git.

| Piece | Where | Job |
| --- | --- | --- |
| Plane | `~/plane` | The app under test (Target A snapshot). |
| This repo | `~/web-testing-agent` | The tester, baselines, eval, and viewer. |
| Runtime | `~/plane-selfhost` | Docker, env files, database snapshot. Stay out of git. |

You talk to the tester. The tester talks to Chromium. Chromium talks to Plane at http://localhost:8080. Default live web/api images are `plane-frontend:defects-target-a` and `plane-backend:defects-target-a` (v1).

## One run, in order

```text
brief + memory  →  model  →  one browser action  →  screenshot + JSONL line
                      ↑                                      |
                      +-------------- next step -------------+
                                      |
                                      v
              replay gate → findings.json + summary.md + memory notes
```

1. You start a run (`python -m agent.run --mode warm --live`).
2. It opens Chromium as the member.
3. It walks six phases: plan, explore, journey, adversarial, review, report.
4. In each phase the model returns **one** JSON action: click, type, navigate, switch role, and so on.
5. The browser does that action. It finds buttons by the names a person sees (`Continue`, `Email`), including snapshot lines like `button "Continue"`.
6. It writes one line to `trace.jsonl` and a PNG under `shots/`.
7. When the phases finish, or money or time run out, it tries to replay each proposed bug. A finding is kept only if that replay shows the same symptom.
8. It writes `summary.md`, `findings.json`, `proposed-findings.json`, and a copy of memory.

Action steps use `grok-4.3`. Review uses `grok-4.6`. The closing report uses `grok-4.7`. The cap is **$4** and **40 minutes**.

## What a run folder contains

After a run, look in `runs/<run_id>/`:

| File | What it is |
| --- | --- |
| `trace.jsonl` | One JSON object per step. Why it acted, what it clicked, what the page showed, what the model cost. |
| `shots/001.png` | Screenshot for that step. |
| `summary.md` | One page for a QA lead: coverage, cost, what to test next. |
| `findings.json` | Bugs that survived replay. |
| `proposed-findings.json` | Everything review suggested, including ones replay dropped. |
| `replay-results.json` | `reproduced`, `absent`, or `inconclusive` for each proposal. |
| `memory/` and `memory.diff` | Notes this run added. |

Passwords in traces are replaced with `${WTA_PASSWORD_...}` when the brief is redacted. `eval/pack/` is the redacted copy of those artifacts.

## From your desk: start a run, then look at it

There is no Start button in the viewer. You start a run in the terminal. You look at it in the browser.

**1. Plane is already running** at http://localhost:8080.

**2. Restore a clean database** before a scored run:

```bash
cd ~/web-testing-agent
./target/reset.sh restore
```

**3. Start the tester** (needs `XAI_API_KEY` in the environment):

```bash
source ~/.config/xai.env
.venv/bin/python -m agent.run --mode warm --url http://localhost:8080 --live --run-id my_run --out runs/my_run
```

Docker, from the repo root (`docker_warm_1` already completed this path):

```bash
docker build -t web-testing-agent .
docker run --rm -e XAI_API_KEY --shm-size=1g \
  -v "$PWD/runs:/app/runs" -v "$PWD/memory:/app/memory" \
  web-testing-agent \
  python -m agent.run --url http://host.docker.internal:8080 --mode warm --live
```

It prints `run_id`, `stop_reason`, and paths when it finishes. While it runs, Chromium is headless; you will not see a window.

**4. Open the viewer** at http://localhost:8765/viewer/?run=live_warm_7  
(from the repo: `python3 -m http.server 8765`). Choose the run name in **Saved run**, or open that link. Click a step on the left. The screenshot is on the right.

**5. Also read** `runs/my_run/summary.md` for the QA-lead page and `findings.json` for bugs that survived replay.

## How to look at a run (the UI)

The assignment asked for a static HTML page. That is the viewer.

1. Open `viewer/index.html` in a browser. You can double-click it, or from the repo: `python3 -m http.server 8765` and go to http://localhost:8765/viewer/.
2. Under **Run folder with screenshots**, choose a folder such as `runs/live_warm_7` (the folder that holds `trace.jsonl` and `shots/`).
3. Click a step on the left. The right side shows intent, action, URL, console, network, accessibility text, and the screenshot.

If you only pick the JSONL file, you still get the steps and cost. Screenshots need the whole folder because the PNG bytes are not inside the JSONL.

There is also `viewer/sample.jsonl` if you want to try the page without a live run.

## Modes

| Command | What it does |
| --- | --- |
| `--mode warm` | Uses the product brief and saved Markdown notes. |
| `--mode cold` | Uses the brief. Starts with empty notes. Cold vs warm is agent memory, not app load. |
| `--mode naive` | One sentence: "test this app and report bugs". No brief, no memory. Test accounts are still supplied. Same browser and budget. |
| `python -m agent.smoke` | No model. Scripted member sign-in. Cheap check that Plane and Playwright work. |
| `python -m baselines.scripted.crawl --browser` | No model. Crawler checks. |
| `--target twenty --brief targets/twenty/product-brief.md` | Same agent, Twenty CRM at http://localhost:3000. Do not compose-down Plane. |

## How it decides a journey counted

It does not trust the model's "I signed in" sentence. It watches same-origin API traffic:

- **Sign in** requires a successful visit under `/qa/` for every role in the brief. The observed account email identifies the role.
- **Create a project** — `POST /projects/` returned 201, then that project showed up in a list or URL.
- **Create and update a work item** — create plus a later PATCH that stuck.
- **Comment** — a comment POST.
- **Cycle** — a cycle-issues POST that added an item.
- **Guest denied** — guest got 403 on an edit.

A guest PATCH that persists is **seed-09**, the finding. Live runs leave **Guest is denied a change** uncovered on purpose. Do not credit that cell from a successful guest write.

## Memory

Two Markdown folders, 32 KB each:

- `app/` — facts about this product.
- `policy/` — tactics that could transfer to another app.

Warm runs read them. The loop also writes notes at the end. `memory/` at the repo root is gitignored.

## What this is not

It is not a hosted QA product with users, billing, or a live dashboard. The "UI" in the assignment is the trace viewer. Scoring still needs a person to triage findings. `python -m eval.matrix --execute` returns `NOT_RUN` by design; score recorded runs. `eval/results.md` on git is fixture data from `eval/fixtures/sample_runs.json`. Live numbers are in `eval/live_results.md`.
