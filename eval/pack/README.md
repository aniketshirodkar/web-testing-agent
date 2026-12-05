# Eval pack

Redacted traces, findings, summaries, memory snapshots, and a screenshot subset for the scored Plane runs. This tree is the private-repo copy of deliverable 3 so those artifacts are not empty.

Source on disk: `/Users/aniketshirodkar/web-testing-agent/runs/`. Passwords matching the trial patterns are replaced with `REDACTED` via `redact.py`. Typed password fields in JSONL are blanked the same way. Emails are kept. `${WTA_PASSWORD_…}` placeholders are left as-is.

## What is here

- `live_warm_5`–`7`, `cold_r1`–`r3`, `warm_r1`–`r3`, `naive_r1`–`r3`: `trace.jsonl`, `summary.md`, `run.json`, `findings.json`, `proposed-findings.json`, `replay-results.json`, redacted `replays/*.py` when present, and `memory/` plus `memory-start/` markdown (no `.before` files).
- `warm_complete_1`, `warm_complete_3`
- `hunt_v1` (cold surface hunt; kept seed-01, 02, 03, 07, 09 after URL-first replay)
- `hunt_surfaces_2` (later cold hunt; kept seed-02 only)
- `docker_warm_1` (one-command container run)
- `warm_v2` (Target A v2, Cycles→Sprints)
- `twenty_cold_2`, `twenty_policy_2` (signed in to companies/people)
- `scripted_logged_in_r1`–`r3`: member crawler `issues.json` only (extra evidence, not the scored scripted cells).
- `scripted_r1`–`r3`: logged-out crawler `issues.json` only (no agent trace).
- `notes/`: `eval_matrix_notes.md`, `naive_notes.md`, `scripted_triage.md`, `twenty_notes.md`.
- Screenshots: runs with kept findings (`live_warm_7`, `cold_r1`, `cold_r2`, `cold_r3`, `warm_complete_1`, `hunt_v1`, `hunt_surfaces_2`). Each of those has the PNGs named in `findings.json` `evidence.screenshot_paths`, plus the first and last shot. Runs with 0 findings have no `shots/`.

Rebuild from the source runs directory:

```bash
python3 eval/pack/redact.py --source /Users/aniketshirodkar/web-testing-agent/runs
```

## Scores vs fixture

`eval/results.md` is still a fixture (harness output from `eval/fixtures/sample_runs.json`, not Plane). Live numbers from these on-disk runs are in `eval/live_results.md`.

## Viewer

The pack has a screenshot subset. For full shots, serve the repo and point the viewer at the original `runs/` folder:

```bash
python3 -m http.server 8765
```

Open http://localhost:8765/viewer/ and load a folder under `runs/<id>/` (the directory that contains `trace.jsonl` and `shots/`).
