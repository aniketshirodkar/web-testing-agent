# Work trial coverage

Maps the 1 Dec 2026 spec (*Autonomous Web Testing Agent*) onto this repo. Scored numbers are from commit `c7a914b`, packed in `eval/pack/`. The agent never reads Plane source, the database, server logs, or `seeds/`.

How a run works: [how-it-works.md](how-it-works.md).

## Named deliverables

| Spec | Where | Status |
| --- | --- | --- |
| Private git repo | https://github.com/aniketshirodkar/web-testing-agent (private) | Done |
| README: architecture, setup, one-command run, design decisions, known limits | [README.md](../README.md) | Done |
| The agent | `agent/` (`python -m agent.run`) | Done |
| Baselines | `baselines/naive/`, `baselines/scripted/` | Done |
| Eval harness that produced the reported numbers | `eval/score.py`, `eval/harness.py`, `eval/pack/triage.json` | Done |
| Traces, findings, summaries for every eval run | `eval/pack/<run>/` (`trace.jsonl`, `findings.json`, `summary.md`, `run.json`) | Done |
| Snapshot of what the agent retained after each run | `eval/pack/<run>/memory/`, `memory-start/`, `memory.diff` | Done (cold starts empty; naive and scripted keep nothing) |

## What you need

| Spec | Where | Status |
| --- | --- | --- |
| Target A, enterprise-style, treated as black-box | Plane v1.5.1 at http://localhost:8080. Images `plane-frontend:defects-target-a` / `plane-backend:defects-target-a`. Source is a separate repo (`~/plane`). Runtime is `~/plane-selfhost` (not in git). | Done |
| One-page product brief: purpose, accounts per role, key journeys | [brief/product-brief.md](../brief/product-brief.md) | Done |
| Seed ≥10 defects as ground truth | [seeds/catalog.yaml](../seeds/catalog.yaml): 10 v1 defects + decoy `seed-12`. Oracles in `seeds/oracles/`. Agent image excludes `seeds/` (`.dockerignore`). | Done |
| Target A v2: UI moved, some defects fixed, new ones added | Images `*-defects-target-a-v2`. seed-02 and seed-05 fixed; seed-11 and seed-v2-01 added. Three warm runs in `eval/pack/v2_warm_{1,2,3}/`. | Done |

## Functional requirements

| Spec | How | Status |
| --- | --- | --- |
| Explore without a sitemap | Plan → explore; snapshot `/url:` links, no sitemap file | Done |
| Complete the brief's journeys as each role | Six journeys in the brief; phases `journey` then `adversarial`. Roles admin / member / guest. | Partial: best scored run is 5/6. The sixth cell, *Guest is denied a change*, stays uncovered when the guest write persists (that bypass is a kept finding, not journey credit). |
| Messy user behavior: wrong inputs, back, double submit, refresh mid-flow, two tabs | Adversarial gates for refresh, back, new/switch tab, double_click, invalid input, neighbouring id | Done in code. Scored pack found double-submit and refresh-comment on some runs; neighbouring-id and negative-number defects were never kept. |
| Review: broken function, wrong data, console/network, dead ends, copy, a11y, layout, slow pages, security hygiene | Review model plus proposers for unlabeled required fields, layout, slow pages (`duration_ms`), missing security headers | Partial on the scored pack: a11y, console, network, layout. Slow-page and security-header proposers are in this tree but are not what produced the scored table. A later warm run kept missing security headers. |
| Deduplicated, reproducible findings | Keep only if generated Playwright replay exits 42 | Done |
| Log every decision, action, and model call | One JSONL line per step | Done |
| Better across runs; general lessons transfer to a new app | Markdown memory, `app/` vs `policy/`, 32 KB cap. Learning chain unique seeds 3 → 5 → 6 → 7. Twenty warm used Plane `policy/` only. | Partial: cumulative unique seeds rose. Single-run warm recall did not beat cold (0.30 vs 0.33). |
| Readable, diffable, bounded memory | Markdown notes + `memory.diff`; cap 32 KB | Done |
| Per-run budget; partial report when spent | $4, 40 min, 200 steps. Summary still written on early stop. | Done |
| Unattended, one command, in a container | `python -m agent.run --live`; `Dockerfile`; `eval/pack/docker_retest_1/` | Done |

## Logging and traces

Every step is one JSON object in `trace.jsonl`. Schema: [schema/step.schema.json](../schema/step.schema.json). Browser: [viewer/index.html](../viewer/index.html).

Required fields from the spec, all present: `run_id`, `step`, `ts`, `phase`, `intent`, `action` (`type`, `target`, `value`), `observation` (`url`, `status`, `screenshot`, `console_errors`, `failed_requests`), `model_call` (`model`, `input_tokens`, `cached_input_tokens`, `output_tokens`, `cost_usd`, `latency_ms`), `budget_remaining_usd`, `outcome`, `finding_ids`.

| Reviewer question | Answer from the logs |
| --- | --- |
| Why step N, and what did it see before and after? | `intent` + `action` + `observation` + `shots/NNN.png`. Click through in the viewer. |
| What did this run cost, by phase and by model? | `run.json` totals; `summary.md` splits; sum `model_call.cost_usd` in the trace. |
| Which journeys and pages were covered, and which were not? | `run.json` `journeys_completed`; `summary.md` coverage and “pages seen but not opened.” |
| What did it know at the start of this run that it didn't know last run? | `memory-start/` vs `memory/` and `memory.diff`. |

## Findings format

Each kept finding in `findings.json` has: `title`, `severity` (critical / major / minor / cosmetic), `category`, numbered `steps` from a fresh session, `role` and `account_email`, `expected` vs `actual`, `evidence` (screenshots, console, network, `trace_step_ids`), `replay_script`, `confidence`.

Replay exits **42** while the symptom is present, **0** if absent, **2** if setup failed. Anything other than 42 is dropped.

Each run writes a one-page QA-lead summary (`summary.md`): coverage, top findings, cost, what to test next.

## Prove it

The four configurations ran three times each on a restored database with the same nominal budget and time caps. The naive and full agents shared the main model and browser. The full agent also ran dedicated review and report models. `python -m eval.score` rebuilds the table from the committed evidence.

| Config | Meaning | Pack |
| --- | --- | --- |
| Warm | Prior memory notes | `eval/pack/clean_warm_{1,2,3}/` (chain after `clean_cold_1`) |
| Cold | Empty `app/` and `policy/`; brief and accounts still given | `eval/pack/clean_cold_{1,2,3}/` |
| Naive | One-sentence task and test accounts, with the shared main model and browser | `eval/pack/clean_naive_{1,2,3}/` |
| Scripted | No model. Crawler + broken links, console/network, a11y, form fuzz | `eval/pack/clean_scripted_{1,2,3}/` |

Optional in the spec, not done: a 60-minute manual pass, or a commercial AI testing tool.

| Required metric | Cold | Warm | Naive | Scripted |
| --- | --- | --- | --- | --- |
| Recall (10 planted v1 seeds) | 0.33 (0.20–0.50) | 0.30 (0.20–0.40) | 0.00 | 0.20 |
| Precision | 1.00 | 0.92 (0.75–1.00) | n/a | 0.04 |
| Replay success | 1.00 | 1.00 | n/a | 0.00 |
| Journey coverage | 0.61 (0.17–0.83) | 0.44 (0.17–0.83) | n/a | 0.17 |
| Cost / run ($) | 1.50 (0.72–2.11) | 0.99 (0.85–1.16) | 0.02 (0.01–0.03) | 0.00 |
| Cost / valid finding ($) | 0.47 | 0.37 | n/a | 0.00 |
| Wall-clock (s) | 844 (579–1006) | 693 (599–839) | 124 (42–245) | 144 |

Naive n/a is 0/0 (no kept findings, no journeys in the prompt), not a skipped metric. Recall 0.00 is 0 of 10 seeds. Do not replace those cells with leftover `gate_naive_1`. The scripted baseline reported two distinct valid defects among 45 reports per run.

Charts: [eval/recall_vs_cost.png](../eval/recall_vs_cost.png), [eval/learning_curve.png](../eval/learning_curve.png). Hand triage: [eval/pack/triage.json](../eval/pack/triage.json).

| Spec extra | Result |
| --- | --- |
| Improving over successive runs | The chain reached 3, 5, 6, and 7 distinct seeds cumulatively. Individual runs found 3, 4, 3, and 2 seeds. |
| Cope with Target A v2 | Three warm runs from `policy/` only, ~$1 each. Distinct defects: seed-01, 03, 04, 07, 09, 11 (6 of 10 still planted on v2). seed-02 and seed-05 not reported; oracles exit 0 (fixed). |
| Transfer to a second open-source app | Twenty CRM. Cold: 3/4 journeys, $3.55, kept nothing. Warm on Plane policy only: same 3/4 journeys, $1.96. Both missed “create an opportunity.” `eval/pack/twenty_cold_1/`, `twenty_warm_1/`. |

## Honest gaps (also in the README)

- Recall on the scored pack is about a third. Seeds 05 (negative number in an archive setting), 08 (guest opens another record by editing an id), and 10 (cycle completed count) were never kept there.
- No scored run covered all six journeys. The guest-denied cell is uncovered on purpose when the denial fails.
- Warm averaged 30% recall at $0.99, and cold averaged 33% at $1.50.
- Pack naive runs stopped in cents. Later code blocks early `none`; `runs/gate_naive_1` ran 63 steps, $0.38, 15 minutes, and kept the unlabeled project-name field plus missing security headers.
- Historical v1 metadata lacks a discovery denominator for page coverage. Summaries list linked pages that were left unopened.
- Review proposers for slow pages, security headers, and layout landed after `c7a914b`. Leftover warm (`gate_warm_1`) kept guest-can-save-title, double-click duplicate create, the JSON parse error, and missing security headers. 05 / 08 / 10 still were not kept.
- `eval/pack/archive/` is pre-cleanup (seed-specific hints in the agent). It is not scored.

Do not mix leftover live runs (`runs/gate_*`) into the mean table. Those are follow-up, n=1, after `c7a914b`.
