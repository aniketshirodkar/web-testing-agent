# QA summary

- Run: `warm_complete_1`
- Stop: completed (complete). The run finished every phase.
- Steps: 133 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item
- Journeys not covered: Comment, Add a work item to a cycle, Guest is denied a change

## Top findings

Kept because each replay observed the reported symptom.

1. **critical** — Guest can persist title edits on the work item detail page (`guest-detail-title-write-persists`, confidence 0.95, role guest)
   - Expected: A project guest cannot change a work item they did not create. Title should stay read-only or the write should be rejected after reload.
   - Actual: List-row title/state controls are disabled, but the detail title field is editable. The guest save succeeds, reload keeps title Guest cannot change, and activity records QA Gues...
   - Replay: `replays/guest-detail-title-write-persists.py`

## Cost

- Spent: $2.104657
- Remaining: $1.895343
- Cap: $4.00
- Worst-case estimate before the next call: $1.412552

## Cost by phase

- plan: $0.003607
- explore: $0.003689
- journey: $1.615004
- adversarial: $0.051847
- review: $0.218946
- report: $0.211564

## Cost by model

- grok-4.3: $1.674147
- grok-4.6: $0.218946
- grok-4.7: $0.211564

## What to test next

- Sign out, then sign in as the member and confirm the user menu is the member before commenting, creating a project, or changing a work item.
- Attach an existing Apollo item to Cycle 1 with a picker; do not treat cycle Add as attach, because it creates a new item with the cycle preset.
- As guest, try description, priority, dates, assignees, cycle, and module writes on the full work item page, then reload and read the activity log.
- Create a project whose auto-filled ID would collide, edit the ID before save, and confirm whether a 400 is shown in the dialog.
- Add an existing item to module Core, and check whether a guest can change module on the detail page after list controls are disabled.
