# Evaluation pack

This directory is the set of runs the README reports. Passwords are replaced with `REDACTED` by `eval/pack/redact.py`. Each run has:

- `trace.jsonl`, one step per line
- `findings.json` and `replay-results.json`
- `summary.md`, the one-page QA summary
- `run.json`, with cost, journeys, stop reason, and `git_commit`
- `memory-start/` and `memory/`, what the agent knew before and after, plus `memory.diff`
- `replays/` and `shots/` when the run produced them

Open a run in the viewer with `python3 -m http.server 8765` and http://localhost:8765/viewer/, then choose the run folder.

## Scored Target A v1

Twelve runs from commit `c7a914b`. Three cold, three warm, three naive, three scripted. `triage.json` matches kept findings to planted seeds. `python -m eval.score` reads the committed evidence and writes `results.md`, `scores.json`, and the two charts at `eval/recall_vs_cost.png` and `eval/learning_curve.png`. Use `--out <directory>` to write the charts and the `pack/` reports elsewhere.

The "pages seen but not opened" section in these twelve summaries was computed from the saved trace. The runs themselves finished before the summary gained that section.

## Later runs

| run | what it is |
| --- | --- |
| `v2_warm_1` `v2_warm_2` `v2_warm_3` | Warm runs on the v2 images, starting from the v1 policy notes only |
| `twenty_cold_1` `twenty_warm_1` | Twenty CRM, cold and then warm on the Plane policy notes |
| `docker_retest_1` | One warm run of the rebuilt image against v1 |

## Not scored

`archive/` holds runs made before the seed-specific hints were removed from the agent, plus the runs that came before that cleanup. They are kept so the history is visible. They are not in the table or the charts.
