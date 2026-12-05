# QA summary

- Run: `live_warm_7`
- Stop: completed (complete). The run finished every phase.
- Steps: 109 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in, Create and update a work item, Comment, Add a work item to a cycle
- Journeys not covered: Create a project, Guest is denied a change

## Top findings

Kept because each replay observed the reported symptom.

1. **critical** — Guest can change work item title and state on the detail page (`guest-detail-writes-persist`, confidence 0.96, role guest)
   - Expected: A project guest can open Apollo work items but cannot save title, description, or state changes.
   - Actual: List-row state, priority, dates, assignees, modules, cycle, and labels are disabled, and New work item is disabled. The detail page still exposes an editable title and a working...
   - Replay: `replays/guest-detail-writes-persist.py`
2. **minor** — Work items list throws a JSON parse error for display properties (`work-item-display-properties-json-error`, confidence 0.86, role admin)
   - Expected: The work items list should load without console errors.
   - Actual: The list rendered, but the console repeatedly logged Unable to read work item display properties SyntaxError: Unexpected end of JSON input. The same error appeared for guest and...
   - Replay: `replays/work-item-display-properties-json-error.py`

## Cost

- Spent: $1.727464
- Remaining: $2.272536
- Cap: $4.00
- Worst-case estimate before the next call: $1.166896

## Cost by phase

- plan: $0.002977
- explore: $0.006591
- journey: $1.316426
- adversarial: $0.047916
- review: $0.179630
- report: $0.173924

## Cost by model

- grok-4.3: $1.373910
- grok-4.6: $0.179630
- grok-4.7: $0.173924

## What to test next

- Comment: type text, submit, reload, and confirm it remains; check whether a guest can enable Comment
- Guest denial on description, priority, dates, assignees, labels, cycle, and modules on the detail page, then reload and read activity
- Add an existing non-cycle work item to Cycle 1 and confirm the cycle list and progress counts
- New work item opened from the Apollo issues page defaults to Apollo, not the last created project
- Member join and visibility for a public project created by an admin; add or remove a module
