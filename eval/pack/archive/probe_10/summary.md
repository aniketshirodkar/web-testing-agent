# QA summary

- Run: `probe_10`
- Stop: completed (complete). The run finished every phase.
- Steps: 46 of cap 55
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: none
- Journeys not covered: Add a work item to a cycle

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Cycle 1 completed count is 2/1 after one item is marked Done (`cycle-completed-count-exceeds-items`, confidence 0.96, role member)
   - Expected: With a single work item in Cycle 1 moved to Done, completed versus total should be 1/1 and must not exceed the number of items in the cycle.
   - Actual: Immediately after Done the sidebar showed Work items 1/1 and completed 100% of 1. After refresh it showed Work items 2/1 and completed 200% of 1 while the cycle list still had o...
   - Replay: `replays/cycle-completed-count-exceeds-items.py`
2. **major** — Your work sidebar link opens a not-found error page (`your-work-profile-not-found`, confidence 0.95, role member)
   - Expected: Your work should open the signed-in member profile and show that person's work.
   - Actual: Navigation to /qa/profiles/a71ae9b7-9885-4e95-ae6c-46f8e5df2682/ rendered Oops! Something went wrong with Sorry, the page you are looking for cannot be found and only a Go to Ho...
   - Replay: `replays/your-work-profile-not-found.py`
3. **major** — Apollo Pages request returns 500 Internal Server Error (`pages-api-500`, confidence 0.93, role member)
   - Expected: The Pages list API should return 200 and the Pages view should load without server errors.
   - Actual: While on /qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages/, two requests to /api/workspaces/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages/ returned 500 Internal ...
   - Replay: `replays/pages-api-500.py`
4. **minor** — Work items list logs JSON parse error for display properties (`work-item-display-properties-json-parse`, confidence 0.86, role member)
   - Expected: The work items list should load without client exceptions.
   - Actual: The list rendered the seeded items, but the console logged Unable to read work item display properties SyntaxError: Unexpected end of JSON input from page-BdHmqp44.js.
   - Replay: `replays/work-item-display-properties-json-parse.py`

## Cost

- Spent: $0.632126
- Remaining: $3.367874
- Cap: $4.00
- Worst-case estimate before the next call: $0.265506

## Cost by phase

- plan: $0.003990
- explore: $0.101831
- journey: $0.062154
- adversarial: $0.304138
- review: $0.083612
- report: $0.076402

## Cost by model

- grok-4.3: $0.472112
- grok-4.6: $0.083612
- grok-4.7: $0.076402

## What to test next

- Comment on a work item and confirm the comment remains after reload
- Attach an existing work item to Cycle 1 with a picker, not the create-with-preset Add
- As guest, try title, description, and state on the browse detail page, then reload and check activity
- Reload Cycle 1 after another completion and compare completed versus total
- Open Apollo Pages and confirm the pages request no longer returns 500
- Open the automations months dialog and type a negative number into the textbox, not the summary button
- As guest, change only the sequence on a list /browse/ href
- Double-click New work item Save before the control changes to Saving
