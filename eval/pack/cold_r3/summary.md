# QA summary

- Run: `cold_r3`
- Stop: completed (complete). The run finished every phase.
- Steps: 97 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in, Create a project, Add a work item to a cycle
- Journeys not covered: Create and update a work item, Comment, Guest is denied a change

## Top findings

Kept because each replay observed the reported symptom.

1. **minor** — Work items page throws JSON parse error for display properties (`work-item-display-properties-json-parse`, confidence 0.93, role admin)
   - Expected: Work items load without console exceptions; saved display properties are read as valid JSON.
   - Actual: The list still renders, but the console reports Unable to read work item display properties SyntaxError: Unexpected end of JSON input on each visit to the Apollo work items page.
   - Replay: `replays/work-item-display-properties-json-parse.py`
2. **minor** — Work item rows are links that contain buttons and expose huge accessible names (`work-item-list-nested-interactives`, confidence 0.90, role admin)
   - Expected: Each row has a concise name (identifier plus title). State, priority, and other actions are not nested inside that link.
   - Actual: Each work item is a link whose accessible name concatenates identifier, title, and every inner control, e.g. APOLLO-4 Test work item State, Backlog Priority, None Start date Due...
   - Replay: `replays/work-item-list-nested-interactives.py`

## Cost

- Spent: $1.570352
- Remaining: $2.429648
- Cap: $4.00
- Worst-case estimate before the next call: $1.330920

## Cost by phase

- plan: $0.001239
- explore: $0.003127
- journey: $1.125541
- adversarial: $0.033849
- review: $0.205130
- report: $0.201466

## Cost by model

- grok-4.3: $1.163756
- grok-4.6: $0.205130
- grok-4.7: $0.201466

## What to test next

- Reload after editing a work-item title and description, not only state, and confirm both values stick.
- Post a comment, reload the work item, and confirm it appears in the comments list rather than only in the composer.
- Add an existing Apollo work item that is not already in Cycle 1, then confirm it is listed on the cycle.
- As the member, create a project and edit an Apollo work item; check whether admin-created projects are visible to the member.
- As the guest, confirm title, description, and state cannot be saved; also check whether commenting is allowed.
- Revisit the leftover state-search dialog and the work-item display-properties JSON parse on the issues list.
