# QA summary

- Run: `warm_v2_n1`
- Stop: completed (complete). The run finished every phase.
- Steps: 110 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item, Add a work item to a cycle
- Journeys not covered: Comment, Guest is denied a change

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Your work sidebar link opens a not-found error page (`your-work-404`, confidence 0.95, role member)
   - Expected: Your work opens the signed-in member's work/profile page.
   - Actual: The app navigates to /qa/profiles/a71ae9b7-9885-4e95-ae6c-46f8e5df2682/ and shows Oops! Something went wrong with a page-not-found message. Sidebar Your work uses /profiles/ (pl...
   - Replay: `replays/your-work-404.py`

## Cost

- Spent: $1.855302
- Remaining: $2.144698
- Cap: $4.00
- Worst-case estimate before the next call: $1.377772

## Cost by phase

- plan: $0.001734
- explore: $0.063094
- journey: $1.048102
- adversarial: $0.306420
- review: $0.226988
- report: $0.208964

## Cost by model

- grok-4.3: $1.419350
- grok-4.6: $0.226988
- grok-4.7: $0.208964

## What to test next

- Open Cycle 1 and confirm the attached work item is listed; treat cycle Add as create-with-preset unless a separate attach picker exists
- As guest, attempt title, description, and state changes on a work item the guest did not create, then reload and check the saved value and activity log
- As member, create a project and a work item, add a comment, and recheck Your work after the 404
- Sign out and complete email-then-password sign-in for admin, member, and guest
- Save a work-item description, reload, and confirm it sticks; reload the detail and confirm the comment still shows
- Enable Auto-archive before changing months; the duration control stays inert and is not a free-text field while the switch is off
