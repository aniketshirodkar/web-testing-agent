# QA summary

- Run: `clean_cold_3`
- Stop: completed (complete). The run finished every phase.
- Steps: 78 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in
- Journeys not covered: Create a project, Create and update a work item, Comment, Add a work item to a cycle, Guest is denied a change

## Pages seen but not opened

Computed from this run's trace. These twelve runs finished before the summary gained this section.

11 same-origin links appeared in snapshots and were never opened:

- `/qa/analytics`
- `/qa/browse/APOLLO-1`
- `/qa/browse/APOLLO-3`
- `/qa/profile/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/projects`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/cycles`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/modules`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/views`
- `/qa/projects/eef930e6-e407-46a6-b285-6c023e15864d/issues`
- `/sign-up`

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Your work sidebar link opens an error page (`your-work-nav-error-page`, confidence 0.95, role member)
   - Expected: Your work opens the signed-in member's work/profile view in workspace qa.
   - Actual: The app navigates to /qa/profiles/a71ae9b7-9885-4e95-ae6c-46f8e5df2682/ and shows an in-app error page: "Oops! Something went wrong. Sorry, the page you are looking for cannot b...
   - Replay: `replays/your-work-nav-error-page.py`
2. **major** — Guest can edit work item title and properties on the detail page (`guest-can-edit-work-item-detail`, confidence 0.86, role guest)
   - Expected: Guests can open Apollo work items but cannot change or save title, description, or state. Those controls should stay read-only, matching the disabled state/priority controls on ...
   - Actual: On the APOLLO-2 detail page the title is an editable textbox, State/Priority/Assignees/date controls are enabled, and the page shows "Saving..." plus "Updated less than a minute...
   - Replay: `replays/guest-can-edit-work-item-detail.py`

## Cost

- Spent: $0.720749
- Remaining: $3.279251
- Cap: $4.00
- Worst-case estimate before the next call: $0.354748

## Cost by phase

- plan: $0.001073
- explore: $0.215786
- journey: $0.118528
- adversarial: $0.185732
- review: $0.101960
- report: $0.097670

## Cost by model

- grok-4.3: $0.521119
- grok-4.6: $0.101960
- grok-4.7: $0.097670

## What to test next

- Sign in as the admin, confirm workspace qa, and sign out between the three roles.
- In Apollo, create a work item with a title and description, reopen it, change title, description, and state, and confirm the values persist after reload.
- Add a comment on a work item and confirm it remains after leaving and reopening the item.
- Add a work item that is not already in Cycle 1 and confirm it is listed on that cycle; also confirm Module Core still contains Wire the telemetry dashboard.
- Reload APOLLO-2 as guest and as member to see whether the cleared title was saved, then retry a guest description and state change and confirm both are rejected.
- Force a guest create via the new-work-item path or a direct create URL and confirm it stays blocked.
