# Archived eval pack (excluded from the reported numbers)

These runs came from earlier versions of the agent and are kept only as history. None of them feed the reported numbers.

From commit `9cea68b` (Dec 4, 20:35 PT) until `43f7e54` (Dec 5), the agent's prompts, phase gates, review checklist, and replay builder named Plane pages and the planted defects directly, for example the guest `/browse/APOLLO-2/` URL, the Automations months field, and double Save on New work item. `eval/starter_policy/` held hand-written memory notes, one per missed seed. Some keeps (`probe_04`, `probe_06b`, `probe_08`, and the `hunt_v1` re-keep) came from replays built after the run. Recall from those runs measures our knowledge of the seeds, not the agent.

Runs that started before `9cea68b` (`live_warm_7`, `cold_r1`–`r3`, `naive_r1`–`r3`, `warm_complete_1`, `warm_complete_3`) did not have that steering, but they ran on older code than the reported runs. They are archived too, so every reported number comes from one commit.

The reported runs are in `eval/pack/` beside this folder. The original description of this pack follows.

---

Redacted traces, findings, summaries, memory snapshots, and a screenshot subset for the scored Plane runs. This tree is the private-repo copy of deliverable 3 so those artifacts are not empty.

Source on disk: `/Users/aniketshirodkar/web-testing-agent/runs/`. Passwords matching the trial patterns are replaced with `REDACTED` via `redact.py`. Typed password fields in JSONL are blanked the same way. Emails are kept. `${WTA_PASSWORD_…}` placeholders are left as-is.

`memory/` and `runs/` at the repo root stay gitignored. This pack is the committed, redacted copy.

## What is here

- `live_warm_5`–`7`, `cold_r1`–`r3`, `warm_r1`–`r3`, `naive_r1`–`r3`: `trace.jsonl`, `summary.md`, `run.json`, `findings.json`, `proposed-findings.json`, `replay-results.json`, redacted `replays/*.py` when present, and `memory/` plus `memory-start/` markdown (no `.before` files).
- `warm_complete_1`, `warm_complete_3` (warm n=3 with `live_warm_7`)
- `hunt_v1` (cold surface hunt; kept seed-01, 02, 03, 07, 09 after URL-first replay re-keep, exit 42 — that keep is the replay bootstrap, not a second agent run)
- `hunt_surfaces_2` (later cold hunt; kept seed-02 only)
- `hunt_remaining_1` (extra cold hunt aimed at 04/05/06/08/10; `max_steps` 200, 0 kept; review never ran)
- `hunt_remaining_2` (extra cold hunt aimed at 04/05/06/08/10; completed 97 steps; kept seed-01 and seed-03, exit 42; 04/05/06/08/10 still unkept at that point)
- `probe_04`, `probe_05`, `probe_06`, `probe_06b`, `probe_08`, `probe_10` (extra warm remaining-seed probes; kept seed-04, 05, 06, 08, and 10; 10/10 demonstrated with hunt_v1; not in the v1 warm n=3 mean). `probe_04` seed-04, `probe_06b` seed-06, and `probe_08` seed-08 are replay re-keeps on the same traces (exit 42), like hunt_v1.
- `docker_warm_1` (one-command container run; completed)
- `warm_v2` (Target A v2 pilot, Cycles→Sprints, two project-ID collision findings)
- `warm_v2_n1`–`n3` (Target A v2 warm n=3, v1 `live_warm_7` policy, empty `app/` at start; not in the v1 warm mean)
- `twenty_cold_2`, `twenty_policy_2` (signed in; 0 journey credit, capture missed currentUser)
- `twenty_policy_3` (policy-warm after crm_events fix; 3/4 journeys: Sign in, Create a company, Create a person and link it; 0 kept)
- `scripted_logged_in_r1`–`r3`: logged-in member crawler `issues.json` only (the scored scripted n=3 cells)
- `scripted_r1`–`r3`: logged-out crawler `issues.json` only (extra evidence; 401s are not_a_bug)
- `notes/`: `eval_matrix_notes.md`, `naive_notes.md`, `scripted_triage.md`, `twenty_notes.md`, `v2_oracle_notes.md`
- Screenshots: runs with kept findings (`live_warm_7`, `cold_r1`, `cold_r2`, `cold_r3`, `warm_complete_1`, `hunt_v1`, `hunt_surfaces_2`, `hunt_remaining_2`, `probe_04`, `probe_05`, `probe_06`, `probe_06b`, `probe_08`, `probe_10`) plus packed `warm_complete_3` / `warm_v2` / `warm_v2_n1` / `warm_v2_n3` shots where present. Each of those has the PNGs named in `findings.json` `evidence.screenshot_paths`, plus the first and last shot. Runs with 0 findings have no `shots/` (`warm_v2_n2`).

Rebuild from the source runs directory:

```bash
python3 eval/pack/redact.py --source /Users/aniketshirodkar/web-testing-agent/runs
```

## Scores vs fixture

`eval/results.md` is a fixture (harness output from `eval/fixtures/sample_runs.json`, not Plane). `eval/recall_vs_cost.png` and `eval/learning_curve.png` come from that same fixture.

Live numbers from these on-disk runs are in `eval/live_results.md`. Live charts are `eval/live_coverage_vs_cost.png` and `eval/live_learning_curve.png`. Do not treat the fixture PNGs as trial measurements.

`python -m eval.matrix --execute` returns `NOT_RUN` by design. Score recorded, triaged runs.

## Viewer

The pack has a screenshot subset. For full shots, serve the repo and point the viewer at the original `runs/` folder:

```bash
python3 -m http.server 8765
```

Open http://localhost:8765/viewer/ and load a folder under `runs/<id>/` (the directory that contains `trace.jsonl` and `shots/`).
