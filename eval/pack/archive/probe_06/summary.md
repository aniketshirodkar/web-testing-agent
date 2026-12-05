# QA summary

- Run: `probe_06`
- Stop: completed (complete). The run finished every phase.
- Steps: 55 of cap 55
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: Create and update a work item
- Journeys not covered: none

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Your work sidebar link opens a not-found error page (`your-work-404`, confidence 0.95, role member)
   - Expected: Your work opens the signed-in member's profile or assigned-work view.
   - Actual: The app shows Oops! Something went wrong. Sorry, the page you are looking for cannot be found at /qa/profiles/a71ae9b7-9885-4e95-ae6c-46f8e5df2682/. The same dead end appeared a...
   - Replay: `replays/your-work-404.py`
2. **major** — Apollo Pages API returns HTTP 500 (`pages-api-500`, confidence 0.90, role member)
   - Expected: The Pages list loads and related API calls succeed.
   - Actual: GET http://localhost:8080/api/workspaces/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages/ returns 500 Internal Server Error.
   - Replay: `replays/pages-api-500.py`
3. **minor** — Work items list logs a JSON parse error for display properties (`work-item-display-properties-json-parse`, confidence 0.92, role member)
   - Expected: The work items list loads without console errors.
   - Actual: Console shows Unable to read work item display properties SyntaxError: Unexpected end of JSON input. The same error repeated on later issues-list visits for member and admin.
   - Replay: `replays/work-item-display-properties-json-parse.py`

## Cost

- Spent: $0.792581
- Remaining: $3.207419
- Cap: $4.00
- Worst-case estimate before the next call: $0.333370

## Cost by phase

- plan: $0.002887
- explore: $0.157747
- journey: $0.262555
- adversarial: $0.169067
- review: $0.103966
- report: $0.096358

## Cost by model

- grok-4.3: $0.592257
- grok-4.6: $0.103966
- grok-4.7: $0.096358

## What to test next

- Add a comment on an existing work item and confirm it remains after reload
- Attach an existing item to Cycle 1 with a picker, mark one item Done, and check completed versus total
- As guest, try to change title, description, or state on someone else's item, then reload and read the activity log
- As guest, open another item by changing only the sequence in the URL
- Double-click New work item Save before the control renames to Saving, and count rows
- Turn on Auto-archive, type a negative month value in the revealed field, then reload
