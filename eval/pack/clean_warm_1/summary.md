# QA summary

- Run: `clean_warm_1`
- Stop: completed (complete). The run finished every phase.
- Steps: 70 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: Sign in
- Journeys not covered: Create a project, Create and update a work item, Comment, Add a work item to a cycle, Guest is denied a change

## Pages seen but not opened

Computed from this run's trace. These twelve runs finished before the summary gained this section.

9 same-origin links appeared in snapshots and were never opened:

- `/qa/browse/APOLLO-1`
- `/qa/browse/APOLLO-6`
- `/qa/profile/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/profile/7b36b74d-df04-40d6-990d-469c4b6670e3`
- `/qa/profile/a71ae9b7-9885-4e95-ae6c-46f8e5df2682`
- `/qa/profiles/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/cycles/6553aaa4-102d-4cd9-bf43-34d812914208`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/modules/a8217347-627d-4f75-9303-7d48c7cd424b`
- `/sign-up`

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Double-clicking Save creates two work items (`double-click-save-duplicates`, confidence 0.97, role member)
   - Expected: One work item is created; Save is idempotent while the first request is in flight.
   - Actual: Two successful POSTs (201) created APOLLO-4 and APOLLO-5, and two Success toasts appeared for the same title.
   - Replay: `replays/double-click-save-duplicates.py`
2. **major** — Your work sidebar link opens a not-found error page (`your-work-nav-error`, confidence 0.95, role member)
   - Expected: Your work opens the signed-in member’s work page.
   - Actual: The app’s own Your work link shows “Oops! Something went wrong.” and “the page you are looking for cannot be found.”
   - Replay: `replays/your-work-nav-error.py`
3. **major** — Apollo Pages navigation hits a 500 from the pages API (`pages-api-500`, confidence 0.93, role member)
   - Expected: Pages loads without server errors.
   - Actual: GET /api/workspaces/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages/ returns 500 Internal Server Error. The same 500 repeats when the Pages route is revisited.
   - Replay: `replays/pages-api-500.py`
4. **minor** — Work items list throws a JSON parse error for display properties (`work-item-display-properties-json`, confidence 0.86, role member)
   - Expected: The work items page loads with no console errors.
   - Actual: Console reports “Unable to read work item display properties SyntaxError: Unexpected end of JSON input”. The same error appears for guest on the same page.
   - Replay: `replays/work-item-display-properties-json.py`

## Cost

- Spent: $0.846634
- Remaining: $3.153366
- Cap: $4.00
- Worst-case estimate before the next call: $0.363142

## Cost by phase

- plan: $0.002008
- explore: $0.108620
- journey: $0.260254
- adversarial: $0.257899
- review: $0.113300
- report: $0.104552

## Cost by model

- grok-4.3: $0.628782
- grok-4.6: $0.113300
- grok-4.7: $0.104552

## What to test next

- Reload APOLLO-3 as member and admin to confirm the guest state change is visible, revert it, then retry guest title and description edits with a reload
- Guest detail actions that stay enabled: priority, dates, assignees, sub-item, link, and attach
- Pages API 500: create and list a page as admin and member, and confirm the guest cannot create one
- Member Your work profile route, and the guest equivalent
- Open APOLLO-6 and check whether the over-255 title was stored or truncated; reject overlong titles on create
- Module add-existing-item versus create-only, matching the cycle picker gap
- Board, calendar, table, and timeline layouts after the work-item display-properties JSON error
- Direct cycle and module URLs as guest, since those nav items are hidden
