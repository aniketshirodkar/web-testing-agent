# QA summary

- Run: `v2_warm_1`
- Stop: completed (complete). The run finished every phase.
- Steps: 73 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in, Create a project
- Journeys not covered: Create and update a work item, Comment, Add a work item to a cycle, Guest is denied a change

## Pages seen but not opened

11 same-origin links appeared in snapshots and were never opened:

- `/qa/browse/APOLLO-1`
- `/qa/browse/APOLLO-2`
- `/qa/browse/APOLLO-3`
- `/qa/profile/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/projects`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/cycles`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/modules`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/views`
- `/qa/projects/c3f48106-a721-4f76-a3a8-6dc6de090cd8/issues`
- `/sign-up`

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Your work sidebar link opens a not-found error page (`your-work-nav-error`, confidence 0.95, role admin)
   - Expected: Your work, a primary sidebar destination, should open the signed-in user's work page.
   - Actual: The app navigates to /qa/profiles/389cd637-b1a3-4f6f-ba79-a2be60d3e25c/ and shows “Oops! Something went wrong.” with copy that the page cannot be found. The sidebar is gone, lea...
   - Replay: `replays/your-work-nav-error.py`
2. **major** — Clicking a work item row opens the state menu instead of the record (`work-item-row-opens-state`, confidence 0.93, role admin)
   - Expected: Clicking a work item row should open that work item (browse URL or peek) so title, description, and comments are available.
   - Actual: The issues URL does not change. The nested State control expands to “Search states...” over the row, so the record is not opened. Repeating the row click later had the same resu...
   - Replay: `replays/work-item-row-opens-state.py`
3. **major** — Guest work item detail shows enabled title and state controls (`guest-detail-controls-enabled`, confidence 0.78, role guest)
   - Expected: Guests may open Apollo work items but must not be able to change title, description, or state. Those controls should be read-only or disabled, matching the list view.
   - Actual: On the list, guest state/priority/assignee/date controls are disabled and New work item is disabled. On APOLLO-4 detail, title is an enabled textbox, State/Priority/Assignees/da...
   - Replay: `replays/guest-detail-controls-enabled.py`
4. **minor** — Required form field has no accessible label: input[type=text] required placeholder="Project name" (`unlabeled-required-input-type-text-required-placeholder-project-name`, confidence 0.80, role member)
   - Expected: A required field has a label, aria-label, or aria-labelledby. A placeholder is not a label.
   - Actual: The field input[type=text] required placeholder="Project name" has no programmatic label.
   - Replay: `replays/unlabeled-required-input-type-text-required-placeholder-project-name.py`

## Cost

- Spent: $0.968182
- Remaining: $3.031818
- Cap: $4.00
- Worst-case estimate before the next call: $0.439386

## Cost by phase

- plan: $0.001599
- explore: $0.118601
- journey: $0.323518
- adversarial: $0.265480
- review: $0.132674
- report: $0.126310

## Cost by model

- grok-4.3: $0.709198
- grok-4.6: $0.132674
- grok-4.7: $0.126310

## What to test next

- Comment: open a work item by its browse URL (not the list row), add one comment, reload, and confirm exactly one persisted comment.
- Add a work item that is not already in Cycle 1 (sidebar label Sprints) and confirm it is listed on that cycle after refresh.
- Guest denial: as guest, open a work item the guest did not create, try to save a title, description, or state change, then reload and confirm the original values remain.
- Sign in as the workspace member (not only admin) and repeat create, update, and comment.
- Create or update a work item with a description, not only a state change, and confirm the description survives reload.
- Double-submit a work-item or project create and count records after refresh so a success state is not treated as a single write.
