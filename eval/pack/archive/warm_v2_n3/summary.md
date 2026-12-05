# QA summary

- Run: `warm_v2_n3`
- Stop: completed (complete). The run finished every phase.
- Steps: 66 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: Sign in, Create a project
- Journeys not covered: Create and update a work item, Comment, Add a work item to a cycle, Guest is denied a change

## Top findings

Kept because each replay observed the reported symptom.

1. **critical** — Guest can save a work item title change on the full-screen item (`guest-title-write-persists`, confidence 0.96, role guest)
   - Expected: A workspace guest cannot save a title, description, or state change on a work item they did not create. After reload the original title remains and activity does not record a gu...
   - Actual: The full-screen item showed an editable title and unlocked property controls. After typing a new title the page showed Saving..., and after refresh the title was Guest cannot ed...
   - Replay: `replays/guest-title-write-persists.py`
2. **major** — Your work sidebar link opens a not-found error page (`your-work-not-found`, confidence 0.93, role member)
   - Expected: Your work opens the signed-in member's work/profile view in workspace qa.
   - Actual: The app navigated to /qa/profiles/a71ae9b7-9885-4e95-ae6c-46f8e5df2682/ and rendered Oops! Something went wrong. Sorry, the page you are looking for cannot be found. The sidebar...
   - Replay: `replays/your-work-not-found.py`
3. **major** — Apollo Pages API returns 500 for a workspace member (`apollo-pages-500`, confidence 0.86, role member)
   - Expected: Pages loads without server errors, or the UI shows a clear failure if the list cannot be fetched.
   - Actual: GET /api/workspaces/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages/ failed four times with 500 Internal Server Error. The page still showed the empty-state copy Document...
   - Replay: `replays/apollo-pages-500.py`

## Cost

- Spent: $0.755073
- Remaining: $3.244927
- Cap: $4.00
- Worst-case estimate before the next call: $0.323710

## Cost by phase

- plan: $0.002650
- explore: $0.040744
- journey: $0.242892
- adversarial: $0.284373
- review: $0.095430
- report: $0.088984

## Cost by model

- grok-4.3: $0.570659
- grok-4.6: $0.095430
- grok-4.7: $0.088984

## What to test next

- Submit a comment on a work item and confirm it remains after reload; a filled box is not a post.
- Attach an existing work item to Cycle 1 with a picker, not the container Add create-with-preset path.
- Retry guest denial on description and state on the full item, then reload and read the activity log; the title write already stuck.
- Check whether guest state, priority, cycle, and label controls on the full item also save, since list locks did not.
- Confirm Trial Project appears in the project list; creation was left on Creating when the role switched.
- Re-open Apollo Pages and Your work to see if the 500s and not-found page still fail.
- Check that the double-submitted project exists once, not twice.
