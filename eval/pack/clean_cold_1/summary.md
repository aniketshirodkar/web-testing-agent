# QA summary

- Run: `clean_cold_1`
- Stop: completed (complete). The run finished every phase.
- Steps: 127 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item, Comment, Add a work item to a cycle
- Journeys not covered: Guest is denied a change

## Pages seen but not opened

Computed from this run's trace. These twelve runs finished before the summary gained this section.

12 same-origin links appeared in snapshots and were never opened:

- `/qa/browse/APOLLO-2`
- `/qa/browse/APOLLO-3`
- `/qa/browse/APOLLO-4`
- `/qa/browse/APOLLO-7`
- `/qa/profile/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/profile/a71ae9b7-9885-4e95-ae6c-46f8e5df2682`
- `/qa/profiles/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/projects`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/modules/a8217347-627d-4f75-9303-7d48c7cd424b`
- `/qa/projects/3be7a420-055f-44c4-aafd-147e03ef1733/issues`
- `/qa/stickies`
- `/sign-up`

## Top findings

Kept because each replay observed the reported symptom.

1. **critical** — Guest can edit and save a work item title on the full-screen page (`guest-fullscreen-title-save`, confidence 0.95, role guest)
   - Expected: Guests can open Apollo work items but cannot save a title, description, or state change.
   - Actual: On the full-screen browse page the title is an editable textbox and other property controls are enabled. Typing a new title shows Saving..., and after reload APOLLO-5 still show...
   - Replay: `replays/guest-fullscreen-title-save.py`
2. **major** — Your work sidebar link opens an in-app not-found error page (`your-work-404`, confidence 0.95, role member)
   - Expected: Your work opens the signed-in member's work/profile view.
   - Actual: The app navigates to /qa/profiles/a71ae9b7-9885-4e95-ae6c-46f8e5df2682/ and shows Oops! Something went wrong. / Sorry, the page you are looking for cannot be found. The same err...
   - Replay: `replays/your-work-404.py`
3. **major** — Apollo Pages request returns 500 after opening Pages (`pages-api-500`, confidence 0.95, role member)
   - Expected: Pages loads or shows a handled empty state without a server error.
   - Actual: GET /api/workspaces/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages/ returns 500 Internal Server Error. The UI still shows the empty Pages marketing screen. The 500 repea...
   - Replay: `replays/pages-api-500.py`

## Cost

- Spent: $2.105289
- Remaining: $1.894711
- Cap: $4.00
- Worst-case estimate before the next call: $1.521500

## Cost by phase

- plan: $0.001342
- explore: $0.225821
- journey: $0.984081
- adversarial: $0.406018
- review: $0.259602
- report: $0.228426

## Cost by model

- grok-4.3: $1.617261
- grok-4.6: $0.259602
- grok-4.7: $0.228426

## What to test next

- Guest full-screen edit of title, description, and state on a work item the guest did not create, then refresh to confirm the server rejects the write
- Add an existing unassigned work item to Cycle 1, not only create a new item from the cycle dialog
- Member or admin state and description update that still shows after refresh
- Comment once, reopen, and confirm a single persisted comment for member and admin
- Apollo Pages after the 500 and Your work after the 404
- Admin create-project and comment paths that were only lightly covered
- Double-submit on create work item so one click cannot create two items
