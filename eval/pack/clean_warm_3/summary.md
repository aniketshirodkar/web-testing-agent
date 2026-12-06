# QA summary

- Run: `clean_warm_3`
- Stop: completed (complete). The run finished every phase.
- Steps: 75 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item, Comment, Add a work item to a cycle
- Journeys not covered: Guest is denied a change

## Pages seen but not opened

Computed from this run's trace. These twelve runs finished before the summary gained this section.

10 same-origin links appeared in snapshots and were never opened:

- `/qa/browse/APOLLO-1`
- `/qa/browse/APOLLO-2`
- `/qa/browse/APOLLO-3`
- `/qa/notifications`
- `/qa/profile/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/profiles/389cd637-b1a3-4f6f-ba79-a2be60d3e25c`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/cycles/6553aaa4-102d-4cd9-bf43-34d812914208`
- `/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/modules/a8217347-627d-4f75-9303-7d48c7cd424b`
- `/qa/projects/dbb8317b-9067-4003-83fe-9dd93f91c043/issues`
- `/sign-up`

## Top findings

Kept because each replay observed the reported symptom.

1. **major** — Refreshing a work item after adding a comment creates a second identical comment (`comment-duplicates-on-refresh`, confidence 0.90, role admin)
   - Expected: Reload keeps a single stored comment and does not POST again.
   - Actual: After refresh the Success dialog returns, the same comment body is listed twice, and another POST to the comments endpoint returns 201.
   - Replay: `replays/comment-duplicates-on-refresh.py`
2. **minor** — Required form field has no accessible label: input[type=text] required placeholder="Project name" (`unlabeled-required-input-type-text-required-placeholder-project-name`, confidence 0.80, role admin)
   - Expected: A required field has a label, aria-label, or aria-labelledby. A placeholder is not a label.
   - Actual: The field input[type=text] required placeholder="Project name" has no programmatic label.
   - Replay: `replays/unlabeled-required-input-type-text-required-placeholder-project-name.py`

## Cost

- Spent: $1.159704
- Remaining: $2.840296
- Cap: $4.00
- Worst-case estimate before the next call: $0.945036

## Cost by phase

- plan: $0.003306
- explore: $0.134421
- journey: $0.479043
- adversarial: $0.253883
- review: $0.150768
- report: $0.138284

## Cost by model

- grok-4.3: $0.870652
- grok-4.6: $0.150768
- grok-4.7: $0.138284

## What to test next

- Guest full-screen denial: open the browse URL for a work item the guest did not create, attempt a title, description, and state save, then reload. Disabled list or side-peek controls are not proof ...
- Cycle page add: from Cycle 1, use Add work item and confirm whether an existing item can be attached or only a new item is created. Also confirm the item assigned from the detail page is listed on ...
- Comment idempotency: add one comment, reload, and double-click Comment. Confirm a single comment remains and a second write is not posted.
- Create submit idempotency: double-click Save with a valid title and confirm only one work item is created.
- Title length: save a title past 255 from create and from the detail counter, and check for an inline error versus Saving followed by a rejected update.
- Project pages: do not treat the empty state as a successful list until the pages request succeeds, then create a page and reload.
- Member Your work: follow the sidebar profile link and confirm it opens a profile rather than an error page.
- Description update: change a work item description, reload, and confirm the new text sticks.
