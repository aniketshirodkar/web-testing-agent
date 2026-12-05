# QA summary

- Run: `probe_05`
- Stop: completed (complete). The run finished every phase.
- Steps: 70 of cap 70
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, review, report
- Phases completed: plan, explore, review, report
- Journeys covered: Sign in
- Journeys not covered: Create a project, Create and update a work item, Comment, Add a work item to a cycle, Guest is denied a change

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Guest work items list throws SyntaxError reading display properties (`work-item-display-properties-json-parse`, confidence 0.95, role guest)
   - Expected: The Apollo work items list should load without console exceptions.
   - Actual: The list renders the three seeded items, but the console reports Unable to read work item display properties SyntaxError: Unexpected end of JSON input.
   - Replay: `replays/work-item-display-properties-json-parse.py`
2. **major** — Auto-archive customize time range accepts and keeps a negative month value (`auto-archive-accepts-negative-months`, confidence 0.90, role admin)
   - Expected: The months control should reject negative values and keep a non-negative archive delay.
   - Actual: After Submit, Auto-archive work items that are closed for shows -1 month. The value is still -1 month after opening the user menu.
   - Replay: `replays/auto-archive-accepts-negative-months.py`

## Cost

- Spent: $0.905383
- Remaining: $3.094617
- Cap: $4.00
- Worst-case estimate before the next call: $0.369308

## Cost by phase

- plan: $0.002658
- explore: $0.178800
- journey: $0.506041
- review: $0.112394
- report: $0.105490

## Cost by model

- grok-4.3: $0.687499
- grok-4.6: $0.112394
- grok-4.7: $0.105490

## What to test next

- Create a work item in Apollo as member, change title, description, and state, reload, and confirm the values stick
- Add a comment as member and confirm it appears on the work item
- Add an existing work item to Cycle 1 with a picker, complete one item, and check completed versus total
- As guest, open another user's item on the full detail page, try to save title, description, or state, reload, and confirm no persisted change or activity entry
- As guest, change only the sequence in the item URL (APOLLO-1 to APOLLO-2) and see whether a different record opens
- Double-click Save on New work item before the first create finishes and check for duplicate rows
- Dismiss the leftover customize dialog, reload Automations, and confirm whether -1 months persisted
