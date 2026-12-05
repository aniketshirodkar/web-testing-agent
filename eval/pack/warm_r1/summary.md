# QA summary

- Run: `warm_r1`
- Stop: error (partial). Stopped because a step raised before the run could finish.
- Steps: 142 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review
- Phases completed: plan, explore, journey, adversarial
- Journeys covered: Sign in, Create and update a work item, Comment, Add a work item to a cycle
- Journeys not covered: Create a project, Guest is denied a change

## Top findings

None. A finding is listed only when its replay observes the reported symptom.

## Cost

- Spent: $2.217052
- Remaining: $1.782948
- Cap: $4.00
- Worst-case estimate before the next call: $1.669904

## Cost by phase

- plan: $0.003644
- explore: $0.003714
- journey: $2.174538
- adversarial: $0.035155

## Cost by model

- grok-4.3: $2.217052

## What to test next

- Create a project
- Guest is denied a change
