# QA summary

- Run: `docker_retest_1`
- Stop: completed (complete). The run finished every phase.
- Steps: 117 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item, Comment, Add a work item to a cycle
- Journeys not covered: Guest is denied a change

## Pages seen but not opened

12 same-origin links appeared in snapshots and were never opened:

- `/qa/browse/APOLLO-3`
- `/qa/browse/APOLLO-4`
- `/qa/browse/APOLLO-8`
- `/qa/browse/TPQA-1`
- `/qa/profile/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/profile/7b36b74d-df04-40d6-990d-469c4b6670e3`
- `/qa/profiles/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/modules`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/views`
- `/qa/projects/3667ba30-e112-4e3d-94eb-441b0ea67d05/pages`
- `/sign-up`

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — A single comment is persisted more than once after submit and refresh (`duplicate-comments-on-submit-or-refresh`, confidence 0.93, role admin)
   - Expected: One Comment action stores exactly one comment that still appears once after reload.
   - Actual: After refresh, two identical "Test comment from admin QA" comments appear, a Success toast says the comment was created, and two POST /comments/ requests return 201. A later ref...
   - Replay: `replays/duplicate-comments-on-submit-or-refresh.py`
2. **major** — Double-clicking Save on create work item creates two records (`double-click-save-creates-two-work-items`, confidence 0.90, role admin)
   - Expected: Save creates a single work item even if the control is activated twice.
   - Actual: One double-click produced two Success toasts (APOLLO-7 and APOLLO-8) and two POST /issues/ responses with 201.
   - Replay: `replays/double-click-save-creates-two-work-items.py`
3. **major** — Go to workspace after sign-in lands on a Chrome error page (`sign-in-go-to-workspace-chrome-error`, confidence 0.78, role guest)
   - Expected: Sign-in finishes in workspace qa.
   - Actual: The same Go to workspace click for guest, admin, and member navigates to chrome-error://chromewebdata/ instead of the workspace. The session is created; opening http://host.dock...
   - Replay: `replays/sign-in-go-to-workspace-chrome-error.py`
4. **minor** — Issues list logs SyntaxError reading work item display properties (`work-item-display-properties-json-parse`, confidence 0.88, role admin)
   - Expected: The issues list loads without console errors.
   - Actual: Loading the issues list repeatedly logs "Unable to read work item display properties SyntaxError: Unexpected end of JSON input" for admin and guest. The list still renders.
   - Replay: `replays/work-item-display-properties-json-parse.py`
5. **minor** — Clicking a work item row opens the state menu instead of the record (`work-item-row-click-opens-state-menu`, confidence 0.86, role admin)
   - Expected: Activating the work item row opens that work item.
   - Actual: The URL stays on the issues list and the nested State combobox opens (Search states…). A later click on the same row was intercepted by the peek overlay and timed out, so the br...
   - Replay: `replays/work-item-row-click-opens-state-menu.py`

## Cost

- Spent: $1.895080
- Remaining: $2.104920
- Cap: $4.00
- Worst-case estimate before the next call: $1.416292

## Cost by phase

- plan: $0.001361
- explore: $0.058853
- journey: $1.039134
- adversarial: $0.346870
- review: $0.238162
- report: $0.210700

## Cost by model

- grok-4.3: $1.446218
- grok-4.6: $0.238162
- grok-4.7: $0.210700

## What to test next

- Member sign-in, then create, update, and comment in Apollo
- Add an existing work item to Cycle 1 (not create-new-in-cycle) and confirm it is listed once
- Add or remove a work item from module Core
- Guest description edit, and guest direct URLs for cycles, modules, and another project
- Retest guest title and state denial on the detail page versus disabled list controls, then reload
- Comment and create double-submit: one write, one record after refresh
- Sign-in Go to workspace navigation error and recovery
- Work-item list load that throws display-properties JSON parse errors
