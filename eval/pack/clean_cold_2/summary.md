# QA summary

- Run: `clean_cold_2`
- Stop: completed (complete). The run finished every phase.
- Steps: 112 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item, Comment, Add a work item to a cycle
- Journeys not covered: Guest is denied a change

## Pages seen but not opened

Computed from this run's trace. These twelve runs finished before the summary gained this section.

12 same-origin links appeared in snapshots and were never opened:

- `/qa/browse/APOLLO-1`
- `/qa/browse/APOLLO-2`
- `/qa/browse/TESTPROJEC-1`
- `/qa/profile/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/profile/7b36b74d-df04-40d6-990d-469c4b6670e3`
- `/qa/profile/a71ae9b7-9885-4e95-ae6c-46f8e5df2682`
- `/qa/profiles/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/modules`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/views`
- `/qa/projects/49c2c241-fd28-4a13-97be-5e5b1476a7bf/pages`
- `/sign-up`

## Top findings

Kept because each replay observed the reported symptom.

1. **critical** — Project guest can save title and state changes on work items they did not create (`guest-can-save-work-item-edits`, confidence 0.96, role guest)
   - Expected: A workspace/project guest can open Apollo work items but cannot save a title, description, or state change.
   - Actual: The guest UI left title and state editable. After refresh, APOLLO-3 stayed in Todo with title Guest changed title, and activity showed QA Guest set the state to Todo and set the...
   - Replay: `replays/guest-can-save-work-item-edits.py`
2. **major** — Your work sidebar link opens a not-found error page (`your-work-nav-error-page`, confidence 0.90, role member)
   - Expected: The app's own Your work navigation should open the signed-in user's work page.
   - Actual: Clicking Your work went to /qa/profiles/a71ae9b7-9885-4e95-ae6c-46f8e5df2682/ and showed Oops! Something went wrong. Sorry, the page you are looking for cannot be found, with on...
   - Replay: `replays/your-work-nav-error-page.py`
3. **major** — Refreshing a work item after commenting creates another comment (`comment-created-again-on-refresh`, confidence 0.72, role member)
   - Expected: Reload should keep the existing comments and not POST another comment.
   - Actual: Refresh of APOLLO-3 issued POST .../comments/ 201, kept the Comment created successfully dialog, and showed an extra Test comment from member in activity.
   - Replay: `replays/comment-created-again-on-refresh.py`
4. **minor** — Work item list logs a JSON parse error for display properties (`work-item-display-properties-json-parse`, confidence 0.86, role admin)
   - Expected: Loading a work item list should not throw console errors after a normal navigation.
   - Actual: The list rendered, but the console reported Unable to read work item display properties SyntaxError: Unexpected end of JSON input. The same error also appeared on the Apollo iss...
   - Replay: `replays/work-item-display-properties-json-parse.py`
5. **minor** — Required form field has no accessible label: input[type=text] required placeholder="Project name" (`unlabeled-required-input-type-text-required-placeholder-project-name`, confidence 0.80, role admin)
   - Expected: A required field has a label, aria-label, or aria-labelledby. A placeholder is not a label.
   - Actual: The field input[type=text] required placeholder="Project name" has no programmatic label.
   - Replay: `replays/unlabeled-required-input-type-text-required-placeholder-project-name.py`

## Cost

- Spent: $1.680921
- Remaining: $2.319079
- Cap: $4.00
- Worst-case estimate before the next call: $1.277580

## Cost by phase

- plan: $0.001078
- explore: $0.136080
- journey: $0.794040
- adversarial: $0.352323
- review: $0.207168
- report: $0.190232

## Cost by model

- grok-4.3: $1.283521
- grok-4.6: $0.207168
- grok-4.7: $0.190232

## What to test next

- Guest denial on a work item the guest did not create: title, description, and state must not persist after refresh, and an admin or member session must still see the prior values. This run saved gu...
- Guest create blocked beyond the disabled New work item button, including command search and any direct create path.
- Add an existing Apollo work item to Cycle 1 from the cycle page and confirm it is listed there. Cycle Add work item opened a create dialog instead of attaching an existing item.
- Member creates a project, then creates and updates a work item in Apollo including description, not only title.
- Admin comment on the full work item page, then one refresh, confirming the comment appears once and is not posted again.
- Explicit sign-out and sign-in for member and guest into workspace qa. Member coverage was mostly role switch.
- Work item list console error parsing display properties, and whether list layout still shows the correct title and state.
- Title validation above the 255-character limit. The adversarial string was under the limit and saved.
