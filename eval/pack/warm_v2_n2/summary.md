# QA summary

- Run: `warm_v2_n2`
- Stop: completed (complete). The run finished every phase.
- Steps: 89 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item, Add a work item to a cycle
- Journeys not covered: Comment, Guest is denied a change

## Top findings

None. A finding is listed only when its replay observes the reported symptom.

## Cost

- Spent: $1.310273
- Remaining: $2.689727
- Cap: $4.00
- Worst-case estimate before the next call: $1.045324

## Cost by phase

- plan: $0.002253
- explore: $0.002209
- journey: $0.698586
- adversarial: $0.291275
- review: $0.159984
- report: $0.155966

## Cost by model

- grok-4.3: $0.994323
- grok-4.6: $0.159984
- grok-4.7: $0.155966

## What to test next

- Submit a comment and confirm it remains after reopening the work item
- Attach an existing work item to Cycle 1 with a picker, not the create dialog that presets the cycle
- As guest, open a work item full screen, try title, description, and state, reload, and check the activity log
- Confirm whether a guest can post a comment
- As the member, create a project and update a work item
- Change description and state, then reload to confirm both stick
