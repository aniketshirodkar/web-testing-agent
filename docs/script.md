# Speaker script

You talk from this file. The audience follows [slides.html](slides.html). Do not read the slides. Do not start a live agent run unless they ask.

Open the deck:

```bash
python3 -m http.server 8765
```

Then http://localhost:8765/docs/slides.html and http://localhost:8765/viewer/?run=clean_cold_2 in another tab. Arrow keys move the deck.

Do not read passwords. Trial accounts stay in `brief/product-brief.md`.

---

## Slide 1 — Title (~15s)

**SAY** This is a black-box tester. It drives a browser the way a person would, and it keeps a bug only when a generated Playwright script still shows the symptom.

## Slide 2 — Agenda (~15s)

**SAY** Five beats. Architecture, then one concrete finding, then the scored table, then what memory actually did on v2 and on a second app, then the misses.

## Slide 3 — Black-box (~1 min)

**SAY** Two private repos. This one is the tester. Plane lives somewhere else. The agent gets a URL and a one-page brief. It never sees source, the database, server logs, or `seeds/`. The catalog is dockerignored, so it is not in the image either.

**SHOW** If they doubt it: `.dockerignore`, and that `agent/` never mentions `catalog.yaml`.

## Slide 4 — One command (~45s)

**SAY** One command starts a run. Caps are four dollars, forty minutes, two hundred steps. If it stops early it still writes a QA-lead summary and whatever findings already replayed.

**SHOW** The command on the slide is enough. Do not run it.

## Slide 5 — Traces and viewer (~1 min)

**SAY** Every step is one JSON line: why it acted, what it clicked, what the page showed, tokens, cost, latency, budget left. The viewer is a static HTML file. No accounts, no dashboard — open a run folder and click a step.

A finding is kept only if the replay exits 42. 0 means the symptom is gone. 2 means setup failed. Anything else is dropped.

**SHOW** http://localhost:8765/viewer/?run=clean_cold_2 — pick a later journey step with a screenshot. Point at intent, action, URL, cost.

## Slide 6 — Plane (~30s)

**SAY** Target A is Plane 1.5.1, a work tracker. Three roles: admin, member, guest. Six journeys from the brief, including guest is denied a change. Workspace qa, project Apollo.

**SHOW** http://localhost:8080 if it is up. Do not log in unless they ask.

## Slide 7 — Chaos (~45s)

**SAY** The loop is plan, explore, journey, adversarial, review, report. Adversarial is where it is supposed to be a messy user: bad input, back, refresh, double click, two tabs, neighbouring id as a weaker role. Those gates describe kinds of testing. They do not name planted bugs.

## Slide 8 — One finding (~1 min)

**SAY** Cold run two. Guest opened a work item they did not create, changed title and state, refreshed, and it stuck. Critical, security. Repro from a fresh session. Replay script in the pack.

**SHOW** Same viewer run. Finding `guest-can-save-work-item-edits`. Scroll to the screenshot. Optionally:

```bash
export PLAYWRIGHT_BROWSERS_PATH="$HOME/Library/Caches/ms-playwright"
# set WTA_PASSWORD_WORKSPACE_GUEST from the brief; do not read it aloud
.venv/bin/python eval/pack/clean_cold_2/replays/guest-can-save-work-item-edits.py
echo $?   # 42 while the bug is present
```

Only run this if they want to see a replay fail on the buggy build. Do not swap images to show a pass unless they ask.

## Slide 9 — Method (~45s)

**SAY** Four configurations, three runs each, same commit `c7a914b`, same budget, restored database. Cold starts empty. Warm reads notes. Naive is one sentence and no brief. Scripted is a crawler with no model. Recall is planted seeds of ten. A seed nobody tried is still a miss.

## Slide 10 — Table (~1 min)

**SAY** Lead with the numbers. Cold recall a third, precision one. Warm a little cheaper, precision 0.92. Naive kept nothing — those n/as are 0/0, not skipped. Scripted recall 0.20 because two of forty-five reports are real, precision 0.09, replay zero.

**SAY** Warm did not recall more than cold on a single run. That is the honest trade-off, not a rounding issue.

## Slide 11 — Who wins (~1 min)

**SAY** The crawler should win on price and on surface errors: console noise, 500s, broken links. Use that. Naive is almost free and finds none of the planted defects.

**SAY** The agent is for stateful flows: guest write, refresh that double-posts a comment, unlabeled required field. Every kept finding has a replay. That is why precision stays high.

## Slide 12 — Recall vs cost (~45s)

**SAY** Same picture as the table. Agent sits at about a dollar to two dollars for a third of the seeds. Scripted is at the origin with low precision. Naive is cheap and empty.

**SHOW** The chart on the slide. Source `eval/recall_vs_cost.png`, rebuilt by `python -m eval.score`.

## Slide 13 — Learning curve (~45s)

**SAY** Chain is cold_1 then three warms on the notes it wrote. Unique seeds 3, 5, 6, 7. Memory added coverage across runs. It did not make any one run better.

## Slide 14 — Memory (~45s)

**SAY** Two Markdown folders, 32 KB cap. `app` is this product. `policy` is general testing lessons — a success toast is not a persist, disabled list controls are not a read-only record. Warm on v2 and on Twenty got policy only, so Plane page names could not hide a renamed screen.

**SHOW** If they want a diff: `eval/pack/clean_warm_1/memory.diff`.

## Slide 15 — v2 and Twenty (~1 min)

**SAY** Day-3 build: UI moved, two defects fixed, two new. Three warms from policy notes. Same per-run recall as v1 warm. Two of three found the new toast View going to settings. None reported 02 or 05, which are fixed. Still missed 08, 10, and guest invite. Six of ten across the three runs, not in one run.

**SAY** Twenty has no planted defects. Cold three of four journeys, hit the budget at $3.55. Warm on Plane policy, same three journeys, $1.96, finished. Both missed create-opportunity. Cheaper and inside the budget is the transfer.

## Slide 16 — Limits (~1 min)

**SAY** Recall is a third. 05 is a negative number in a buried archive setting. 08 is a guest editing a neighbouring id. 10 is a cycle completed count. Those are fair as an exam and harsh as a smoke test. No scored run did all six journeys. One warm run kept a row-click false positive. Proposed findings that fail replay stay in `proposed-findings.json` so you can see what was dropped.

## Slide 17 — Artifacts / Q&A (~1 min+)

**SAY** Every number in the README has a redacted folder under `eval/pack/`. `eval.score` rebuilds the table and both charts from `triage.json`. Archive is earlier runs with seed-specific hints — not in the mean.

Stop. Let them pick: a replay, a memory diff, the docker path, or why naive is n/a.

### If they ask

- **Caught 7 or 3?** About 3 per run. 7 unique on the learning chain. Never 05, 08, 10.
- **Is naive fair?** Yes. n/a is 0/0. A later leftover `gate_naive_1` pushed it past login and still got 0 seeds. Not in the mean.
- **Black-box proof?** Separate repos, dockerignore `seeds/`, prompts talk about kinds of testing not named seeds.
- **Docker?** One warm on v1, policy only, $1.90, 5/6 journeys, 5 kept. Three planted plus the row-click false positive plus a container DNS miss it recovered from.
- **Do not** swap to v2 without `plane.env`. Empty `SECRET_KEY` crashes the API. Recreating web resets Caddy to 300 — the page blanks after sign-in unless it is 5000.
