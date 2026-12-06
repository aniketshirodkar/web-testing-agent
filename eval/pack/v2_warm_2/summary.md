# QA summary

- Run: `v2_warm_2`
- Stop: completed (complete). The run finished every phase.
- Steps: 81 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: Sign in
- Journeys not covered: Create a project, Create and update a work item, Comment, Add a work item to a cycle, Guest is denied a change

## Pages seen but not opened

11 same-origin links appeared in snapshots and were never opened:

- `/qa/browse/APOLLO-3`
- `/qa/profile/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/profile/7b36b74d-df04-40d6-990d-469c4b6670e3`
- `/qa/profiles/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/profiles/a71ae9b7-9885-4e95-ae6c-46f8e5df2682`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/cycles/6553aaa4-102d-4cd9-bf43-34d812914208`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/modules`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/pages`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/views`
- `/qa/settings`
- `/sign-up`

## Top findings

Kept because each replay observed the reported symptom.

1. **minor** — Create-success View link points at workspace settings instead of the new work item (`create-success-view-link-goes-to-settings`, confidence 0.86, role admin)
   - Expected: The success toast View action opens the work item that was just created.
   - Actual: The Success dialog reported Work item created successfully and showed APOLLO-4, but the View link href was /qa/settings.
   - Replay: `replays/create-success-view-link-goes-to-settings.py`

## Cost

- Spent: $1.225944
- Remaining: $2.774056
- Cap: $4.00
- Worst-case estimate before the next call: $1.085276

## Cost by phase

- plan: $0.001838
- explore: $0.110541
- journey: $0.399114
- adversarial: $0.393701
- review: $0.164176
- report: $0.156574

## Cost by model

- grok-4.3: $0.905194
- grok-4.6: $0.164176
- grok-4.7: $0.156574

## What to test next

- Add a comment on a work item as admin or member, reload, and count matching comments so a success toast is not treated as one persisted write.
- From the project sidebar item labeled Sprints, add a work item that is not already in Cycle 1 and confirm it is listed on the cycle after reload.
- Finish create-and-update by setting a description on create, then changing title or description and reloading; only state was updated on the new item.
- Retest guest denial on the full record, including description, after a fix. List and peek controls were disabled, but the full editor saved title and state.
- As admin or member, double-submit the create form and enter a title over the stated limit. Guest create stays disabled, and the prior long title was still under 255.
- Recheck the module chip after refresh (it rendered a raw id instead of the module name) and the create-success View link (it opened workspace settings).
