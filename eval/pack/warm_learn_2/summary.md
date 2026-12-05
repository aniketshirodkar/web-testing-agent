# QA summary

- Run: `warm_learn_2`
- Stop: completed (complete). The run finished every phase.
- Steps: 147 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item, Add a work item to a cycle
- Journeys not covered: Comment, Guest is denied a change

## Top findings

Kept because each replay observed the reported symptom.

1. **critical** — Guest can change and persist a work item title from the detail page (`guest-title-write-persists`, confidence 0.95, role guest)
   - Expected: A project guest cannot save a title change. After reload the title stays Draft the launch checklist and the activity log has no guest name change.
   - Actual: The title field is editable on the detail page even though list-row controls are disabled. After reload the title is Guest edit attempt, the activity log shows QA Guest set the ...
   - Replay: `replays/guest-title-write-persists.py`
2. **major** — Cycle 1 completed count jumps above the work-item total after reload (`cycle-completed-exceeds-total`, confidence 0.95, role admin)
   - Expected: With two items in the cycle and one in Done, completed versus total is 1/2 and never exceeds the number of items or Done items.
   - Actual: The count updates to 1/2 immediately after marking APOLLO-5 Done, then after reload the sidebar shows Work items 3/2 while the list still has two rows and only APOLLO-5 is Done.
   - Replay: `replays/cycle-completed-exceeds-total.py`
3. **major** — Apollo Pages API returns 500 Internal Server Error (`pages-api-500`, confidence 0.90, role admin)
   - Expected: The Pages API returns 2xx and the Pages view loads without server errors.
   - Actual: GET /api/workspaces/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages/ fails with 500 Internal Server Error (repeated on the same view).
   - Replay: `replays/pages-api-500.py`
4. **major** — Your work sidebar link opens a not-found error page (`your-work-not-found`, confidence 0.90, role admin)
   - Expected: Your work opens the signed-in user's work/profile view.
   - Actual: The app navigates to /qa/profiles/389cd637-b1a3-4f6f-ba79-a2be60d3e25c/ and shows Oops! Something went wrong / the page you are looking for cannot be found.
   - Replay: `replays/your-work-not-found.py`
5. **minor** — Work items list logs a JSON parse error for display properties (`issues-display-properties-json-parse`, confidence 0.85, role admin)
   - Expected: The work items list loads without console exceptions.
   - Actual: Each visit logs Unable to read work item display properties SyntaxError: Unexpected end of JSON input from page-BdHmqp44.js.
   - Replay: `replays/issues-display-properties-json-parse.py`

## Cost

- Spent: $2.280872
- Remaining: $1.719128
- Cap: $4.00
- Worst-case estimate before the next call: $1.080352

## Cost by phase

- plan: $0.003341
- explore: $0.058384
- journey: $1.518351
- adversarial: $0.322532
- review: $0.217340
- report: $0.160924

## Cost by model

- grok-4.3: $1.902608
- grok-4.6: $0.217340
- grok-4.7: $0.160924

## What to test next

- Comment as a signed-in member: focus the comment editor (the Add comment paragraph is not typeable and Comment stays disabled), submit, reload, and confirm the comment is on the work item.
- Guest denial on description and state, not only title: change each on the detail surface, reload, and check the stored value and activity log. Title writes already persisted after reload.
- True double-submit: click the same New work item Save control twice before it renames to Saving, then count POSTs and rows.
- Invalid numeric input: open the months control until a textbox or spinbutton appears, type a negative value, dismiss, reload, and compare the summary with the stored value. The 0 months summary is ...
- Cycle 1 completed versus total on the cycle list and detail after another reload. Detail already showed 3/2 while the list still had 2 items.
- Attach an existing work item to a cycle or module with a picker. Add on the container creates a new item with the container preset.
- Pages, views, and Your work routes that 404 or 500, after confirming the signed-in user from the avatar rather than the role label.
