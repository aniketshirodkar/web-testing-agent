# Autonomous web testing agent

Black-box QA of Plane. Keep only defects a replay can reproduce. 12–15 minutes.

1. Architecture and black-box guardrails
2. Journeys, chaos, and one replayed finding
3. Benchmarks: wins, losses, trade-offs
4. Learning, Target A v2, and a second app
5. Limits and where the artifacts live

## 1. Architecture and black-box guardrails

### Black-box boundary

| Sees | Never sees |
| --- | --- |
| One-page product brief | App source |
| Browser DOM / accessible names | Database |
| Screenshots | Server logs |
| Console and network | Planted-defect catalog |

Tester repo and app repo are separate. `seeds/` is dockerignored.

### One command, hard cap

```bash
python -m agent.run --mode warm --url http://localhost:8080 --live
```

- Budget: **$4** · **40 min** · **200** steps
- Each step records `budget_remaining_usd`
- Early stop still writes `summary.md` and `findings.json`

### Queryable traces, static viewer

- One JSONL line per step: intent, action, observation, tokens, cost, latency, budget left, outcome
- `viewer/index.html` — no server. Click a step: screenshot, cost, uncovered journeys
- Finding kept only if a generated Playwright script exits **42**

## 2. Multi-role journeys, chaos, and seeded defects

### Plane v1.5.1

Work tracker. Workspace **qa**, project **Apollo**.

**Roles:** admin, member, guest.

**Six journeys:** sign in as each role · create a project · create and update a work item · comment · add a work item to a cycle · guest is denied a change.

### Past the happy path

- Bad inputs, negative numbers, neighbouring record ids
- Back, refresh mid-flow, double submit
- Two tabs, switch role, list reopen after a write
- Gates require kinds of testing — they do not name defects

### One finding — `clean_cold_2`

**Guest can save title and state** (critical, security)

- **Expected:** Guest can open a work item. Guest cannot save title, description, or state.
- **Actual:** Title and state stayed editable. After refresh, APOLLO-3 was Todo, titled “Guest changed title.”
- **Evidence:** Screenshots, activity log, steps from a fresh session, replay `guest-can-save-work-item-edits.py` → exit 42

## 3. Benchmark results

### Method

n = 3 · commit `c7a914b` · restored DB each run. Same model stack, $4, 40 min, 200 steps.

| Config | Meaning |
| --- | --- |
| Cold | Empty memory; brief and accounts given |
| Warm | Prior notes |
| Naive | One-sentence task and test accounts |
| Scripted | Crawler, no model |

Recall = planted seeds matched of 10. Unattempted still counts as a miss.

### Core metrics — mean (min–max)

| metric | cold | warm | naive | scripted |
| --- | --- | --- | --- | --- |
| recall | 0.33 (0.20–0.50) | 0.30 (0.20–0.40) | 0.00 | 0.20 |
| precision | 1.00 | 0.92 (0.75–1.00) | n/a | 0.04 |
| replay rate | 1.00 | 1.00 | n/a | 0.00 |
| journeys | 0.61 (0.17–0.83) | 0.44 (0.17–0.83) | n/a | 0.17 |
| cost / run | $1.50 | $0.99 | $0.02 | $0 |
| cost / valid | $0.47 | $0.37 | n/a | $0 |
| seconds | 844 | 693 | 124 | 144 |

Naive n/a is 0/0 (kept nothing; no journeys in the prompt). The crawler reported 45 findings a run, two distinct valid defects (4.4% precision).

### Who wins where

**Baselines**

- Scripted is free and fast
- Catches console / 500 / broken-link noise
- Naive is cents — and finds 0 planted seeds

**This agent**

- Cold precision 1.00, replay 1.00
- Guest write, refresh-duplicate comment, unlabeled required field
- Warm ~⅔ the cost of cold
- Warm did not recall more than cold on a single run

## 4. Learning curve, Target A v2, and transfer

### Recall vs cost per run

![Seeded recall against cost per run](../eval/recall_vs_cost.png)

### Learning chain — unique seeds 3 → 5 → 6 → 7

![Per-run and cumulative seed discovery across the learning chain](../eval/learning_curve.png)

The chain starts with `cold_1` and carries its notes through `warm_1`–`warm_3`. The four individual runs found 3, 4, 3, and 2 seeds. A matched cold sequence would help isolate the effect of memory.

### Readable, diffable, bounded memory

- Markdown, not a database. Cap **32 KB**
- `app/` — this product (screens, quirks)
- `policy/` — portable lessons (toast ≠ persist, list-disabled ≠ record-readonly)
- Each run keeps start copy, end copy, and `memory.diff`
- v2 and Twenty warm got **policy only**, so Plane page names could not hide a renamed screen

### Target A v2 — policy-only warm

UI moved. 02 and 05 fixed. Toast View and guest invite added. Recall is of the 10 defects still present.

| metric | v2 warm | v1 warm |
| --- | --- | --- |
| recall | 0.30 (0.10–0.50) | 0.30 (0.20–0.40) |
| precision | 0.92 (0.75–1.00) | 0.92 (0.75–1.00) |
| cost / run | $1.14 | $0.99 |

- Two of three found the new toast View → settings
- None reported the two fixed defects
- Still missed 08, 10, and guest invite
- Unique seeds 01, 03, 04, 07, 09, 11 (6 of 10 across runs)

| run | journeys | planted |
| --- | --- | --- |
| [v2_warm_1](../eval/pack/v2_warm_1/summary.md) | 2 of 6 | 01, 04, 09 |
| [v2_warm_2](../eval/pack/v2_warm_2/summary.md) | 1 of 6 | 11 |
| [v2_warm_3](../eval/pack/v2_warm_3/summary.md) | 5 of 6 | 01, 03, 07, 09, 11 |

### Twenty CRM — no planted defects

| metric | cold | warm (Plane policy) |
| --- | --- | --- |
| journeys | 3 of 4 | 3 of 4 |
| kept | 0 | 0 |
| cost | $3.55 | $1.96 |
| seconds | 1057 | 574 |

Both missed the opportunity journey. In this pair, the transferred Plane policy reached the same journey coverage at $1.59 less model spend.

## 5. Known limits and artifacts

### What it still misses

- Recall ~⅓. Never kept 05 (buried negative number), 08 (neighbouring id), 10 (cycle count)
- No scored run covered all six journeys
- One warm false positive: row click opens the state menu
- Dedup: keep only replay exit 42; proposed-but-dropped stays in `proposed-findings.json`

### Every number has a folder

- `python -m agent.run` — one-command runner
- `python -m eval.score` rebuilds the table and both charts from the committed traces and triage
- `eval/pack/<run>/` — trace, shots, findings, replays, summary, memory
- Repo: https://github.com/aniketshirodkar/web-testing-agent
