# QA summary

- Run: `docker_warm_1`
- Stop: completed (complete). The run finished every phase.
- Steps: 114 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item, Add a work item to a cycle
- Journeys not covered: Comment, Guest is denied a change

## Top findings

None. A finding is listed only when its replay observes the reported symptom.

## Cost

- Spent: $2.015816
- Remaining: $1.984184
- Cap: $4.00
- Worst-case estimate before the next call: $1.432436

## Cost by phase

- plan: $0.004477
- explore: $0.004561
- journey: $1.510678
- adversarial: $0.058671
- review: $0.222046
- report: $0.215384

## Cost by model

- grok-4.3: $1.578386
- grok-4.6: $0.222046
- grok-4.7: $0.215384

## What to test next

- Attach an existing Apollo work item to Cycle 1; cycle Add only created a new item with the cycle preset
- Guest description edit on the full work item page, then reload and activity (title and state already persist)
- Member create-project; only the admin created a project
- Fresh Cycle 1 load after a title change, to check stale cycle titles
- Explicit sign-out before a role switch; switch_role left the guest session
- Add an existing work item to the Core module
