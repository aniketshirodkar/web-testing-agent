# Web testing agent

A black-box agent that tests a web app the way a person would, keeps only the defects it can reproduce, and gets cheaper on later runs by reading notes it wrote itself. This repo is the tester. It does not contain the app under test.

The agent is given a URL and a one-page product brief. It never sees the app's source, the planted-defect catalog in `seeds/`, or the server logs. The work-trial spec mapped onto this repo is [docs/trial.md](docs/trial.md).

## Results

Clean Target A v1 runs, all from commit `c7a914b`, three runs per configuration. Mean, with the min and max in parentheses. Recall is planted seeds matched out of the 10 deployed in v1. A seed no run attempted still counts as unmatched.

| metric | cold | warm | naive | scripted |
| --- | --- | --- | --- | --- |
| recall | 0.33 (0.20–0.50) | 0.30 (0.20–0.40) | 0.00 (0.00–0.00) | 0.20 (0.20–0.20) |
| precision | 1.00 (1.00–1.00) | 0.92 (0.75–1.00) | n/a | 0.09 (0.09–0.09) |
| replay rate | 1.00 (1.00–1.00) | 1.00 (1.00–1.00) | n/a | 0.00 (0.00–0.00) |
| journey coverage | 0.61 (0.17–0.83) | 0.44 (0.17–0.83) | n/a | 0.17 (0.17–0.17) |
| cost/run ($) | 1.50 (0.72–2.11) | 0.99 (0.85–1.16) | 0.02 (0.01–0.03) | 0.00 (0.00–0.00) |
| cost/valid ($) | 0.47 (0.34–0.70) | 0.37 (0.21–0.58) | n/a | 0.00 (0.00–0.00) |
| seconds | 844 (579–1006) | 693 (599–839) | 124 (42–245) | 144 (142–146) |

Naive and scripted report nothing worth replaying, so precision, replay rate, and cost per valid finding are not applicable for the naive runs. The scripted crawler reports 45 findings a run and two of them are real, which is why its precision is 0.09.

![Seeded recall against cost per run](eval/recall_vs_cost.png)

Where it wins: every finding the agent kept was reproduced by a generated replay script, and on the cold runs every one of them was a planted defect. The warm runs cost about two thirds of the cold runs. The scripted crawler is free but buries its two real findings under repeated console noise.

Where it loses: recall stays near a third. Seeds 05 (a negative number accepted in an archive setting), 08 (a guest reaching someone else's record by editing an id), and 10 (a cycle's completed count) were never found. The warm runs did not recall more than the cold runs per run. Journey coverage swings from one journey to five of six, and one warm run kept a false positive about a row click.

The learning chain is `cold_1`, then `warm_1` to `warm_3` continuing on the memory `cold_1` wrote. Unique seeds found grew 3, 5, 6, 7. That is memory adding coverage across runs, not any single run getting better.

![Cumulative unique seeds across the learning chain](eval/learning_curve.png)

`python -m eval.score` recomputes the table and both charts from `eval/pack/triage.json`.

Every run behind a number in this file is in `eval/pack/`, redacted: the trace, the findings, the summary, the replay scripts, the screenshots, and the memory before and after the run. `eval/pack/README.md` is the index. `eval/pack/archive/` holds earlier runs that are not part of these numbers.

## Architecture

The loop runs six phases in order: plan, explore, journey, adversarial, review, report. `grok-4.3` chooses browser actions, `grok-4.6` reviews the trace for defects, and `grok-4.7` writes the closing summary. The budget is $4, 40 minutes, and 200 steps. A run that stops early still writes its summary.

The browser hands the model a bounded accessibility snapshot and resolves controls by their accessible name. Actions are click, double click, type, select, navigate, back, refresh, new tab, switch tab, switch role, and wait.

Each run writes one JSONL trace, one step per line, with the action, the observation, the model call and its cost, and the outcome. `viewer/index.html` loads a run folder and shows each step next to its screenshot. `docs/how-it-works.md` walks through a run in plain language.

A finding is kept only when a generated Playwright script reproduces it. The script exits 42 when the symptom is present, 0 when it is absent, and 2 when setup fails. Anything else is dropped, so the report contains only defects a person can replay.

Memory is two Markdown layers, `app` for things noticed about this product and `policy` for general testing lessons, capped at 32 KB. A cold run starts from an empty store. A warm run reads the shared store and writes back to it. The run folder keeps both copies, so the diff shows what the run learned.

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
```

The target is a Plane v1.5.1 instance already running at http://localhost:8080. The default images are `plane-frontend:defects-target-a` and `plane-backend:defects-target-a`. Restore the database before a scored run:

```bash
./target/reset.sh restore
```

Accounts, journeys, and the workspace are in `brief/product-brief.md`. `target/README.md` covers the Caddy rate limit, which has to be raised to 5000 requests a minute or the app blanks itself after sign-in.

## One-command run

```bash
export XAI_API_KEY=...
python -m agent.run --mode warm --url http://localhost:8080 --live
```

`warm` loads the shared memory, `cold` starts empty, and `naive` is the baseline: one sentence and no brief, no accounts, and no memory. `--phases explore,review` runs part of the loop, which is useful for iterating on one phase.

```bash
docker build -t web-testing-agent .
docker run --rm \
  -e XAI_API_KEY \
  -e WTA_GIT_COMMIT=$(git rev-parse HEAD) \
  --shm-size=1g \
  -v "$PWD/runs:/app/runs" \
  web-testing-agent \
  python -m agent.run --url http://host.docker.internal:8080 --mode warm --live
```

The image has no `.git` directory, so pass `WTA_GIT_COMMIT` to stamp the run. `seeds/` is excluded by `.dockerignore` and is not in the image.

The image was rebuilt and run once against the v1 stack, warm, from the policy notes only. It finished in 1307 seconds at $1.90, covered 5 of 6 journeys, and kept 5 findings. Three of those are planted defects (seed-02, seed-06, seed-07). One is the same row-click false positive the host runs kept. The fifth is the container itself: "Go to workspace" navigates to a host name the container cannot resolve, and the run recovers by opening `host.docker.internal`. An earlier attempt was stopped because it was driving the same database as a v2 run.

`python -m agent.smoke` signs in as the member without calling a model, and is the quickest check that the target is reachable.

## Target A v2

v2 adds two defects and fixes two. `seeds/oracles/seed_11_toast_view.py` checks that the "view" action on a new work item opens the item, and `seeds/oracles/seed_v2_01_guest_invite.py` checks that a guest cannot send a project invitation. Both exit 1 on the v2 images and the invite oracle exits 0 on v1. The seed-02 and seed-05 oracles exit 0 on v2, confirming those two are fixed.

Swap the running images with the compose override in `~/plane-selfhost/plane-app`, then put the Caddy limit back to 5000. Load `plane.env` in that shell first. The v2 api image exits on startup when `SECRET_KEY` is empty. The stack was put back on the v1 images after these runs.

The three warm runs started from the `policy` layer only, so notes about Plane's own screens did not hide the renamed navigation. All three finished, at $0.97, $1.23, and $1.22.

| run | journeys | kept | planted defects |
| --- | --- | --- | --- |
| v2_warm_1 | 2 of 6 | 4 | seed-01, seed-04, seed-09, plus a false positive about a row click |
| v2_warm_2 | 1 of 6 | 1 | seed-11, the new toast link |
| v2_warm_3 | 5 of 6 | 5 | seed-01, seed-03, seed-07, seed-09, seed-11 |

Across the three, the distinct defects were seed-01, 03, 04, 07, 09, and 11. Not found: seed-06, seed-08, seed-10, and seed-v2-01, the guest invitation. seed-02 and seed-05 were not reported, which agrees with the oracles: both are fixed on v2. v2 still has 10 defects (the eight v1 seeds that were not fixed, plus the two new ones), so this is 6 of 10, found across runs rather than in any one run.

## Twenty

Twenty CRM at http://localhost:3000 is a second app with no planted defects, used to see whether the testing lessons transfer. It runs in its own compose project, so Plane stays up.

```bash
python -m agent.run --target twenty --url http://localhost:3000 --mode cold --live
```

Journeys come from `targets/twenty/product-brief.md`: sign in, create a company, create a person and link it, create an opportunity. There are no planted defects, so the result is whether the journeys transfer.

The cold run started from empty memory and stopped on the budget at $3.55 after 1057 seconds. It completed 3 of 4 journeys and kept nothing. The warm run read only the `policy` notes learned on Plane, finished the loop at $1.96 in 574 seconds, and completed the same 3 journeys. Create an opportunity was missed both times. The warm run cost about half and stayed inside the budget, which is the transfer the policy layer is for. Both summaries list the pages that were linked and never opened: 42 on the cold run, 49 on the warm run.

## Browse a run

```bash
python3 -m http.server 8765
```

Open http://localhost:8765/viewer/ and choose a `runs/<run_id>` folder. `viewer/README.md` has the details.

```bash
.venv/bin/python -m unittest discover -s . -p 'test_*.py'
```

## Design decisions

- The trace is JSONL so a person can read one step, and the viewer needs no server.
- Findings survive only when a replay reproduces them. That is why precision stays high while the scripted crawler, which keeps every console error, falls to 0.09.
- Memory is Markdown rather than a database, so a person can read and diff what a run learned. Splitting it into `app` and `policy` lets a later run on a different app keep the general lessons and drop the product-specific ones.
- The phase gates push the agent to cover ground (six pages before leaving explore, every role signed in before leaving the journey phase, a refresh, a double click, an invalid value, a negative number in a numeric field, a neighbouring id as a weaker role, and a state change then parent-list reopen before leaving the adversarial phase) without naming any defect.
- The agent and the app are separate repos. The defects live on Plane's `defects/target-a` branch, which the agent cannot read.

## How the numbers were kept honest

An earlier version of the agent had seed-specific hints in its prompts, its phase gates, and its replay construction, and the eval folder held hand-written notes naming individual seeds. Those runs are in `eval/pack/archive/` with a note, and none of them are in the numbers above.

Commit `43f7e54` removed that. The prompts now describe testing behaviour in general, the gates check for kinds of action rather than named defects, and the replay scripts are built only from what the trace recorded. The twelve reported runs all come from `c7a914b`, after that cleanup, which is why they are the ones scored.

## Known limits

- Recall on the scored pack is about a third. Seeds 05, 08, and 10 were never kept there, and no scored run covered all six journeys. The sixth cell stays uncovered when the guest write persists; that bypass is a finding, not journey credit.
- Warm runs cost less than cold runs but do not recall more per run. The gain from memory shows up only as new seeds across the chain.
- Page coverage in the scored pack used visited-only pages, so the metric reads 1.0. Summaries list linked-but-unopened pages instead. Scoring now treats those links as discovered.
- The journey coverage measurement reads Plane's API traffic, so that part is specific to Plane. Twenty uses its own measurement.
- Review now proposes slow pages, missing security headers, and layout/copy issues. Those proposers are not what produced the scored table. A later warm run and a later naive run each kept missing security headers.
- Pack naive runs stopped in cents. Later code blocks early `none` until a shared step floor; `runs/gate_naive_1` ran 63 steps at $0.38 in 15 minutes and kept two findings. Do not mix leftover `gate_*` runs into the mean table.
