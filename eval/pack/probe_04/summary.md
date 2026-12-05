# QA summary

- Run: `probe_04`
- Stop: completed (complete). The run finished every phase.
- Steps: 55 of cap 55
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: Create a project
- Journeys not covered: none

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Your work sidebar link opens a not-found error page (`your-work-not-found`, confidence 0.93, role admin)
   - Expected: Your work opens the signed-in user's work or profile view.
   - Actual: The app navigates to /qa/profiles/389cd637-b1a3-4f6f-ba79-a2be60d3e25c/ and shows Oops! Something went wrong. Sorry, the page you are looking for cannot be found.
   - Replay: `replays/your-work-not-found.py`

2. **major** — Create project required name field is unlabeled (`unlabeled-required-project-name`, confidence 0.95, role admin)
   - Expected: The required project name control has a persistent accessible name (a label, aria-label, or labelledby), not only a placeholder.
   - Actual: The Create project name textbox has no accessible name beyond its placeholder.
   - Replay: `replays/unlabeled-required-project-name.py` (re-keep on the same trace)

## Cost

- Spent: $0.541922
- Remaining: $3.458078
- Cap: $4.00
- Worst-case estimate before the next call: $0.254372

## Cost by phase

- plan: $0.002273
- explore: $0.045856
- journey: $0.231510
- adversarial: $0.126818
- review: $0.067434
- report: $0.068030

## Cost by model

- grok-4.3: $0.406458
- grok-4.6: $0.067434
- grok-4.7: $0.068030

## What to test next

- Sign in as guest and confirm workspace qa loads
- Create a work item, change title, description, and state, then reload and confirm the values persist
- Add a comment on a work item and confirm it remains after reload
- Add a work item to Cycle 1, mark one item completed, and check completed versus total
- As guest, try to change title, description, or state, reload, and confirm the write did not persist
- As guest, open another work item by changing only the sequence in the URL
- Double-click New work item Save while that control is still Save or Saving, before the success toast
- As member, open the projects list to see whether an admin-created project is listed, then create a project and confirm it appears
