# Shared contract

Locked for the parallel build. Change this file only after the pieces are merged.

## Target

- App: Plane v1.5.1 at http://localhost:8080
- Source snapshot: /Users/aniketshirodkar/plane (private GitHub repo aniketshirodkar/plane)
- Runtime, secrets, and database dumps: /Users/aniketshirodkar/plane-selfhost
- The running containers are the official images. Do not rebuild them, stop them, or change their ports.

## Caps

- Budget per run: 4.00 USD
- Time cap: 40 minutes
- Provider: xAI, OpenAI-compatible base URL https://api.x.ai/v1, env var XAI_API_KEY
- No key is configured yet. Code must run without a live model call.

## Roles and journeys

Roles: admin, member, guest.

Journeys: sign in, create a project, create and update a work item, comment, add it to a cycle, guest is denied a change.

## Trace

One JSONL file per run, one object per line. Required keys: run_id, step, ts, phase, intent, action, observation, model_call, budget_remaining_usd, outcome, finding_ids.

Phases: plan, explore, journey, adversarial, review, report.

Action types: click, type, select, navigate, back, refresh, new_tab, switch_tab, wait, none.

action is {"type", "target", "value"}. observation is {"url", "status", "screenshot", "console_errors", "failed_requests"}. model_call is {"model", "input_tokens", "cached_input_tokens", "output_tokens", "cost_usd", "latency_ms"}.

## Who owns which directory

| Piece | Directory |
| --- | --- |
| Target setup | brief/, target/ |
| Seeds | seeds/ |
| Trace and viewer | agent/trace/, viewer/, schema/ |
| Browser | agent/browser/ |
| Agent loop | agent/loop/, agent/findings/ |
| Memory | agent/memory/ |
| Baselines and eval | baselines/, eval/ |

Do not edit README.md, .gitignore, or another piece's directory.
