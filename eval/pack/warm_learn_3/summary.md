# QA summary

- Run: `warm_learn_3`
- Stop: completed (complete). The run finished every phase.
- Steps: 90 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: Sign in, Create a project, Comment, Add a work item to a cycle
- Journeys not covered: Create and update a work item, Guest is denied a change

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Guest full-page work item view leaves title and state editable (`guest-browse-work-item-editable`, confidence 0.90, role guest)
   - Expected: A project guest cannot edit or save title, description, or state on any work-item surface, including /qa/browse/{IDENTIFIER}-{seq}/.
   - Actual: /qa/browse/APOLLO-2/ opened Wire the telemetry dashboard with an editable Work item title textbox, enabled State/Priority/Assignees controls, a Saving... indicator, and Updated ...
   - Replay: `replays/guest-browse-work-item-editable.py`
2. **minor** — Work items list throws a JSON parse error for display properties (`work-item-display-properties-parse-error`, confidence 0.92, role admin)
   - Expected: The work items page loads without console errors.
   - Actual: Loading /qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/issues/ repeatedly logs Unable to read work item display properties SyntaxError: Unexpected end of JSON input.
   - Replay: `replays/work-item-display-properties-parse-error.py`

## Cost

- Spent: $1.546143
- Remaining: $2.453857
- Cap: $4.00
- Worst-case estimate before the next call: $1.172308

## Cost by phase

- plan: $0.004062
- explore: $0.004041
- journey: $0.765711
- adversarial: $0.399079
- review: $0.194360
- report: $0.178890

## Cost by model

- grok-4.3: $1.172893
- grok-4.6: $0.194360
- grok-4.7: $0.178890

## What to test next

- As guest, edit title and state on the full-screen browse page, reload, and check the activity log and cycle list
- As guest, submit a comment on a work item the guest did not create and reopen it
- Attach an existing work item to a cycle or module instead of saving a create dialog that already has the container selected
- Double-click work-item Save before the control renames to Saving and count issue POSTs
- Enable auto-archive, open the months control, enter a negative value, and reload
- As member, create a project and update a work item title and description
- Confirm whether the repeated comment is two stored records or a display duplicate
