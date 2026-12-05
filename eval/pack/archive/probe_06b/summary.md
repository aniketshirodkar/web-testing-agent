# QA summary

- Run: `probe_06b`
- Stop: completed (complete). The run finished every phase.
- Steps: 45 of cap 55
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: none
- Journeys not covered: Create and update a work item

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Your work sidebar link opens a not-found error page (`your-work-profile-not-found`, confidence 0.95, role member)
   - Expected: The Your work destination loads the signed-in member profile and their work.
   - Actual: Navigation goes to /qa/profiles/a71ae9b7-9885-4e95-ae6c-46f8e5df2682/ and renders Oops! Something went wrong with Sorry, the page you are looking for cannot be found. The only r...
   - Replay: `replays/your-work-profile-not-found.py`
2. **major** — Apollo Pages API returns 500 and the Pages view stays empty (`apollo-pages-api-500`, confidence 0.93, role member)
   - Expected: GET /api/workspaces/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages/ succeeds and the Pages list renders available pages or a true empty state.
   - Actual: The pages endpoint returns 500 Internal Server Error (repeated). The UI shows the empty-state heading Document everything — from notes to PRDs and Create your first Page. The sa...
   - Replay: `replays/apollo-pages-api-500.py`
3. **minor** — Work items list logs a JSON parse error for display properties (`issues-display-properties-json-parse`, confidence 0.88, role member)
   - Expected: The issues list loads without console errors and can read saved display properties.
   - Actual: On the Apollo issues list the console reports Unable to read work item display properties SyntaxError: Unexpected end of JSON input. The list still shows work items. The same er...
   - Replay: `replays/issues-display-properties-json-parse.py`
4. **major** — Double-click Save created two work items (`double-click-save-creates-two-work-items`, confidence 0.90, role member)
   - Expected: One Save click creates one work item. A second click while the request is in flight must not create another row.
   - Actual: Double-clicking the same New work item Save control issues two in-flight POSTs to /issues/ and creates two work items with the same title.
   - Replay: `replays/double-click-save-creates-two-work-items.py` (re-keep on the same trace; JS double-click, exit 42)

## Cost

- Spent: $0.632822
- Remaining: $3.367178
- Cap: $4.00
- Worst-case estimate before the next call: $0.267298

## Cost by phase

- plan: $0.004646
- explore: $0.141577
- journey: $0.014663
- adversarial: $0.313703
- review: $0.083388
- report: $0.074846

## Cost by model

- grok-4.3: $0.474588
- grok-4.6: $0.083388
- grok-4.7: $0.074846

## What to test next

- Comment on an Apollo work item and confirm it remains after reload
- Attach an existing work item to Cycle 1 with a picker, not the cycle Add create dialog
- As guest, edit title, description, and state on the browse detail page, reload, and check the activity log
- Enable Auto-archive, open the months control, and type a negative or non-numeric value
- True double-click Save on New work item before the button renames, then count issue POSTs
- Update an existing work item description and state and confirm both after reload
