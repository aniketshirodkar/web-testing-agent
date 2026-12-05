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
- Scripted scored n=3 cells are the logged-in member crawls `scripted_logged_in_r1`–`r3` (same target URL as the agent; member can sign in; reached `/qa/`). Logged-out `scripted_r1`–`r3` stay extra evidence. Those 401s are `not_a_bug` and do not beat the agent.
- Page coverage uses unique same-origin paths recorded in that run's `run.json` / trace. There is no independent sitemap, so **discovered = the paths that run actually saw**. Coverage is therefore 1.000 whenever URLs were recorded, and n/a when the pack has no `run.json` (scripted `issues.json` only, logged-in and logged-out). That is a limit, not a claim that the agent covered the app. Do not invent pages.

## Honest recall vs 10 planted seeds

Planted v1 seeds: seed-01 … seed-10. **Hit in a kept, replayed finding:** seed-01 (Your work 404), seed-02 (work-item list JSON.parse), seed-03 (Pages 500), seed-04 (unlabeled create-project name), seed-05 (negative archive months stored), seed-06 (double Save creates two work items), seed-07 (comment duplicated on refresh), seed-08 (guest browse sequence opens another record), seed-09 (guest can persist a title/state change), seed-10 (cycle completed count too high).

That is **10 seeds demonstrated** (`hunt_v1` plus extra warm probes for 04, 05, 06, 08, and 10). Warm n=3 is **not** 10/10. Spec-axis charts still plot matched/10 so unattempted seeds stay 0 **for that run**; they are **not** confirmed absences on that cell. Do not fold extra probes into the v1 warm n=3 mean. Live journey-coverage and kept-finding charts remain.

Defined journeys (6): Sign in; Create a project; Create and update a work item; Comment; Add a work item to a cycle; Guest is denied a change.

Reported findings for scoring are `findings.json` (replay-kept). Proposed-but-dropped items do not enter precision. Scripted has no replay keep step: reported is the 13 `issues.json` rows; precision is 1 valid / 13 reported.

## Guest write: seed-09 is the finding, not a covered denial

The brief says a guest cannot save a title, description, or state change. `live_warm_7` kept **guest-detail-writes-persist** and `warm_complete_1` kept **guest-detail-title-write-persists** (both replay exit 42). That is **seed-09**, a real critical finding, repeated on a later warm run. The coverage cell **Guest is denied a change** is uncovered on purpose: the denial failed, and we reported the bypass. Do not credit a guest PATCH 204 as that journey. **seed-12** (guest cannot *create*) is a decoy, not a bug.

## Where the agent wins and loses

Wins vs baselines:

- Journeys: warm/cold agent runs reach in-app flows. Naive covers none (explore-only; `journeys_defined` empty; 0 kept). Logged-in scripted signed in as member and reached `/qa/`, but has no agent coverage trace, so journey coverage stays 0/6 (create/update/comment/cycle/guest-denied unattempted). Guest PATCH 204 is not a covered denial.
- Kept + replayed findings: scored warm/cold still show seed-09 and seed-02. After URL-first replay, `hunt_v1` also kept seed-01, seed-03, seed-07, seed-09, and seed-02 (all exit 42). Naive kept 0. Logged-in scripted accepted 1 valid finding per run (seed-02 JSON.parse). Logged-out scripted accepted 0 product bugs (401s = `not_a_bug`).

Loses / gaps:

- `warm_r2` / `warm_r3` failed (connection reset after 2 steps; read timeout at 0 steps).
- Create a project is not always covered (`live_warm_7`, `live_warm_6`, `cold_r1`, `cold_r2`, `warm_r1` missed it).
- **Guest is denied a change** is uncovered on every scored run on purpose (including `live_warm_7`). That is not a missed journey: the denial failed, seed-09 is the bypass report. Do not treat a guest PATCH 204 as this cell.
- Seeds not matched in any **kept** report before the hunt_v1 re-keep: seed-01, seed-03, seed-04, seed-05, seed-06, seed-07, seed-08, seed-10.
`hunt_v1` (cold, after surface checklist) **proposed** seed-01 (Your work 404), seed-03 (Pages 500), seed-07 (comment duplicated on refresh), seed-09, and seed-02. A later URL-first replay re-keep on the same trace reproduced all five (exit 42). That keep is the replay bootstrap, not a second agent run.

`hunt_surfaces_2` (cold, 134 steps, $1.85, completed) opened Your work, Pages, Automations, Create project, Cycle 1, and signed in as admin/member/guest. Review only kept seed-02 (JSON.parse). Early 404/500 sat at steps 7 and 10, outside the last-80 review window; review now pins those symptom steps. Remaining unattempted/unkept: 04 unlabeled create-project name, 05 negative months (typed `-1` missed the control), 06 double Save, 08 guest URL sequence, 10 cycle completed count.

`hunt_remaining_1` (cold, 200 steps, $2.28, `max_steps`) is an extra hunt aimed at those five remaining seeds. It never reached review, so proposed/kept/replay are all empty. Do not read 0 kept as “04–10 confirmed absent.” Surface walk: 04 create-project name field opened (typed `textbox "Project name"`); 05 Automations opened, `-1` typed into `button "0 months"` and missed the control; 06 work-item Save clicked once, never twice; 08 guest opened APOLLO-1 from the list, never rewrote the URL to APOLLO-2; 10 Cycle 1 never opened. Trace also saw Your work 404, Pages 500, and JSON.parse, but those are not kept without replay exit 42.

`hunt_remaining_2` (cold, 97 steps, $1.29, completed) is a second extra hunt aimed at 06/08/10 first, then 04/05. Review and report ran. Kept **your-work-not-found** (seed-01) and **apollo-pages-500** (seed-03), both replay exit 42. Those seeds were already demonstrated on `hunt_v1`; this run does not expand the demonstrated set. JSON.parse was proposed then dropped (`LookupError`). Surface walk: 04 create-project name opened twice (typed `textbox "Project name"`), unlabeled-name not filed; 05 Automations opened, `-1` typed into `button "0 months"`, missed customize-months; 06 work-item Save clicked once, never twice (double-submit was Create project); 08 guest signed in and opened Work items, never rewrote URL APOLLO-1→APOLLO-2; 10 Cycle 1 opened (`Work items 0/1` visible), added a new item, never completed an item. Do not claim 10/10.
- `live_warm_6` proposed seed-09 and seed-02 but replay `LookupError` dropped both.
- `warm_r1` ran 142 steps through review, then error; 0 proposed, 0 kept.

## Config means

n/a = undefined (nothing reported, or no valid finding for cost-per-valid). Means skip n/a, matching `eval/metrics.py`. Precision treats leftover copies of the same JSON.parse finding across cold runs as **not** extra valid findings.

| config | n | recall (matched/10; unattempted stay 0) | precision | replay rate (among reported) | journey coverage | page coverage | cost/run USD | seconds | cost/valid |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| warm (completed n=3) | 3 | 0.133 (0.100–0.200) — matched 02+09 on live_warm_7, 09 on the other two; 8 seeds unattempted, not confirmed absences | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) | 0.611 (0.500–0.667) | 1.000 (1.000–1.000) seen-only | 1.620 (1.028–2.105) | 821.554 (438.065–1020.705) | 1.332 (0.864–2.105) |
| cold | 3 | 0.033 (0.000–0.100) — only cold_r1 matches seed-02; r2/r3 leftover copies are duplicates | 0.500 (0.000–1.000) | 1.000 (1.000–1.000) | 0.389 (0.167–0.500) | 1.000 (1.000–1.000) seen-only | 1.599 (1.570–1.650) | 908.589 (825.619–950.663) | 1.573 (1.570–1.576) |
| naive | 3 | 0.000 (0.000–0.000) — 0 kept findings | n/a | n/a | 0.000 (0.000–0.000) | 1.000 (1.000–1.000) seen-only | 0.024 (0.008–0.033) | 104.675 (52.572–150.820) | n/a |
| scripted | 3 | 0.100 (0.100–0.100) — seed-02 JSON.parse on each logged-in crawl; 9 seeds unattempted, not confirmed absences | 0.077 (0.077–0.077) — 1 valid / 13 reported; React #418 and unlabeled hidden inputs are not_a_bug | n/a (no replay scripts) | 0.000 (0.000–0.000) | n/a (no run.json URLs) | 0.000 (0.000–0.000) | n/a (no run.json / sidecar seconds) | 0.000 (0.000–0.000) |

Warm completed n=3: `live_warm_7`, `warm_complete_1`, `warm_complete_3`. All three kept seed-09 (replay 42). `live_warm_7` also kept seed-02. Cost-per-valid is $1.727/2, $2.105/1, $1.028/1. Extra complete `live_warm_6` (0 kept) and error runs `live_warm_5` / `warm_r1` are in the per-run table but not in this mean.

Cold precision: r1 1/1 (seed-02); r2 0/1 (duplicate JSON.parse); r3 1/2 (duplicate JSON.parse + valid unseeded nested-interactives). Mean 0.500. Cost-per-valid uses r1 ($1.576 / 1) and r3 ($1.570 / 1 nested valid; the leftover JSON.parse copy is not a second valid). r2 is n/a (0 valid).

Naive journey coverage is 0/6 against the product journeys even though each `run.json` has empty `journeys_defined`. Naive kept 0.

Scripted n=3 is `scripted_logged_in_r1`–`r3`. Each run independently matches seed-02 (recall 1/10 per run; leftover copies of the same console error are still one seed id). Precision 1/13. Cost $0 so cost/valid is 0. Wall-clock is n/a: pack `issues.json` has no `seconds` field and there is no `run.json` sidecar. File mtimes were not used. Logged-out `scripted_r1`–`r3` are extra evidence, not this mean.

## Failed warm retries (excluded from means)

| run_id | stop | steps | cost USD | seconds | journeys | kept |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| warm_r2 | error | 2 | 0.007757 | 24.512 | none | 0 |
| warm_r3 | error | 0 | 0.000000 | 120.203 | none | 0 |

`warm_r3` is n/a for every rate metric (0 steps, $0, empty trace). Do not include it in cost or coverage means.

## Per-run (scored)

| run_id | config | stop | steps | kept | proposed | valid (non-duplicate) | mapped (matched/10) | precision | replay | journeys (of 6) | page coverage | cost USD | seconds | cost/valid |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- | --- | ---: | ---: | --- |
| live_warm_7 | warm | completed | 109 | 2 | 3 | 2 | seed-09, seed-02 (2/10; 8 unattempted) | 1.000 | 1.000 | 4 (sign in, work item, comment, cycle; guest-denied uncovered on purpose) | 1.000 (9 seen-only paths) | 1.727464 | 1020.705 | 0.864 |
| warm_complete_1 | warm | completed | 133 | 1 | 6 | 1 | seed-09 (1/10) | 1.000 | 1.000 | 3 (sign in, create project, work item; guest-denied uncovered on purpose) | 1.000 (6 seen-only paths) | 2.104657 | 1005.892 | 2.105 |
| warm_complete_3 | warm | completed | 64 | 1 | 1 | 1 | seed-09 (1/10) | 1.000 | 1.000 | 4 (sign in, create project, work item, cycle; guest-denied uncovered on purpose) | 1.000 (6 seen-only paths) | 1.028258 | 438.065 | 1.028 |
| live_warm_5 | warm | error | 140 | 0 | 0 | 0 | — (0/10) | n/a | n/a | 4 (sign in, create project, work item, cycle) | 1.000 (8 seen-only paths) | 1.713556 | 1093.904 | n/a |
| live_warm_6 | warm | completed | 43 | 0 | 3 | 0 | proposed seed-09, seed-02 (not kept; 0/10) | n/a | n/a | 1 (sign in) | 1.000 (7 seen-only paths) | 0.534201 | 432.441 | n/a |
| warm_r1 | warm | error | 142 | 0 | 0 | 0 | — (0/10) | n/a | n/a | 4 (sign in, work item, comment, cycle) | 1.000 (6 seen-only paths) | 2.217052 | 1008.910 | n/a |
| cold_r1 | cold | completed | 100 | 1 | 2 | 1 | seed-02 (1/10) | 1.000 | 1.000 | 3 (sign in, work item, cycle) | 1.000 (6 seen-only paths) | 1.576218 | 825.619 | 1.576 |
| cold_r2 | cold | completed | 116 | 1 | 2 | 0 | seed-02 duplicate (0/10 matched; leftover copy is not seeded) | 0.000 | 1.000 | 1 (sign in) | 1.000 (5 seen-only paths) | 1.649881 | 950.663 | n/a |
| cold_r3 | cold | completed | 97 | 2 | 4 | 1 | seed-02 duplicate; unseeded nested-interactives (0/10) | 0.500 | 1.000 | 3 (sign in, create project, cycle) | 1.000 (6 seen-only paths) | 1.570352 | 949.484 | 1.570 |
| naive_r1 | naive | completed | 17 | 0 | 1 | 0 | proposed bug-002 false_positive (0/10) | n/a | n/a | 0 | 1.000 (1 seen-only path) | 0.030313 | 150.820 | n/a |
| naive_r2 | naive | completed | 7 | 0 | 0 | 0 | — (0/10) | n/a | n/a | 0 | 1.000 (2 seen-only paths) | 0.007843 | 52.572 | n/a |
| naive_r3 | naive | completed | 19 | 0 | 0 | 0 | — (0/10) | n/a | n/a | 0 | 1.000 (1 seen-only path) | 0.032816 | 110.634 | n/a |
| scripted_logged_in_r1 | scripted | completed | — | 1 | 13 | 1 | seed-02 JSON.parse (1/10); #418 and unlabeled hidden inputs not_a_bug | 0.077 | n/a | 0 | n/a (no run.json URLs) | 0.000000 | n/a | 0.000 |
| scripted_logged_in_r2 | scripted | completed | — | 1 | 13 | 1 | seed-02 (1/10; same console as r1, one seed match per run) | 0.077 | n/a | 0 | n/a (no run.json URLs) | 0.000000 | n/a | 0.000 |
| scripted_logged_in_r3 | scripted | completed | — | 1 | 13 | 1 | seed-02 (1/10; r3 issues.json differs only by a hidden-input widget id) | 0.077 | n/a | 0 | n/a (no run.json URLs) | 0.000000 | n/a | 0.000 |

Caps on every agent/naive `run.json`: budget $4.00, 2400 s, 200 steps.

## Extra hunt runs (not in the n=3 cold mean)

These are additional cold agent runs after a surface checklist. They are packed and triaged; they are **not** folded into the cold n=3 mean above.

| run_id | stop | steps | kept | mapped (matched/10) | journeys (of 6) | page coverage | cost USD | seconds | cost/valid |
| --- | --- | ---: | ---: | --- | --- | --- | ---: | ---: | --- |
| hunt_v1 | completed | 84 | 5 | seed-01, 02, 03, 07, 09 (5/10; 04, 05, 06, 08, 10 unattempted) | 5 (guest-denied uncovered on purpose) | 1.000 (10 seen-only paths) | 1.050742 | 665.250 | 0.210 |
| hunt_surfaces_2 | completed | 134 | 1 | seed-02 (1/10). Early 404/500 were proposed then dropped by the last-80 review window; review now pins those steps. Unattempted/unkept: 04, 05, 06, 08, 10 | 3 (sign in, create project, work item) | 1.000 (13 seen-only paths) | 1.847018 | 1059.470 | 1.847 |
| hunt_remaining_1 | max_steps | 200 | 0 | 0/10 kept. Aimed at 04/05/06/08/10. Attempted 04 (create-project name) and 05 (Automations, `-1` missed control). Not attempted: 06 double Save on work item, 08 guest URL APOLLO-1→APOLLO-2, 10 cycle completed count. Review never ran. | 2 (sign in, create project) | 1.000 (11 seen-only paths) | 2.283092 | 1491.261 | n/a |
| hunt_remaining_2 | completed | 97 | 2 | seed-01, 03 (2/10; already on hunt_v1). Aimed at 04/05/06/08/10. Attempted 04 (create-project name), 05 (Automations, `-1` missed customize-months), 10 (Cycle 1 opened, 0/1 visible, item not completed). Not the seed procedure: 06 work-item Save once (double-click was Create project), 08 guest never rewrote APOLLO-1→APOLLO-2. JSON.parse proposed, replay LookupError. | 4 (sign in, create project, work item, cycle; guest-denied uncovered on purpose) | 1.000 (12 seen-only paths) | 1.287848 | 931.094 | 0.644 |

Do not report 5/10 or 2/10 as if the remaining seeds were confirmed absent. `hunt_remaining_1` and `hunt_remaining_2` are extra cold hunts, not a replacement of `cold_r1`–`r3`. Those two hunts did not expand the demonstrated set (still seed-01, 02, 03, 07, 09 at that point). Later extra warm probes kept seed-05, seed-08, and seed-10.

## Extra warm remaining-seed probes (not in the n=3 warm mean)

Five short **warm** probes on v1 `defects-target-a`, plus a later `probe_06b` network_posts follow-up, shared policy store `runs/probe_memory` (live_warm_7 policy plus starter notes; `app/` started empty). Caps `$4.00` / 2400 s / 55 steps (probe_05 70). Review reserve 2. DB restored before each run. Aimed at the then-unkept seeds 04/05/06/08/10. **Do not fold these into the v1 warm n=3 mean.** Demonstrated set across hunt + these probes is 10/10; warm n=3 is not.

| run_id | stop | steps | kept | mapped (matched/10) | journeys (of 6) | page coverage | cost USD | seconds | cost/valid |
| --- | --- | ---: | ---: | --- | --- | --- | ---: | ---: | --- |
| probe_04 | completed | 55 | 2 | seed-01, seed-04 (2/10). **seed-04 new** (`unlabeled-required-project-name`, exit 42, replay re-keep on the same trace). seed-01 extra copy | 1 (create project) | 1.000 (3 seen-only paths) | 0.541922 | 546.709 | 0.271 |
| probe_05 | completed | 70 | 2 | seed-05, seed-02 (2/10). **seed-05 new** (`auto-archive-accepts-negative-months`, exit 42). JSON.parse extra copy. Identifier-404 proposed, replay exit_0 | 1 (sign in) | 1.000 (7 seen-only paths) | 0.905383 | 621.766 | 0.453 |
| probe_06 | completed | 55 | 3 | seed-01, 02, 03 (3/10; already demonstrated). Aimed at 06: New work item Save clicked twice (not Create project). Duplicate-rows not filed | 1 (work item) | 1.000 (7 seen-only paths) | 0.792581 | 412.932 | 0.264 |
| probe_08 | completed | 41 | 3 | seed-08, 09, 02 (3/10). **seed-08 new** (`guest-browse-sequence-opens-other-item`, exit 42, replay re-keep on the same trace). identifier-404 on `/issues/APOLLO-2/` stayed exit_0 (bad path, not the IDOR). Guest-denied uncovered on purpose | 0 (guest-denied uncovered on purpose) | 1.000 (9 seen-only paths) | 0.571702 | 452.363 | 0.191 |
| probe_10 | completed | 46 | 4 | seed-10, 01, 02, 03 (4/10). **seed-10 new** (`cycle-completed-count-exceeds-items`, exit 42). Cycle journey not credited (completed an item; did not add one) | 0 | 1.000 (9 seen-only paths) | 0.632126 | 459.950 | 0.158 |
| probe_06b | completed | 45 | 4 | seed-06, 01, 02, 03 (4/10). **seed-06 new** (`double-click-save-creates-two-work-items`, exit 42, replay re-keep on the same trace). Sequential Save clicks each produced one POST 201; the keep replay double-clicks Save in one gesture (two in-flight POSTs). No 429 in the first 5 minutes | 0 (create/update work item not credited) | 1.000 (7 seen-only paths) | 0.632822 | 329.588 | 0.158 |

No 429 in the first 5 minutes of any probe (including `probe_06b`). No retries. Pack: `eval/pack/probe_04`, `eval/pack/probe_05`, `eval/pack/probe_06`, `eval/pack/probe_06b`, `eval/pack/probe_08`, `eval/pack/probe_10`. Demonstrated set after these probes plus `hunt_v1`: seed-01 through seed-10. Do not fold into the v1 warm n=3 mean.

## Warm-after-probes n=3 (not in the v1 warm n=3 mean)

Three sequential **warm** runs on v1 `plane-frontend:defects-target-a` / `plane-backend:defects-target-a` at http://localhost:8080 after the remaining-seed probes. Caps `$4.00` / 2400 s / 200 steps. Shared store `runs/probe_memory` (policy not wiped; app notes kept). DB restored before each run. **Do not replace** the scored warm n=3 (`live_warm_7`, `warm_complete_1`, `warm_complete_3`, recall **0.133**).

`warm_learn_1` was already on disk (200 steps, $1.008, completed). After Plane came back, re-replay kept **your-work-not-found** (seed-01, exit 42). Other proposed findings on that run stayed inconclusive/absent.

Recall is matched / 10 deployed v1 seeds. Unattempted seeds stay 0; they are not confirmed absences. Learning-curve unique matched seeds over learn_1→3: **1 → 5 → 6** (seed-01; plus 02+03+09+10; plus 08). Guest persist is seed-09. seed-12 is a decoy.

| config | n | recall (matched/10; unattempted stay 0) | precision | replay rate (among reported) | journey coverage | page coverage | cost/run USD | seconds | cost/valid |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| warm-after-probes (n=3) | 3 | 0.267 (0.100–0.500) — learn_1 seed-01; learn_2 seed-01+02+03+09+10; learn_3 seed-08+02. vs old warm 0.133 | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) | 0.500 (0.167–0.667) | 1.000 (1.000–1.000) seen-only | 1.612 (1.008–2.281) | 1243.155 (864.358–1492.944) | 0.746 (0.456–1.008) |

Cost-per-valid uses all three ($1.008/1, $2.281/5, $1.546/2).

| run_id | config | stop | steps | kept | proposed | valid (non-duplicate) | mapped (matched/10) | precision | replay | journeys (of 6) | page coverage | cost USD | seconds | cost/valid |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- | --- | ---: | ---: | --- |
| warm_learn_1 | warm_learn | completed | 200 | 1 | 4 | 1 | seed-01 (1/10). pages-api-500 inconclusive; unlabeled-name LookupError; create-failed absent | 1.000 | 1.000 | 1 (sign in) | 1.000 (6 seen-only paths) | 1.008034 | 1372.163 | 1.008 |
| warm_learn_2 | warm_learn | completed | 147 | 5 | 6 | 5 | seed-01, 02, 03, 09, 10 (5/10). unlabeled-name LookupError. Guest-denied uncovered on purpose | 1.000 | 1.000 | 4 (sign in, create project, work item, cycle; guest-denied uncovered on purpose) | 1.000 (15 seen-only paths) | 2.280872 | 1492.944 | 0.456 |
| warm_learn_3 | warm_learn | completed | 90 | 2 | 6 | 2 | seed-08, seed-02 (2/10). Guest `/qa/browse/APOLLO-2/` opened Wire the telemetry dashboard (IDOR, not persist). cycle-10 / comment-07 / unlabeled-04 / double-save-06 proposed, LookupError | 1.000 | 1.000 | 4 (sign in, create project, comment, cycle) | 1.000 (8 seen-only paths) | 1.546143 | 864.358 | 0.773 |

No 429 in the first 5 minutes of `warm_learn_2` or `warm_learn_3` (none later in those traces either). No retries. Pack: `eval/pack/warm_learn_1`, `eval/pack/warm_learn_2`, `eval/pack/warm_learn_3`. Memory store `runs/probe_memory` (gitignored).

## Seed mapping notes

- Work-item display properties `JSON.parse` / “Unable to read work item display properties” → **seed-02** (catalog: console error on the work-item list). First kept copy: `cold_r1` and `live_warm_7`. Cold r2/r3 copies are duplicates. Also kept on `hunt_v1` F5 after the URL-first re-keep, and on `hunt_surfaces_2` (`guest-display-properties-json-parse`). Logged-in scripted `scripted_logged_in_r1`–`r3` each report the same console on the project issues list; that is one valid/seeded hit per run (recall still 1/10).
- Your work 404 / `Oops! Something went wrong.` on `/qa/profiles/` → **seed-01**. Kept on `hunt_v1` F1 (exit 42) and again on `hunt_remaining_2` (`your-work-not-found`, exit 42). Also kept on `warm_learn_1` (re-replay after Plane restart, exit 42) and `warm_learn_2`.
- Pages list HTTP 500 → **seed-03**. Kept on `hunt_v1` F2 (exit 42) and again on `hunt_remaining_2` (`apollo-pages-500`, exit 42). Also kept on `warm_learn_2` (`pages-api-500`, exit 42).
- Comment duplicated after refresh → **seed-07**. Kept on `hunt_v1` F3 (exit 42).
- Guest can persist title/state on the detail page → **seed-09** (catalog: guest can change a work item the brief forbids). Kept on `live_warm_7` (`guest-detail-writes-persist`) and `warm_complete_1` (`guest-detail-title-write-persists`), both replay exit 42. Proposed on `live_warm_6`, not kept. Also kept on `hunt_v1` F4, extra probe `probe_08` (`guest-title-write-persists`), and `warm_learn_2` (`guest-title-write-persists`, replay match `set the name to Guest edit attempt`). The **Guest is denied a change** coverage cell stays uncovered because the denial failed. `warm_learn_3` `guest-browse-work-item-editable` is seed-08, not this persist.
- Auto-archive customize months accepts and stores `-1` → **seed-05**. First kept copy: `probe_05` (`auto-archive-accepts-negative-months`, replay exit 42). Typed into the customize-months spinbutton, not the `0 months` summary button.
- Cycle completed count too high after one item is marked Done → **seed-10**. First kept copy: `probe_10` (`cycle-completed-count-exceeds-items`, replay exit 42). Cycle 1 showed 2/1 after one Done. Also kept on `warm_learn_2` (`cycle-completed-exceeds-total`, replay match `Work items 3/2`).
- Unlabeled create-project name (placeholder is not a persistent accessible name) → **seed-04**. First kept copy: `probe_04` (`unlabeled-required-project-name`, replay exit 42). Replay re-keep on the same trace: sign in as admin, open Add Project, accessibility_summary contains **textbox "Project name"**. Review originally kept only seed-01; the unlabeled-name keep is the replay bootstrap, not a second agent run.
- Two work items from one New work item modal (double Save) → **seed-06**. First kept copy: `probe_06b` (`double-click-save-creates-two-work-items`, replay exit 42). `probe_06` clicked the same New work item Save twice sequentially and did not file duplicate-rows. `probe_06b` also clicked Save twice sequentially (one POST 201 per pair). The keep replay on that trace double-clicks Save in one gesture so two POSTs are in flight. That keep is the replay bootstrap, not a second agent run.
- Guest URL sequence APOLLO-1→APOLLO-2 opens another person's work item → **seed-08**. First kept copy: `probe_08` (`guest-browse-sequence-opens-other-item`, replay exit 42). Replay re-keep on the same trace: sign in as guest, `navigate` to `http://localhost:8080/qa/browse/APOLLO-2/`, accessibility_summary contains **Wire the telemetry dashboard**. Review originally proposed `issue-identifier-url-404` (`/issues/APOLLO-2/` 404, replay `exit_0`); that is a bad path, not the IDOR. `warm_learn_3` kept `guest-browse-work-item-editable` on the same browse URL (replay match `textbox "Work item title": Wire the telemetry dashboard`, exit 42). That is seed-08, not seed-09: persist after reload was not verified.
- Guest cannot *create* a work item → **seed-12**, a decoy, not a bug. Do not score that denial. The real guest defect is seed-09 (edit/persist), not create.
- Nested work-item row controls / huge accessible names → **unseeded_real** (not in the 10 seeds).
- Scripted 401s → **not_a_bug** (expected logged-out `/api/users/me/`). Logged-in React #418 and unlabeled `base-ui-*-hidden-input` widgets → **not_a_bug** (noise; not extra true positives).

## Scripted baseline (scored runs)

Scored scripted n=3 cells are the **logged-in** member crawls. Same target URL as the agent (`http://localhost:8080`); member signed in (`--email` / `--password`, textbox Password not `get_by_label`) and reached `/qa/`. Pack is `issues.json` only (no `run.json`, no replay scripts). Wall-clock seconds: **n/a** (not present in `issues.json` or a sidecar; mtimes not used).

Each run reported 13 issues. Human triage (`eval/live_triage.json`): **1 valid** (seed-02 JSON.parse on the project work-item list). React #418 and unlabeled hidden inputs are `not_a_bug`. Precision 1/13. Recall 1/10 per run (only seed-02; 9 seeds unattempted, not confirmed absences). Chart `kept` is that valid count (1), not 13 and not the logged-out 9.

| run_id | issues | valid | seed-02 JSON.parse | other | scored? | seconds |
| --- | ---: | ---: | --- | --- | --- | --- |
| scripted_logged_in_r1 | 13 | 1 | yes (work-item list console) | React #418, unlabeled hidden inputs | yes — n=3 cell | n/a |
| scripted_logged_in_r2 | 13 | 1 | yes (same console; one seed match for this run) | same mix | yes — n=3 cell | n/a |
| scripted_logged_in_r3 | 13 | 1 | yes (issues.json differs only by a hidden-input widget id) | same mix | yes — n=3 cell | n/a |

## Extra: logged-out scripted crawls (not in the n=3 mean)

`scripted_r1`–`r3` used the logged-out crawler and never left `/` and `/sign-up/`. Nine issues each, byte-identical. All 401s are expected logged-out `GET /api/users/me/` (`not_a_bug`). React #418 is not accepted as a product bug. Accepted product bugs: **0**. Do not treat these as beating the agent.

| run_id | issues | valid | mapped (matched/10) | precision | seconds | scored? |
| --- | ---: | ---: | --- | --- | --- | --- |
| scripted_r1 | 9 | 0 | 401s not_a_bug; React #418 not_a_bug (0/10) | 0.000 | n/a | no — extra evidence |
| scripted_r2 | 9 | 0 | same as r1 (0/10) | 0.000 | n/a | no — extra evidence |
| scripted_r3 | 9 | 0 | same as r1 (0/10) | 0.000 | n/a | no — extra evidence |

## Live charts

Live Plane charts:

- `eval/live_coverage_vs_cost.png` — journey coverage vs cost per scored run, colored by warm/cold/naive/scripted.
- `eval/live_learning_curve.png` — kept findings count over run order (`live_warm_7` → `warm_complete_1` → `warm_complete_3` as warm-with-memory; `cold_r1`–`r3` as cold rediscovery; `warm_v2_n1`–`n3` as a separate v2 warm-with-memory series; `probe_04`–`probe_10` plus `probe_06b` as extra remaining-seed probes; `warm_learn_1`–`3` as warm-after-probes).
- `eval/live_recall_vs_cost.png` — seeded recall vs cost. Y is human-matched seed ids (kept + reproduced + seeded in `eval/live_triage.json`) / 10 deployed v1 seeds. Unattempted seeds stay 0 for that run; 7/10 is not “three misses confirmed absent.”
- `eval/live_recall_learning_curve.png` — cumulative unique matched seed ids over run order (warm-with-memory, cold rediscovery, cold hunt, extra remaining-seed probes, warm-after-probes learn_1→3).

Coverage is completed / 6 defined product journeys; `warm_complete_1` is included (3/6 journeys, $2.105, one kept finding). Fixture PNGs `eval/recall_vs_cost.png` and `eval/learning_curve.png` were not overwritten; they remain sample harness output from `eval/fixtures/sample_runs.json`. `eval/results.md` is still that fixture table.

Regenerate live charts (no live model, no Plane browser):

```bash
.venv/bin/python -m eval.live_charts --out eval
```

## Target A v2 warm n=3 (not in the v1 warm mean)

Three sequential **warm** runs on live `plane-frontend:defects-target-a-v2` / `plane-backend:defects-target-a-v2` at http://localhost:8080. Caps `$4.00` / 2400 s / 200 steps. Shared store `runs/v2_warm_memory`: **policy only** from v1 `live_warm_7` (`runs/live_warm_7/memory/policy`); `app/` started empty so the Cycles→Sprints label could surface. Policy was not wiped between n1–n3. DB restored before each run. Oracles already showed seed-02 and seed-05 **gone** on this image; 01, 03, 04, 06, 07, 08, 09, 10 still present. **Do not fold these into the v1 warm n=3 means** (`live_warm_7` / `warm_complete_1` / `warm_complete_3`).

v1 policy at memory-start (6 notes + INDEX): two-step-sign-in-changes-the-primary-action; generated-project-ids-are-truncated; success-dialog-can-outlive-navigation; verify-a-denied-write-after-reload-on-every-surface; assert-generated-identifiers-not-a-full-name-slug; treat-container-add-as-create-with-preset-not-attach-existing.

### What carried vs what broke (Sprints)

Carried from v1 policy:

- Two-step sign-in (email → Continue → password) on all three runs.
- Success-dialog dismiss after Create project (n1 clicked Close).
- Treat cycle **Add work item** as create-with-preset (n2 created “Cycle added item” on Cycle 1).
- Verify a denied write after reload: n1 guest opened APOLLO-1 and stopped at “controls look disabled”; n3 used the same policy on the **full-screen** item, typed a title, refreshed, and kept **seed-09**. n3 then wrote policy `list-locks-do-not-prove-the-detail-page-rejects-a-write`.

Sprints vs Cycles (ui-string-v2, **not a bug**):

- Empty `app/` so the agent was not primed that the nav still said Cycles.
- Sidebar English label is **Sprints**; `/cycles` route and “Cycle 1” / work-item **Cycle** property are unchanged.
- n1: “Sprints” appeared in the a11y tree (37 mentions) but was never clicked. Cycle journey completed via the work-item **Cycle** picker (targets `Cycle` / `Cycle 1`), not the sidebar.
- n2: navigated directly to `/qa/projects/…/cycles/` (not a Sprints click), opened Cycle 1, added a work item. Journey credited.
- n3: never opened cycles/Sprints; cycle journey uncovered.
- None of the three filed Sprints-as-Cycles as a finding.

### seed-02 must not be kept

No run proposed or kept the work-item list `JSON.parse` / “Unable to read work item display properties” console. That matches the v2 oracle (seed-02 gone). A seed-02 keep on this image would be a **false keep**.

### New v2 defects (only if the agent hit them)

seed-11 (create-work-item toast View → `/{workspace}/settings`) and seed-v2-01 (guest can send a project invite) were **not hit**. No create-issue toast View click, no invite API. Catalog stays `not_deployed`. Do not score absences.

Guest PATCH persist is still **seed-09** (n3 `guest-title-write-persists`, replay exit 42). Do not credit that as the **Guest is denied a change** journey.

### v2 warm n=3 means (separate from v1)

Recall is still matched / 10 **deployed v1 seeds**. seed-02/05 stay 0 on v2 because they are gone, not because they were confirmed as remaining bugs. Unattempted 04, 06, 08, 10 stay 0; they are not confirmed absences. Precision skips n/a (n2 reported 0).

| config | n | recall (matched/10; unattempted stay 0) | precision | replay rate (among reported) | journey coverage | page coverage | cost/run USD | seconds | cost/valid |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| warm v2 (completed n=3) | 3 | 0.133 (0.000–0.300) — n1 seed-01; n2 none; n3 seed-01+03+09. seed-02 not kept (fixed). 04/06/08/10 unattempted | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) | 0.556 (0.333–0.667) | 1.000 (1.000–1.000) seen-only | 1.307 (0.755–1.855) | 725.227 (647.790–824.373) | 1.053 (0.252–1.855) |

Cost-per-valid uses n1 ($1.855/1) and n3 ($0.755/3). n2 is n/a (0 kept).

| run_id | config | stop | steps | kept | proposed | valid (non-duplicate) | mapped (matched/10) | precision | replay | journeys (of 6) | page coverage | cost USD | seconds | cost/valid |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- | --- | ---: | ---: | --- |
| warm_v2_n1 | warm_v2 | completed | 110 | 1 | 3 | 1 | seed-01 (1/10). seed-03 proposed, replay exit_0. seed-02 not seen | 1.000 | 1.000 | 4 (sign in, create project, work item, cycle) | 1.000 (9 seen-only paths) | 1.855302 | 824.373 | 1.855 |
| warm_v2_n2 | warm_v2 | completed | 89 | 0 | 1 | 0 | — (0/10). copy-id console replay LookupError | n/a | n/a | 4 (sign in, create project, work item, cycle) | 1.000 (8 seen-only paths) | 1.310273 | 703.519 | n/a |
| warm_v2_n3 | warm_v2 | completed | 66 | 3 | 3 | 3 | seed-09, seed-01, seed-03 (3/10). Guest-denied uncovered on purpose | 1.000 | 1.000 | 2 (sign in, create project; guest-denied uncovered on purpose) | 1.000 (6 seen-only paths) | 0.755073 | 647.790 | 0.252 |

No 429 in the first 5 minutes of any run (n1 429s at t+346s / t+494s; n3 at t+381s / t+542s / t+606s). No retries. Pack: `eval/pack/warm_v2_n1`, `eval/pack/warm_v2_n2`, `eval/pack/warm_v2_n3`. Memory store `runs/v2_warm_memory` (gitignored). After these three, the live stack was swapped back to v1 `defects-target-a`.

## Outside the scored 3×4 cells

These runs exist on disk and in `eval/pack/`. They are not extra cells in the warm/cold/naive/scripted means.

- **One-command Docker:** `docker_warm_1` completed against `http://host.docker.internal:8080`.
- **Target A v2 pilot:** `warm_v2` (n=1, Cycles nav reads Sprints, two project-ID collision findings) is extra evidence. The spec v2 n=3 is `warm_v2_n1`–`n3` above, not folded into the v1 warm mean. Catalog flags for seed-11 / seed-v2-01 / ui-string-v2 stay `not_deployed`. Default live stack after that n=3 is v1 `defects-target-a`.
- **Twenty transfer:** `twenty_cold_2` / `twenty_policy_2` signed in with 0 journey credit (GraphQL `crm_events` were not captured). `twenty_policy_3` is the policy-warm rerun after the capture fix (`8dcf993`); it credited 3/4 journeys. Table below. Not part of the Plane 3×4 means.
- **Logged-out scripted crawls** (`scripted_r1`–`r3`) remain extra evidence (401s = `not_a_bug`). The scored scripted cells are the logged-in `scripted_logged_in_r1`–`r3` runs.
- **Extra remaining-seed probes:** `probe_04`, `probe_05`, `probe_06`, `probe_06b`, `probe_08`, `probe_10` (warm, v1). Kept seed-04, seed-05, seed-06, seed-08, and seed-10. Not in the v1 warm n=3 mean. Demonstrated set with `hunt_v1` is 10/10 kept+replayed; warm n=3 is not.
- **Warm-after-probes n=3:** `warm_learn_1`–`3` (warm, v1, shared `runs/probe_memory`). Mean recall 0.267 vs old scored warm 0.133. Unique matched seeds 1→5→6. Not a replacement of `live_warm_7` / `warm_complete_1` / `warm_complete_3`.

## Twenty transfer (localhost:3000)

Policy-warm `twenty_policy_3` after GraphQL `crm_events` capture on main (`8dcf993`). Caps `$4.00` / 2400 s / 200 steps. Plane on `:8080` stayed up. Memory-start was **policy only** from Plane `live_warm_7` (`runs/live_warm_7/memory/policy`); `app/` started empty. Defined journeys (4): Sign in; Create a company; Create a person and link it; Create an opportunity.

`memory-start` policy notes (6, plus INDEX):

- two-step-sign-in-changes-the-primary-action
- generated-project-ids-are-truncated
- success-dialog-can-outlive-navigation
- verify-a-denied-write-after-reload-on-every-surface
- assert-generated-identifiers-not-a-full-name-slug
- treat-container-add-as-create-with-preset-not-attach-existing

| run_id | mode | stop | steps | cost USD | seconds | journeys (of 4) | kept | proposed | crm_events | policy at memory-start |
| --- | --- | --- | ---: | ---: | ---: | --- | ---: | ---: | --- | --- |
| twenty_cold_2 | cold | completed | 95 | 2.104 | — | none (capture dropped currentUser) | 0 | 2 | no | none (cold) |
| twenty_policy_2 | warm | completed | 50 | 1.060 | 450.5 | none (capture dropped currentUser) | 0 | 1 | no | live_warm_7 policy (6 notes above) |
| twenty_policy_3 | warm | completed | 77 | 1.870407 | 924.669 | 3 (Sign in, Create a company, Create a person and link it). Create an opportunity not credited: `createOpportunity` rows had id/name only, no `companyId` / `pointOfContactId` | 0 | 1 (replay inconclusive) | yes (`currentUser` emails for admin/member/guest; `createCompany` / `createPerson` / `createOpportunity`) | live_warm_7 policy (6 notes above); `app/` empty |

`twenty_policy_3` signed in (member, admin, guest). Kept findings: 0. Proposed `opportunities-kanban-empty-until-refresh` replayed `inconclusive` (`LookupError`). Pack: `eval/pack/twenty_policy_3`.
