# QA summary

- Run: `warm_learn_1`
- Stop: completed (complete). The run finished every phase.
- Steps: 200 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, review, report
- Phases completed: plan, explore, review, report
- Journeys covered: Sign in
- Journeys not covered: Create a project, Create and update a work item, Comment, Add a work item to a cycle, Guest is denied a change

## Top findings

Kept because replay observed the reported symptom.

1. **major** — Your work sidebar link opens a not-found error page (`your-work-not-found`, confidence 0.93, role member)
   - Expected: Your work opens the signed-in user's work/profile view.
   - Actual: The app navigates to /qa/profiles/389cd637-b1a3-4f6f-ba79-a2be60d3e25c/ and shows Oops! Something went wrong.
   - Replay: `replays/your-work-not-found.py` (re-run after Plane restart, exit 42)


## Cost

- Spent: $1.008034
- Remaining: $2.991966
- Cap: $4.00
- Worst-case estimate before the next call: $0.147400

## Cost by phase

- plan: $0.002951
- explore: $0.109793
- journey: $0.824028
- review: $0.042264
- report: $0.028998

## Cost by model

- grok-4.3: $0.936772
- grok-4.6: $0.042264
- grok-4.7: $0.028998

## What to test next

- Sign in as admin, member, and guest and confirm each reaches workspace qa
- Create a project, assert the generated identifier, and confirm it in the list after closing any leftover success dialog
- Retry work-item create after the earlier failure, double-submit Save, then update title, description, and state and reload
- Add a comment and confirm it remains after reload
- Attach an existing work item to Cycle 1, complete one item, and re-read completed versus total after reload
- As guest, open another item by changing only the list href sequence, attempt a detail write, reload, and confirm the stored value and activity log did not change
- Retest Your work and Pages after the not-found route and API 500s
