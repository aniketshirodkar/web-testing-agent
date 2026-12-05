# QA summary

- Run: `hunt_remaining_2`
- Stop: completed (complete). The run finished every phase.
- Steps: 97 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item, Add a work item to a cycle
- Journeys not covered: Comment, Guest is denied a change

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Your work sidebar link shows a not-found error (`your-work-not-found`, confidence 0.95, role member)
   - Expected: Your work opens the signed-in member's profile/work page.
   - Actual: The app navigates to /qa/profiles/a71ae9b7-9885-4e95-ae6c-46f8e5df2682/ and shows Oops! Something went wrong. Sorry, the page you are looking for cannot be found.
   - Replay: `replays/your-work-not-found.py`
2. **major** — Apollo Pages API returns HTTP 500 (`apollo-pages-500`, confidence 0.93, role member)
   - Expected: Pages loads without server errors, showing existing pages or a true empty state.
   - Actual: GET /api/workspaces/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages/ fails twice with 500 Internal Server Error while the Pages screen shows the empty-state marketing copy.
   - Replay: `replays/apollo-pages-500.py`

## Cost

- Spent: $1.287848
- Remaining: $2.712152
- Cap: $4.00
- Worst-case estimate before the next call: $0.990172

## Cost by phase

- plan: $0.001127
- explore: $0.140484
- journey: $0.605579
- adversarial: $0.228050
- review: $0.163258
- report: $0.149350

## Cost by model

- grok-4.3: $0.975240
- grok-4.6: $0.163258
- grok-4.7: $0.149350

## What to test next

- Guest opens Draft the launch checklist and tries to change title, description, and state; confirm the change cannot be saved
- Submit a comment with the Comment button, reload, and confirm it remains on the work item
- Sign out, then sign in as the member from the email and password form and confirm workspace qa
- Add an existing work item that is not in Cycle 1 and confirm it is listed on the cycle
- Update a work item description and state, reopen it, and confirm both values stick
- As the member, create a project and confirm it appears in the project list
- Regression: member Your work 404, work-item display-properties JSON parse error, and silent project-ID truncation
