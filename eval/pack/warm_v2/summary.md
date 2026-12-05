# QA summary

- Run: `warm_v2`
- Stop: completed (complete). The run finished every phase.
- Steps: 57 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in
- Journeys not covered: Create a project, Create and update a work item, Comment, Add a work item to a cycle, Guest is denied a change

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Auto-generated project IDs truncate and collide for similar names (`project-id-autofill-collision`, confidence 0.93, role member)
   - Expected: Each new project gets a unique identifier, or the form blocks submit with an inline unique-ID correction. Auto-fill should not reuse an existing ID, and the control should match...
   - Actual: Both Trial Project and Trial Project 2 auto-fill Project ID as TrialProje (10 characters). Saving the second project returns 400 and shows Error! The project identifier is alrea...
   - Replay: `replays/project-id-autofill-collision.py`
2. **major** — After a project-ID conflict, create controls become unreachable (`create-project-retry-dead-end`, confidence 0.78, role member)
   - Expected: The create dialog stays editable so the identifier can be changed, or it closes cleanly and Create new project remains available to retry.
   - Actual: The alert Error! The project identifier is already taken. appears, then Project ID, Cancel, and Create new project cannot be targeted. Create new project is missing from the exp...
   - Replay: `replays/create-project-retry-dead-end.py`

## Cost

- Spent: $0.573107
- Remaining: $3.426893
- Cap: $4.00
- Worst-case estimate before the next call: $0.253634

## Cost by phase

- plan: $0.000769
- explore: $0.003791
- journey: $0.398462
- adversarial: $0.031382
- review: $0.070892
- report: $0.067812

## Cost by model

- grok-4.3: $0.434403
- grok-4.6: $0.070892
- grok-4.7: $0.067812

## What to test next

- Add a comment on a work item and confirm it remains after reload
- Reopen a work item, change title, description, and state, and confirm on a fresh load
- Attach an existing work item to Cycle 1, not only create a new item with the cycle preset
- As guest, open a work item from the row link and try title, description, and state; reload and check activity
- Retry project create after a truncated identifier collision by setting a unique ID and confirming it in the list
- Check guest comment permission and whether Modules are reachable only to members
