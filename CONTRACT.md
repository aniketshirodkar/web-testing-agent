# Shared contract

Locked target, caps, and trace shape. The directory table below is historical piece ownership from the parallel build; those branches have been merged.

## Target

- App: Plane v1.5.1 at http://localhost:8080
- Source snapshot: /Users/aniketshirodkar/plane (private GitHub repo aniketshirodkar/plane)
- Runtime, secrets, and database dumps: /Users/aniketshirodkar/plane-selfhost (not in git)
- Default live web and api containers are `plane-frontend:defects-target-a` and `plane-backend:defects-target-a`. Worker, beat-worker, and migrator stay on the official v1.5.1 backend image. v2 images exist and can be swapped for a pilot; scored v1 runs use the v1 tags.

## Caps

- Budget per run: 4.00 USD
- Time cap: 40 minutes
- Provider: xAI, OpenAI-compatible base URL https://api.x.ai/v1
- Model key is the runtime environment variable `XAI_API_KEY`. The image build does not bake it in. Pass `-e XAI_API_KEY` at `docker run`.
- Action model: grok-4.3. Review: grok-4.6. Closing report: grok-4.7.

## Roles and journeys

Roles: admin, member, guest. Account rows are in `brief/product-brief.md`.

Journeys: sign in, create a project, create and update a work item, comment, add it to a cycle, guest is denied a change.

The guest-denied cell is a defined product journey. A guest write that persists is seed-09, a finding, not credit for that cell. seed-12 (guest cannot create) is a decoy.

## Trace

One JSONL file per run, one object per line. Required keys: run_id, step, ts, phase, intent, action, observation, model_call, budget_remaining_usd, outcome, finding_ids.

Phases: plan, explore, journey, adversarial, review, report.

Action types: click, type, select, navigate, back, refresh, new_tab, switch_tab, wait, none.

action is {"type", "target", "value"}. observation is {"url", "status", "screenshot", "console_errors", "failed_requests"}. model_call is {"model", "input_tokens", "cached_input_tokens", "output_tokens", "cost_usd", "latency_ms"}.

## Historical directory ownership

| Piece | Directory |
| --- | --- |
| Target setup | brief/, target/ |
| Seeds | seeds/ |
| Trace and viewer | agent/trace/, viewer/, schema/ |
| Browser | agent/browser/ |
| Agent loop | agent/loop/, agent/findings/ |
| Memory | agent/memory/ |
| Baselines and eval | baselines/, eval/ |

This table recorded who owned which tree during the parallel build. It is not a current edit lock.
