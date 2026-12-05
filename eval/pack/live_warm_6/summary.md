# QA summary

- Run: `live_warm_6`
- Stop: completed (complete). The run finished every phase.
- Steps: 43 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in
- Journeys not covered: Create a project, Create and update a work item, Comment, Add a work item to a cycle, Guest is denied a change

## Top findings

None. A finding is listed only when its replay observes the reported symptom.

## Cost

- Spent: $0.534201
- Remaining: $3.465799
- Cap: $4.00
- Worst-case estimate before the next call: $0.260162

## Cost by phase

- plan: $0.002277
- explore: $0.002351
- journey: $0.342482
- adversarial: $0.040949
- review: $0.074300
- report: $0.071842

## Cost by model

- grok-4.3: $0.388059
- grok-4.6: $0.074300
- grok-4.7: $0.071842

## What to test next

- Sign in as the workspace member and create plus update a work item in Apollo
- As guest, try state, description, and property edits on the full work item, then reload and read the activity log; list-row controls being disabled is not enough
- As admin, change title, description, or state on an existing item and reload to confirm the new values
- Add an existing work item that is not already in Cycle 1, instead of creating a new item preassigned to the cycle
- Reopen New work item from the sidebar and from inside Apollo and confirm the project picker before save
- Reload the Apollo work-item list and check whether the display-properties JSON parse error breaks the layout
