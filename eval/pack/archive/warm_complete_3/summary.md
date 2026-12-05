# QA summary

- Run: `warm_complete_3`
- Stop: completed (complete). The run finished every phase.
- Steps: 64 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item, Add a work item to a cycle
- Journeys not covered: Comment, Guest is denied a change

## Top findings

Kept because each replay observed the reported symptom.

1. **critical** — Guest can save work item title changes on the detail page (`guest-detail-title-write-persists`, confidence 0.96, role guest)
   - Expected: A workspace guest cannot save a title, description, or state change on a work item they did not create. The detail title should stay read-only or the edit should not persist.
   - Actual: The list row locks those fields and New work item is disabled, but the full page still shows an editable Work item title and an enabled State combobox. Typing a new title shows ...
   - Replay: `replays/guest-detail-title-write-persists.py`

## Cost

- Spent: $1.028258
- Remaining: $2.971742
- Cap: $4.00
- Worst-case estimate before the next call: $0.430838

## Cost by phase

- plan: $0.004061
- explore: $0.004111
- journey: $0.742476
- adversarial: $0.024379
- review: $0.128208
- report: $0.125024

## Cost by model

- grok-4.3: $0.775026
- grok-4.6: $0.128208
- grok-4.7: $0.125024

## What to test next

- Attach an existing Apollo work item to Cycle 1 with a picker; cycle Add only opened create-with-preset
- On the full work item page as guest, change description and actually select a new state, then reload and read activity
- Confirm whether a member can open a project the admin created; Trial Project was absent from the member sidebar
- Fresh-load Cycle 1 after a title change; the restored cycle list still showed the old title
- Fill and save a description on create and update; only the title was persisted
- Try a guest comment on a work item the guest did not create
