# Twenty cold vs warm-with-policy (Target @ http://localhost:3000)

One live `--mode cold` run and one live `--mode warm` run with policy-only memory. Same caps as Plane: `$4.00`, 40 minutes, 200 steps (`--live`). Twenty was already up (`GET /healthz` HTTP 200, compose project `twenty` healthy). Plane on `:8080` was left running. No `target/reset.sh`, no Twenty compose down, no commit, no push.

CLI already accepts `--target twenty` and `--brief`. Default brief for `--target twenty` is `targets/twenty/product-brief.md`. No wrapper.

Memory:

- `runs/twenty_memory_cold` — empty (cold CLI still writes `runs/twenty_cold/cold-store` and does not load policy).
- `runs/twenty_memory_policy` — `policy/` copied from `runs/live_warm_7/memory/policy` (7 notes). `app/` started empty.

Each run:

`.venv/bin/python -m agent.run --target twenty --mode <cold|warm> --url http://localhost:3000 --live --run-id <id> --out runs/<id> --memory-dir runs/<store>`

| run_id | mode | memory | stop_reason | steps | cost USD | journeys covered | kept findings | signed in |
| --- | --- | --- | --- | ---: | ---: | --- | ---: | --- |
| twenty_cold | cold | empty `twenty_memory_cold` (store used: `runs/twenty_cold/cold-store`) | error | 11 | 0.023420 | none | 0 | no |
| twenty_policy | warm | policy-only `twenty_memory_policy` | error | 2 | 0.003401 | none | 0 | no |

Notes:

- Caps confirmed in both `run.json` files: `budget_usd` 4.0, `time_cap_s` 2400, `step_cap` 200. Neither run hit the USD or time cap.
- Journeys defined on both: Sign in; Create a company; Create a person and link it; Create an opportunity. Coverage uses Twenty CRM GraphQL events (`agent/loop/twenty.py`). No `crm_events` authenticated the session, so Sign in did not count.
- Both runs only visited `http://localhost:3000/welcome`. 0 proposed findings, 0 kept.
- **twenty_cold** reached the two-step sign-in UI (email → Continue → password → Sign in) as admin. After Sign in, the page stayed on `/welcome`. Next action was `switch_role` to member. Process then raised `Connection reset by peer` (`stop_reason` error). Recorded 64.9s; process wall ~12.5 min (cleanup/hang after the exception).
- **twenty_policy** completed plan and one explore navigate to `/welcome`, then the next model call raised `The read operation timed out`. Never entered credentials. Recorded 133.1s; process wall ~15.7 min.
- Warm `memory-start` had policy only (including `two-step-sign-in-changes-the-primary-action`). That did not get used past the first navigate. The store later wrote one app note: observed `/welcome`, no completed journeys.
- Images were not swapped. `accounts.env` was not committed. Plane v2 was not swapped.

Sign-in: **neither run signed in.** Cold attempted it and did not leave `/welcome`. Policy-only warm never reached the password field. One attempt each; not retried.

## Retry (twenty_cold_2 / twenty_policy_2)

`switch_role` on `/welcome` is blocked. Both later runs **completed** and left `/welcome`:

| run_id | stop | steps | cost USD | signed in | journeys covered | kept |
| --- | --- | ---: | ---: | --- | --- | ---: |
| twenty_cold_2 | completed | 95 | 2.104 | yes (companies, people, opportunities) | none (CRM events did not fire) | 0 |
| twenty_policy_2 | completed | 50 | 1.060 | yes (companies, people) | none | 0 |

Policy-warm used Plane `live_warm_7` policy notes only. It was cheaper and shorter than cold. Coverage still none because Twenty GraphQL `crm_events` did not mark journeys.

## Retry after crm_events fix (twenty_policy_3)

GraphQL capture from `8dcf993` is on main. One policy-warm live run. Memory `runs/twenty_memory_policy_3`: `policy/` copied from `runs/live_warm_7/memory/policy` (6 notes + INDEX), `app/` empty. Plane `:8080` left up.

| run_id | stop | steps | cost USD | seconds | signed in | journeys covered | kept | crm_events |
| --- | --- | ---: | ---: | ---: | --- | --- | ---: | --- |
| twenty_policy_3 | completed | 77 | 1.870407 | 924.669 | yes (admin, member, guest) | Sign in, Create a company, Create a person and link it (3/4) | 0 | yes (`currentUser` with emails; creates) |

Create an opportunity ran (`createOpportunity` id+name for member and admin) but was not credited: rows had no `companyId` / `pointOfContactId`. Proposed kanban-empty finding replayed inconclusive. Caps $4 / 2400 s / 200 steps. Packed to `eval/pack/twenty_policy_3`.
