# QA summary

- Run: `hunt_remaining_1`
- Stop: max_steps (partial). Stopped because the step cap was reached.
- Steps: 200 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial
- Phases completed: plan, explore, journey
- Journeys covered: Sign in, Create a project
- Journeys not covered: Create and update a work item, Comment, Add a work item to a cycle, Guest is denied a change

## Top findings

None. A finding is listed only when its replay observes the reported symptom.

## Cost

- Spent: $2.283092
- Remaining: $1.716908
- Cap: $4.00
- Worst-case estimate before the next call: $0.103304

## Cost by phase

- plan: $0.001264
- explore: $0.049036
- journey: $1.169923
- adversarial: $1.062869

## Cost by model

- grok-4.3: $2.283092

## What to test next

- Create and update a work item
- Comment
- Add a work item to a cycle
- Guest is denied a change
