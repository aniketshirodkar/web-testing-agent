# QA summary

- Run: `live_warm_5`
- Stop: error (partial). Stopped because a step raised before the run could finish.
- Steps: 140 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review
- Phases completed: plan, explore, journey, adversarial
- Journeys covered: Sign in, Create a project, Create and update a work item, Add a work item to a cycle
- Journeys not covered: Comment, Guest is denied a change

## Top findings

None. A finding is listed only when its replay observes the reported symptom.

## Cost

- Spent: $1.713556
- Remaining: $2.286444
- Cap: $4.00
- Worst-case estimate before the next call: $1.145008

## Cost by phase

- plan: $0.001841
- explore: $0.019624
- journey: $1.654281
- adversarial: $0.037810

## Cost by model

- grok-4.3: $1.713556

## What to test next

- Comment
- Guest is denied a change
