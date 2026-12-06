# QA summary

- Run: `v2_warm_3`
- Stop: completed (complete). The run finished every phase.
- Steps: 80 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item, Comment, Add a work item to a cycle
- Journeys not covered: Guest is denied a change

## Pages seen but not opened

10 same-origin links appeared in snapshots and were never opened:

- `/qa/browse/APOLLO-3`
- `/qa/browse/APOLLO-5`
- `/qa/profile/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/profile/7b36b74d-df04-40d6-990d-469c4b6670e3`
- `/qa/profile/a71ae9b7-9885-4e95-ae6c-46f8e5df2682`
- `/qa/profiles/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/modules/a8217347-627d-4f75-9303-7d48c7cd424b`
- `/qa/projects/7ff5acd9-6ad3-4341-a2a6-1f6ede691ada/issues`
- `/qa/settings`
- `/sign-up`

## Top findings

Kept because each replay observed the reported symptom.

1. **critical** — Guest can save title and state changes on Apollo work items (`guest-can-save-work-item-edits`, confidence 0.97, role guest)
   - Expected: A project guest can open the work item but cannot save a title, description, or state change.
   - Actual: The list shows state and property controls disabled, but the full editor is writable. The guest title and state both persisted after reload, with activity lines that QA Guest se...
   - Replay: `replays/guest-can-save-work-item-edits.py`
2. **major** — Your work sidebar link opens a not-found page (`your-work-profile-not-found`, confidence 0.96, role member)
   - Expected: Your work opens the signed-in member's profile or work view.
   - Actual: The app's own Your work destination rendered Oops! Something went wrong and Sorry, the page you are looking for cannot be found.
   - Replay: `replays/your-work-profile-not-found.py`
3. **major** — Apollo Pages navigation hits a 500 from the pages API (`project-pages-api-500`, confidence 0.94, role member)
   - Expected: Project Pages loads without a server error.
   - Actual: The Pages screen rendered an empty-state, but the same-origin request to /api/workspaces/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages/ returned 500 and the console rep...
   - Replay: `replays/project-pages-api-500.py`
4. **major** — One comment submit stores two identical comments (`duplicate-comment-writes`, confidence 0.93, role member)
   - Expected: A single comment submit creates one comment on the work item.
   - Actual: After reload, APOLLO-4 showed two identical QA Member comments with the same text, a Comment created successfully toast, and two 201 POSTs to the comments endpoint.
   - Replay: `replays/duplicate-comment-writes.py`
5. **minor** — Work item create success View link goes to workspace settings (`create-success-view-opens-settings`, confidence 0.95, role member)
   - Expected: View opens the newly created work item.
   - Actual: The Success dialog said Work item created successfully and offered APOLLO-4, but View pointed at /qa/settings instead of the new work item.
   - Replay: `replays/create-success-view-opens-settings.py`

## Cost

- Spent: $1.223443
- Remaining: $2.776557
- Cap: $4.00
- Worst-case estimate before the next call: $1.034816

## Cost by phase

- plan: $0.002482
- explore: $0.098050
- journey: $0.656102
- adversarial: $0.151602
- review: $0.163024
- report: $0.152184

## Cost by model

- grok-4.3: $0.908235
- grok-4.6: $0.163024
- grok-4.7: $0.152184

## What to test next

- Re-test guest denial on a work item the guest did not create: attempt description as well as title and state on the full record, reload, and treat a Saved badge or activity line as a failed denial.
- Confirm guest create and comment are actually rejected, not only that list or comment controls look disabled.
- Add an existing work item that is not already in Cycle 1 (do not only create a new item pre-bound to the cycle) and confirm it lists after refresh.
- Reload APOLLO-2 after the guest title edits and confirm whether the long or empty title persisted.
- Retest project Pages as admin after the member pages list returned 500, and open the admin Your work profile URL.
- Re-read a module chip after refresh, and repeat a single comment submit while counting matching comments and write requests.
