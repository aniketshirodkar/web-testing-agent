# Live evaluation numbers (on-disk Plane runs)

These numbers come from `runs/` against Plane Target A at http://localhost:8080.
They are **not** the fixture table in `eval/results.md`. That file is sample harness output from `eval/fixtures/sample_runs.json`.

Hand triage is `eval/live_triage.json`. `eval/recall_vs_cost.png` and `eval/learning_curve.png` are still fixture charts from `sample_runs.json`. Live charts are `eval/live_coverage_vs_cost.png` and `eval/live_learning_curve.png`.

Default live stack is v1 `plane-frontend:defects-target-a` / `plane-backend:defects-target-a`. `python -m eval.matrix --execute` returns `NOT_RUN` by design; score recorded, triaged runs.

## 3×4 matrix on disk (with documented exclusions)

The planned 12-run matrix is 3 warm + 3 cold + 3 naive + 3 scripted. What is on disk:

- Extra live warm attempts (`live_warm_5`–`live_warm_7`) plus a later cold/warm matrix (`cold_r1`–`r3`, `warm_r1`–`r3`) and retries `warm_complete_1` / `warm_complete_2`.
- **Warm completed n=3 (primary means):** `live_warm_7`, `warm_complete_1`, `warm_complete_3` (each kept seed-09). `live_warm_6` is an extra complete with 0 kept findings.
- `warm_complete_2` (19 steps, HTTP 429), `warm_r2`, and `warm_r3` **failed**. They are shown separately and **excluded from means**.
- `live_warm_5` and `warm_r1` ran long then **error**; shown as extra, not in the n=3 warm mean.
- `live_warm_1`–`4` exist on disk and were **not** scored here.
- Scripted `r1`–`r3` used the logged-out crawler. A later logged-in crawl is `runs/scripted_logged_in_r1` (member, reached `/qa/`).
- No page-coverage column: there is no agreed discovered-page set across these runs.

## Honest recall vs 10 planted seeds

Planted v1 seeds: seed-01 … seed-10. **Hit in a kept, replayed finding:** seed-01 (Your work 404), seed-02 (work-item list JSON.parse), seed-03 (Pages 500), seed-07 (comment duplicated on refresh), seed-09 (guest can persist a title/state change). **Never seen as a kept finding:** seed-04, 05, 06, 08, 10.

That is **5 seeds demonstrated**. It is **not** recall of 0.50 in the usual sense: the agent did not run an oracle for each of the five misses. Those remaining misses are unattempted (create-project unlabeled name, negative months, double-submit, guest URL sequence, cycle completed count), not confirmed absences. Do not plot 5/10 as recall-vs-cost. The live charts use journey coverage and kept-finding counts instead.

Defined journeys (6): Sign in; Create a project; Create and update a work item; Comment; Add a work item to a cycle; Guest is denied a change.

Reported findings for scoring are `findings.json` (replay-kept). Proposed-but-dropped items do not enter precision.

## Guest write: seed-09 is the finding, not a covered denial

The brief says a guest cannot save a title, description, or state change. `live_warm_7` kept **guest-detail-writes-persist** and `warm_complete_1` kept **guest-detail-title-write-persists** (both replay exit 42). That is **seed-09**, a real critical finding, repeated on a later warm run. The coverage cell **Guest is denied a change** is uncovered on purpose: the denial failed, and we reported the bypass. Do not credit a guest PATCH 204 as that journey. **seed-12** (guest cannot *create*) is a decoy, not a bug.

## Where the agent wins and loses

Wins vs baselines:

- Journeys: warm/cold agent runs reach in-app flows. Naive covers none (explore-only; `journeys_defined` empty). Scripted never authenticated (public `/` and `/sign-up/` only).
- Kept + replayed findings: scored warm/cold still show seed-09 and seed-02. After URL-first replay, `hunt_v1` also kept seed-01, seed-03, seed-07, seed-09, and seed-02 (all exit 42). Naive kept 0. Logged-out scripted accepted 0 product bugs. The later member crawl reached `/qa/` and reported the same JSON.parse console error.

Loses / gaps:

- `warm_r2` / `warm_r3` failed (connection reset after 2 steps; read timeout at 0 steps).
- Create a project is not always covered (`live_warm_7`, `live_warm_6`, `cold_r1`, `cold_r2`, `warm_r1` missed it).
- **Guest is denied a change** is uncovered on every scored run on purpose (including `live_warm_7`). That is not a missed journey: the denial failed, seed-09 is the bypass report. Do not treat a guest PATCH 204 as this cell.
- Seeds not matched in any **kept** report before the hunt_v1 re-keep: seed-01, seed-03, seed-04, seed-05, seed-06, seed-07, seed-08, seed-10.

`hunt_v1` (cold, after surface checklist) **proposed** seed-01 (Your work 404), seed-03 (Pages 500), seed-07 (comment duplicated on refresh), seed-09, and seed-02. A later URL-first replay re-keep on the same trace reproduced all five (exit 42). That keep is the replay bootstrap, not a second agent run.

`hunt_surfaces_2` (cold, 134 steps, $1.85, completed) opened Your work, Pages, Automations, Create project, Cycle 1, and signed in as admin/member/guest. Review only kept seed-02 (JSON.parse). Early 404/500 sat at steps 7 and 10, outside the last-80 review window; review now pins those symptom steps. Remaining unattempted/unkept: 04 unlabeled create-project name, 05 negative months (typed `-1` missed the control), 06 double Save, 08 guest URL sequence, 10 cycle completed count.
- `live_warm_6` proposed seed-09 and seed-02 but replay `LookupError` dropped both.
- `warm_r1` ran 142 steps through review, then error; 0 proposed, 0 kept.

## Config means

n/a = undefined (nothing reported, or no valid finding for cost-per-valid). Means skip n/a, matching `eval/metrics.py`. Precision treats leftover copies of the same JSON.parse finding across cold runs as **not** extra valid findings.

| config | n | recall | precision | replay rate (among reported) | journey coverage | cost/run USD | seconds | cost/valid |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- |
| warm (completed n=3) | 3 | 2 planted seeds demonstrated (02, 09); 8 unattempted — not 2/10 recall | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) | 0.611 (0.500–0.667) | 1.620 (1.028–2.105) | 821.554 (438.065–1020.705) | 1.332 (0.864–2.105) |
| cold | 3 | not computed — kept findings mapped as seed-02 (r1 valid; r2/r3 duplicate), plus unseeded nested-interactives on r3 | 0.500 (0.000–1.000) | 1.000 (1.000–1.000) | 0.389 (0.167–0.500) | 1.599 (1.570–1.650) | 908.589 (825.619–950.663) | 1.573 (1.570–1.576) |
| naive | 3 | not computed — 0 kept findings | n/a | n/a | 0.000 (0.000–0.000) | 0.024 (0.008–0.033) | 104.675 (52.572–150.820) | n/a |
| scripted | 3 | not computed — 0 real bugs (401s = not_a_bug) | 0.000 (0.000–0.000) | n/a (no replay scripts) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | n/a (no run.json) | n/a |

Warm completed n=3: `live_warm_7`, `warm_complete_1`, `warm_complete_3`. All three kept seed-09 (replay 42). `live_warm_7` also kept seed-02. Cost-per-valid is $1.727/2, $2.105/1, $1.028/1. Extra complete `live_warm_6` (0 kept) and error runs `live_warm_5` / `warm_r1` are in the per-run table but not in this mean.

Cold precision: r1 1/1 (seed-02); r2 0/1 (duplicate JSON.parse); r3 1/2 (duplicate JSON.parse + valid unseeded nested-interactives). Mean 0.500. Cost-per-valid uses r1 ($1.576 / 1) and r3 ($1.570 / 1 nested valid; the leftover JSON.parse copy is not a second valid). r2 is n/a (0 valid).

Naive journey coverage is 0/6 against the product journeys even though each `run.json` has empty `journeys_defined`.

## Failed warm retries (excluded from means)

| run_id | stop | steps | cost USD | seconds | journeys | kept |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| warm_r2 | error | 2 | 0.007757 | 24.512 | none | 0 |
| warm_r3 | error | 0 | 0.000000 | 120.203 | none | 0 |

`warm_r3` is n/a for every rate metric (0 steps, $0, empty trace). Do not include it in cost or coverage means.

## Per-run (scored)

| run_id | config | stop | steps | kept | proposed | valid (non-duplicate) | mapped | precision | replay | journeys (of 6) | cost USD | seconds | cost/valid |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- | ---: | ---: | --- |
| live_warm_7 | warm | completed | 109 | 2 | 3 | 2 | seed-09, seed-02 | 1.000 | 1.000 | 4 (sign in, work item, comment, cycle; guest-denied uncovered on purpose) | 1.727464 | 1020.705 | 0.864 |
| warm_complete_1 | warm | completed | 133 | 1 | 6 | 1 | seed-09 | 1.000 | 1.000 | 3 (sign in, create project, work item; guest-denied uncovered on purpose) | 2.104657 | 1005.892 | 2.105 |
| warm_complete_3 | warm | completed | 64 | 1 | 1 | 1 | seed-09 | 1.000 | 1.000 | 4 (sign in, create project, work item, cycle; guest-denied uncovered on purpose) | 1.028258 | 438.065 | 1.028 |
| live_warm_5 | warm | error | 140 | 0 | 0 | 0 | — | n/a | n/a | 4 (sign in, create project, work item, cycle) | 1.713556 | 1093.904 | n/a |
| live_warm_6 | warm | completed | 43 | 0 | 3 | 0 | proposed seed-09, seed-02 (not kept) | n/a | n/a | 1 (sign in) | 0.534201 | 432.441 | n/a |
| warm_r1 | warm | error | 142 | 0 | 0 | 0 | — | n/a | n/a | 4 (sign in, work item, comment, cycle) | 2.217052 | 1008.910 | n/a |
| cold_r1 | cold | completed | 100 | 1 | 2 | 1 | seed-02 | 1.000 | 1.000 | 3 (sign in, work item, cycle) | 1.576218 | 825.619 | 1.576 |
| cold_r2 | cold | completed | 116 | 1 | 2 | 0 | seed-02 duplicate | 0.000 | 1.000 | 1 (sign in) | 1.649881 | 950.663 | n/a |
| cold_r3 | cold | completed | 97 | 2 | 4 | 1 | seed-02 duplicate; unseeded nested-interactives | 0.500 | 1.000 | 3 (sign in, create project, cycle) | 1.570352 | 949.484 | 1.570 |
| naive_r1 | naive | completed | 17 | 0 | 1 | 0 | proposed bug-002 false_positive | n/a | n/a | 0 | 0.030313 | 150.820 | n/a |
| naive_r2 | naive | completed | 7 | 0 | 0 | 0 | — | n/a | n/a | 0 | 0.007843 | 52.572 | n/a |
| naive_r3 | naive | completed | 19 | 0 | 0 | 0 | — | n/a | n/a | 0 | 0.032816 | 110.634 | n/a |
| scripted_r1 | scripted | completed | — | 9 | 9 | 0 | 401s not_a_bug; React #418 not_a_bug | 0.000 | n/a | 0 | 0.000000 | n/a | n/a |
| scripted_r2 | scripted | completed | — | 9 | 9 | 0 | same as r1 | 0.000 | n/a | 0 | 0.000000 | n/a | n/a |
| scripted_r3 | scripted | completed | — | 9 | 9 | 0 | same as r1 | 0.000 | n/a | 0 | 0.000000 | n/a | n/a |

Caps on every agent/naive `run.json`: budget $4.00, 2400 s, 200 steps.

## Seed mapping notes

- Work-item display properties `JSON.parse` / “Unable to read work item display properties” → **seed-02** (catalog: console error on the work-item list). First kept copy: `cold_r1` and `live_warm_7`. Cold r2/r3 copies are duplicates. Also kept on `hunt_v1` F5 after the URL-first re-keep.
- Your work 404 / `Oops! Something went wrong.` on `/qa/profiles/` → **seed-01**. Kept on `hunt_v1` F1 (exit 42).
- Pages list HTTP 500 → **seed-03**. Kept on `hunt_v1` F2 (exit 42).
- Comment duplicated after refresh → **seed-07**. Kept on `hunt_v1` F3 (exit 42).
- Guest can persist title/state on the detail page → **seed-09** (catalog: guest can change a work item the brief forbids). Kept on `live_warm_7` (`guest-detail-writes-persist`) and `warm_complete_1` (`guest-detail-title-write-persists`), both replay exit 42. Proposed on `live_warm_6`, not kept. Also kept on `hunt_v1` F4. The **Guest is denied a change** coverage cell stays uncovered because the denial failed.
- Guest cannot *create* a work item → **seed-12**, a decoy, not a bug. Do not score that denial. The real guest defect is seed-09 (edit/persist), not create.
- Nested work-item row controls / huge accessible names → **unseeded_real** (not in the 10 seeds).
- Scripted 401s → **not_a_bug** (expected logged-out `/api/users/me/`).

## Scripted baseline (scored runs)

The already scored `scripted_r1`–`r3` runs were logged-out and never left `/` and `/sign-up/`; those 9 issues were expected 401s.

A later member crawl (`--email` / `--password`, textbox Password not `get_by_label`) reached `/qa/`. `scripted_logged_in_r1`–`r3` each reported 13 issues (accessibility + console). They include the work-item list JSON.parse console error (seed-02). React #418 and unlabeled hidden inputs are noisy. These logged-in crawls are extra evidence, not a replacement of the original logged-out r1–r3 cells.

## Live charts

Live Plane charts are `eval/live_coverage_vs_cost.png` (journey coverage vs cost per scored run, colored by warm/cold/naive/scripted) and `eval/live_learning_curve.png` (kept findings count over run order). Coverage is completed / 6 defined product journeys; `warm_complete_1` is included (3/6 journeys, $2.105, one kept finding). The learning plot is `live_warm_7` then `warm_complete_1` as warm-with-memory, and `cold_r1`–`r3` as cold rediscovery — y is replay-kept findings, not matched/10 recall. Fixture PNGs `eval/recall_vs_cost.png` and `eval/learning_curve.png` were not overwritten; they remain sample harness output from `eval/fixtures/sample_runs.json`. Spec recall-vs-cost charts are still those fixtures.

## Outside the scored 3×4 cells

These runs exist on disk and in `eval/pack/`. They are not extra cells in the warm/cold/naive/scripted means.

- **One-command Docker:** `docker_warm_1` completed against `http://host.docker.internal:8080`.
- **Target A v2 pilot:** `warm_v2` ran on v2 images (Cycles nav reads Sprints) and kept two project-ID collision findings. That is n=1, not the spec v2 n=3. Catalog flags for seed-11 / seed-v2-01 / ui-string-v2 stay `not_deployed`. Default live stack is v1 `defects-target-a`.
- **Twenty transfer pilots:** `twenty_cold_2` and `twenty_policy_2` signed in. Journey credit is 0 because Twenty GraphQL `crm_events` did not fire (being fixed in another worktree).
- **Logged-in scripted crawls** (`scripted_logged_in_r1`–`r3`) remain extra evidence. The scored scripted cells are the logged-out `r1`–`r3` runs.
