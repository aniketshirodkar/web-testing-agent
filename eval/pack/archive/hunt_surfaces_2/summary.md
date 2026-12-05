# QA summary

- Run: `hunt_surfaces_2`
- Stop: completed (complete). The run finished every phase.
- Steps: 134 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item
- Journeys not covered: Comment, Add a work item to a cycle, Guest is denied a change

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Guest work item views throw a JSON parse error for display properties (`guest-display-properties-json-parse`, confidence 0.95, role guest)
   - Expected: The work item list and peek view load without JavaScript exceptions.
   - Actual: The guest session logs Unable to read work item display properties SyntaxError: Unexpected end of JSON input while opening Apollo work items. The error persists after refresh.
   - Replay: `replays/guest-display-properties-json-parse.py`

## Cost

- Spent: $1.847018
- Remaining: $2.152982
- Cap: $4.00
- Worst-case estimate before the next call: $1.141952

## Cost by phase

- plan: $0.001267
- explore: $0.264347
- journey: $1.023596
- adversarial: $0.206546
- review: $0.180018
- report: $0.171244

## Cost by model

- grok-4.3: $1.495756
- grok-4.6: $0.180018
- grok-4.7: $0.171244

## What to test next

- Comment: open a work item from its title, not the row state control, add a comment, reload, and confirm it remains
- Add an existing work item that is not already in Cycle 1, then confirm it is listed on the cycle after refresh
- Guest denial: try to change title and description and submit a comment on a work item the guest did not create, and confirm nothing saves
- Project create after identifier collision: set a unique Project ID when the auto-truncated ID is taken, resubmit, and confirm the dialog leaves the stuck Creating state
- Work-item list row: confirm a title click opens detail while the nested state combobox does not trap the row or leave a dead search dialog
- Guest work-item list: reproduce the display-properties JSON parse error and check whether layout or filters break
- Create and update a description, not only title and state, and confirm it sticks after reopen
