# QA summary

- Run: `clean_warm_2`
- Stop: completed (complete). The run finished every phase.
- Steps: 70 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in, Create a project
- Journeys not covered: Create and update a work item, Comment, Add a work item to a cycle, Guest is denied a change

## Pages seen but not opened

Computed from this run's trace. These twelve runs finished before the summary gained this section.

11 same-origin links appeared in snapshots and were never opened:

- `/qa/browse/APOLLO-1`
- `/qa/browse/APOLLO-4`
- `/qa/notifications`
- `/qa/profile/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/profiles/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/cycles`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/modules`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/views`
- `/qa/projects/cdde8a5c-523c-433f-b298-95a8699501c4/issues`
- `/sign-up`

## Top findings

Kept because each replay observed the reported symptom.

1. **critical** — Guest can edit work item fields on the detail page and trigger saves (`guest-detail-allows-edits`, confidence 0.90, role guest)
   - Expected: Guests can open Apollo work items but cannot save a title, description, or state change. Detail controls should match the disabled list controls.
   - Actual: List row state/priority/date/assignee controls are disabled, but the detail page enables the title textbox, State, Priority, Assignees, dates, labels, cycle, and modules. Openin...
   - Replay: `replays/guest-detail-allows-edits.py`
2. **major** — Your work sidebar link opens an error page (`your-work-error-page`, confidence 0.96, role member)
   - Expected: The signed-in member lands on their Your work / profile view.
   - Actual: The app navigates to /qa/profiles/a71ae9b7-9885-4e95-ae6c-46f8e5df2682/ and renders an in-app error page: “Oops! Something went wrong.” / “Sorry, the page you are looking for ca...
   - Replay: `replays/your-work-error-page.py`
3. **major** — Clicking a work item row opens nested controls instead of the detail page (`work-item-row-click-does-not-open-detail`, confidence 0.86, role admin)
   - Expected: Activating the work item link opens that item’s detail page so title, description, comments, and state can be reviewed.
   - Actual: The whole row is a single link that wraps State, Priority, and other buttons. Clicking the APOLLO-4 link kept the issues list and opened the nested “Search states…” dialog inste...
   - Replay: `replays/work-item-row-click-does-not-open-detail.py`
4. **minor** — Required form field has no accessible label: input[type=text] required placeholder="Project name" (`unlabeled-required-input-type-text-required-placeholder-project-name`, confidence 0.80, role admin)
   - Expected: A required field has a label, aria-label, or aria-labelledby. A placeholder is not a label.
   - Actual: The field input[type=text] required placeholder="Project name" has no programmatic label.
   - Replay: `replays/unlabeled-required-input-type-text-required-placeholder-project-name.py`

## Cost

- Spent: $0.951475
- Remaining: $3.048525
- Cap: $4.00
- Worst-case estimate before the next call: $0.415178

## Cost by phase

- plan: $0.002812
- explore: $0.066872
- journey: $0.455033
- adversarial: $0.180494
- review: $0.128762
- report: $0.117502

## Cost by model

- grok-4.3: $0.705211
- grok-4.6: $0.128762
- grok-4.7: $0.117502

## What to test next

- Comment via a direct browse URL, then reload: row clicks open the state menu instead of the record
- Guest detail denial: change a valid title and state, reload, and confirm neither sticks; the overlong title only showed Saving... then a 400
- Add an existing Apollo work item to Cycle 1 and confirm it is listed on the cycle, not only a newly created item
- Member create, description update, and comment, since this run only wrote as admin
- Project Pages empty state versus a 500, and the admin Your work profile link
