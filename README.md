# Web testing agent

A black-box tester: it drives a web app like a person, keeps only defects it can reproduce, and gets cheaper on later runs from notes it wrote. This repo is the tester, not the app.

It gets a URL and a one-page brief. It never sees source, `seeds/`, or server logs. Spec mapping: [docs/trial.md](docs/trial.md).

## Results

Target A v1, commit `c7a914b`, three runs per config. Mean (min–max). Recall is planted seeds matched of 10; unattempted seeds still count as misses.

| metric | cold | warm | naive | scripted |
| --- | --- | --- | --- | --- |
| recall | 0.33 (0.20–0.50) | 0.30 (0.20–0.40) | 0.00 (0.00–0.00) | 0.20 (0.20–0.20) |
| precision | 1.00 (1.00–1.00) | 0.92 (0.75–1.00) | n/a | 0.04 (0.04–0.04) |
| replay rate | 1.00 (1.00–1.00) | 1.00 (1.00–1.00) | n/a | 0.00 (0.00–0.00) |
| journey coverage | 0.61 (0.17–0.83) | 0.44 (0.17–0.83) | n/a | 0.17 (0.17–0.17) |
| cost/run ($) | 1.50 (0.72–2.11) | 0.99 (0.85–1.16) | 0.02 (0.01–0.03) | 0.00 (0.00–0.00) |
| cost/valid ($) | 0.47 (0.34–0.70) | 0.37 (0.21–0.58) | n/a | 0.00 (0.00–0.00) |
| seconds | 844 (579–1006) | 693 (599–839) | 124 (42–245) | 144 (142–146) |

Naive kept nothing, so precision, replay, and cost/valid are n/a (0/0). Journey coverage is n/a because naive has no brief. The naive protocol still receives test accounts. The crawler reported 45 findings a run, two distinct valid defects (4.4% precision), and no replays.

`runs/gate_naive_1` (later, n=1) pushed naive past login: 63 steps, $0.38, two minors, still 0 seeds. Not in the mean.

![Seeded recall against cost per run](eval/recall_vs_cost.png)

Every kept agent finding has a replay, and cold precision is 1.00. Warm runs used about two thirds of the model spend of cold runs. The crawler finished in about 2.4 minutes with zero model spend.

Recall stays near a third. Seeds 05 (negative number in an archive setting), 08 (guest editing a neighbouring id), and 10 (cycle completed count) were never found. Warm did not beat cold per run. Journey coverage swings from one to five of six. One warm run kept a row-click false positive.

The `cold_1` → `warm_1`–`warm_3` chain reached 3, 5, 6, and 7 distinct seeds cumulatively. Individual runs found 3, 4, 3, and 2 seeds. The chain measures what repeated runs uncovered. Estimating the effect of memory on recall would require a matched cold sequence.

![Per-run and cumulative seed discovery across the learning chain](eval/learning_curve.png)

After installing the Python requirements, run `python -m eval.score` to rebuild the table and charts from the committed traces and triage. Scoring uses local files and makes zero browser or model calls.

Every number here has a redacted run in `eval/pack/` (trace, findings, summary, replays, screenshots, memory before/after). Index: `eval/pack/README.md`. Earlier runs: `eval/pack/archive/`.

## Architecture

Six phases: plan, explore, journey, adversarial, review, report. `grok-4.3` acts, `grok-4.6` reviews, `grok-4.7` writes the summary. Budget: $4, 40 minutes, 200 steps. Early stop still writes a summary.

The browser gives a bounded accessibility snapshot; controls resolve by accessible name. Actions: click, double click, type, select, navigate, back, refresh, new tab, switch tab, switch role, wait.

Each run writes one JSONL trace (action, observation, model call, cost, outcome). `viewer/index.html` shows each step next to its screenshot. Walkthrough: `docs/how-it-works.md`.

A finding is kept only if a generated Playwright script reproduces it: exit 42 present, 0 absent, 2 setup failed. Anything else is dropped.

Memory is two Markdown layers, capped at 32 KB: `app` (this product) and `policy` (general lessons). Cold starts empty. Warm reads and writes the shared store. The run folder keeps both copies so the diff is visible.

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
```

Live runs assume the seeded Plane v1.5.1 stack is available at http://localhost:8080. The custom images `plane-frontend:defects-target-a` and `plane-backend:defects-target-a` and the clean database snapshot are provisioned separately from this checkout. Restore before a scored run using the provisioned stack:

```bash
./target/reset.sh restore
```

Accounts and journeys: `brief/product-brief.md`. Raise Caddy to 5000 requests/minute or the app blanks after sign-in (`target/README.md`).

```bash
.venv/bin/python -m unittest discover -s . -p 'test_*.py'
```

## One-command run

```bash
export XAI_API_KEY=...
python -m agent.run --mode warm --url http://localhost:8080 --live
```

`warm` loads shared memory and `cold` starts empty. `naive` gets a one-sentence task and the test accounts, using the same main model and browser. It runs without the product brief or retained memory. `--phases explore,review` runs part of the loop.

```bash
docker build -t web-testing-agent .
docker run --rm \
  -e XAI_API_KEY \
  -e WTA_GIT_COMMIT=$(git rev-parse HEAD) \
  --shm-size=1g \
  -v "$PWD/runs:/app/runs" \
  -v "$PWD/memory:/app/memory" \
  web-testing-agent \
  python -m agent.run --url http://host.docker.internal:8080 --mode warm --live
```

The image has no `.git`, so pass `WTA_GIT_COMMIT`. `seeds/` is excluded by `.dockerignore`.

One docker warm run on v1, policy only: 1307s, $1.90, 5 of 6 journeys, 5 kept. Three planted (02, 06, 07), the same row-click false positive, and a container DNS miss on "Go to workspace" that recovered via `host.docker.internal`.

`python -m agent.smoke` signs in as the member with no model. Fastest reachability check.

## Target A v2

UI moved, 02 and 05 fixed, toast View and guest invite added. Three warm runs from v1 policy notes only. Recall is of the 10 defects still present.

| metric | v2 warm | v1 warm |
| --- | --- | --- |
| recall | 0.30 (0.10–0.50) | 0.30 (0.20–0.40) |
| precision | 0.92 (0.75–1.00) | 0.92 (0.75–1.00) |
| replay rate | 1.00 (1.00–1.00) | 1.00 (1.00–1.00) |
| journey coverage | 0.44 (0.17–0.83) | 0.44 (0.17–0.83) |
| cost/run ($) | 1.14 (0.97–1.23) | 0.99 (0.85–1.16) |
| cost/valid ($) | 0.57 (0.24–1.23) | 0.37 (0.21–0.58) |
| seconds | 749 (744–756) | 693 (599–839) |

Where it wins: two of three found the new toast View → settings. None reported the two fixed defects.

Where it loses: still missed 08, 10, and guest invite. Unique seeds 01, 03, 04, 07, 09, 11 (6 of 10 across runs). Same per-run recall as v1 warm. `v2_warm_1` kept the row-click false positive.

| run | journeys | planted |
| --- | --- | --- |
| [v2_warm_1](eval/pack/v2_warm_1/summary.md) | 2 of 6 | 01, 04, 09 |
| [v2_warm_2](eval/pack/v2_warm_2/summary.md) | 1 of 6 | 11 |
| [v2_warm_3](eval/pack/v2_warm_3/summary.md) | 5 of 6 | 01, 03, 07, 09, 11 |

## Twenty

Second app, no planted defects. Own compose at http://localhost:3000, so Plane stays up.

```bash
python -m agent.run --target twenty --url http://localhost:3000 --mode cold --live
```

Journeys in `targets/twenty/product-brief.md`: sign in, create a company, create a person, create an opportunity.

| metric | cold | warm (Plane policy) |
| --- | --- | --- |
| journeys | 3 of 4 | 3 of 4 |
| kept | 0 | 0 |
| cost ($) | 3.55 | 1.96 |
| seconds | 1057 | 574 |

Both missed the opportunity journey. In this pair, the transferred Plane policy reached the same journey coverage at $1.59 less model spend. Cold left 42 linked pages unopened and warm left 49.

## Browse a run

```bash
python3 -m http.server 8765
```

http://localhost:8765/viewer/ then pick a `runs/<run_id>` folder. Details: `viewer/README.md`.

## Design decisions

- JSONL traces so a person can read one step; the viewer needs no server.
- Require a replay for retained agent findings. Manual triage still decides whether the reproduced behavior is a defect.
- Markdown memory, split `app` / `policy`, so a later app can keep general lessons and drop product notes.
- Phase gates require kinds of testing (pages, roles, refresh, double click, invalid value, negative number, neighbouring id, list reopen) without naming defects.
- Agent and app are separate repos. Defects live on Plane's `defects/target-a` branch.

## Known limits

- Scored recall is about a third. Seeds 05, 08, and 10 were never kept. No scored run covered all six journeys. Guest write persisting is a finding, not journey credit.
- Warm averaged 30% recall at $0.99, and cold averaged 33% at $1.50. The warm chain reached seven distinct seeds across four runs.
- Historical v1 run metadata lacks a discovery denominator for page coverage. Summaries list linked pages that were left unopened.
- Journey coverage reads Plane API traffic. Twenty has its own measurement.
- Review now proposes slow pages, missing security headers, and layout/copy. Those proposers did not produce the scored table. A later warm run and a later naive run each kept missing security headers.
- Pack naive stopped in cents. Later code blocks early `none` until a step floor; `runs/gate_naive_1` is 63 steps, $0.38, two findings. Do not mix leftover `gate_*` into the mean.
