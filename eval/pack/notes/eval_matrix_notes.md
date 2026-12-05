# Cold vs warm matrix (Plane Target A @ http://localhost:8080)

Three live `--mode cold` runs, then warm runs seeded from `runs/live_warm_7/memory`. Same caps: `$4.00`, 40 minutes, 200 steps (`--live`). `--memory-dir runs/eval_memory` on every run.

Each attempted run: `./target/reset.sh restore`, HTTP 200 on `/`, then:

`.venv/bin/python -m agent.run --mode <cold|warm> --url http://localhost:8080 --live --run-id <id> --out runs/<id> --memory-dir runs/eval_memory`

Cold: wiped `runs/eval_memory` before each of `cold_r1`–`cold_r3` (CLI `--mode cold` also uses a fresh per-run `cold-store`). Warm: copied `runs/live_warm_7/memory` into `runs/eval_memory` after cold_r3, then kept that store across warm runs (no wipe).

| run_id | mode | stop_reason | steps | cost USD | journeys covered | kept findings |
| --- | --- | --- | ---: | ---: | --- | ---: |
| cold_r1 | cold | completed | 100 | 1.576219 | Sign in; Create and update a work item; Add a work item to a cycle | 1 |
| cold_r2 | cold | completed | 116 | 1.649881 | Sign in | 1 |
| cold_r3 | cold | completed | 97 | 1.570352 | Sign in; Create a project; Add a work item to a cycle | 2 |
| warm_r1 | warm | error | 142 | 2.217052 | Sign in; Create and update a work item; Comment; Add a work item to a cycle | 0 |
| warm_r2 | warm | error | 0 | 0.000000 | none | 0 |
| warm_r3 | warm | not run | — | — | — | — |

Notes:

- Caps confirmed in each written `run.json`: `budget_usd` 4.0, `time_cap_s` 2400, `step_cap` 200.
- Runner snapshots `runs/<id>/memory` after every run that started. cold_r1–r3 and warm_r1/r2 have that folder.
- cold_r1 proposed 2, kept 1 (`work-item-display-properties-json-parse`).
- cold_r2 proposed 2, kept 1 (`work-items-display-properties-json-parse`).
- cold_r3 proposed 4, kept 2 (`work-item-display-properties-json-parse`, `work-item-list-nested-interactives`).
- warm_r1 started from the live_warm_7 memory snapshot (19 notes at `memory-start`). It ran 142 steps through review, then the process raised `Connection reset by peer` (`stop_reason` error). 0 proposed, 0 kept.
- warm_r2 failed to start: 0 steps, empty `trace.jsonl`, cost $0, `Connection reset by peer` on the first model call. Matrix stopped here per spec. warm_r3 was not launched.
- Images were not swapped. Nothing in `runs/` or `memory/` was committed or pushed.

## Retry (warm_r2 / warm_r3)

Original matrix stopped after the first `warm_r2` start failure (0 steps). Retry kept `runs/eval_memory` (live_warm_7 seed plus warm_r1). Same restore → HTTP 200 → live warm command. Empty failed `runs/warm_r2` was removed before the retry so the runner could write a new trace. v2 was not swapped. Nothing committed or pushed.

| run_id | mode | stop_reason | steps | cost USD | journeys covered | kept findings |
| --- | --- | --- | ---: | ---: | --- | ---: |
| warm_r2 | warm | error | 2 | 0.007757 | none | 0 |
| warm_r3 | warm | error | 0 | 0.000000 | none | 0 |

- Caps confirmed in both retry `run.json` files: `budget_usd` 4.0, `time_cap_s` 2400, `step_cap` 200.
- Retry `warm_r2` wrote 2 steps (`plan` then `explore`, both `action: none`), 0 proposed, 0 kept, then `Connection reset by peer`. Because `steps>0`, it was not retried again.
- Restore again, then `warm_r3`. First model call failed with `The read operation timed out` (0 steps, empty `trace.jsonl`, cost $0). That is not a connection-reset-after-0-steps failure, so `warm_r3` was not retried.
- Images were not swapped. `runs/eval_memory` was not wiped. Nothing in `runs/` or `memory/` was committed or pushed.

## Retry (warm_complete_1 / warm_complete_2)

Dedicated store `runs/warm_retry_memory` seeded from `runs/live_warm_7/memory` `app/` and `policy/` only (no `.before`). `runs/eval_memory` was left in place. Same restore → HTTP 200 → live warm command. Run ids `warm_r2` / `warm_r3` were not reused. v2 was not swapped. Nothing committed or pushed.

| run_id | mode | stop_reason | steps | cost USD | journeys covered | kept findings |
| --- | --- | --- | ---: | ---: | --- | ---: |
| warm_complete_1 | warm | completed | 133 | 2.104657 | Sign in; Create a project; Create and update a work item | 1 |
| warm_complete_2 | warm | error | 19 | 0.148420 | Sign in | 0 |

- Caps confirmed in both `run.json` files: `budget_usd` 4.0, `time_cap_s` 2400, `step_cap` 200.
- `warm_complete_1` finished every phase (`stop_reason` completed). `findings.json` exists with 1 kept finding (`guest-detail-title-write-persists`); 6 proposed.
- Restore again, then `warm_complete_2` (same `runs/warm_retry_memory`, including notes written by `warm_complete_1`). It ran 19 steps (`plan` and `explore` completed; `journey` started), then the model call returned HTTP 429 resource-exhausted. `findings.json` exists as `[]`. 0 proposed, 0 kept.
- Retry rule was not applied: `stop_reason` error but `steps` 19 (not 0), and the log was not Connection reset / timed out on the first call.
- Images were not swapped. `runs/eval_memory` was not wiped. Nothing in `runs/` or `memory/` was committed or pushed.
