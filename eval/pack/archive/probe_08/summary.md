# QA summary

- Run: `probe_08`
- Stop: completed (complete). The run finished every phase.
- Steps: 41 of cap 55
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: none
- Journeys not covered: Guest is denied a change

## Top findings

Kept because each replay observed the reported symptom.

1. **critical** — Guest can open another person's work item by changing the browse sequence (`guest-browse-sequence-opens-other-item`, confidence 0.95, role guest)
   - Expected: A project guest cannot open another person's work item by changing only the sequence in /browse/{IDENTIFIER}-{seq}. /qa/browse/APOLLO-2/ should be denied.
   - Actual: As guest, /qa/browse/APOLLO-2/ opened Wire the telemetry dashboard in the work item title instead of denying access.
   - Replay: `replays/guest-browse-sequence-opens-other-item.py` (re-keep on the same trace)
2. **critical** — Guest can save a work item title change (`guest-title-write-persists`, confidence 0.96, role guest)
   - Expected: A project guest cannot save a title, description, or state change. After reload the original title Review guest access rules remains and activity does not record a guest edit.
   - Actual: The detail view exposes an editable title (and enabled State/Priority controls, unlike the disabled list). Typing auto-saves. After refresh the title is Guest edit attempt, stat...
   - Replay: `replays/guest-title-write-persists.py`
3. **minor** — Work items list throws JSON parse error for display properties (`work-item-display-properties-json-error`, confidence 0.86, role guest)
   - Expected: The work items list loads without console errors.
   - Actual: Console reports Unable to read work item display properties SyntaxError: Unexpected end of JSON input. The same error also appears for the admin on this list.
   - Replay: `replays/work-item-display-properties-json-error.py`

## Cost

- Spent: $0.571702
- Remaining: $3.428298
- Cap: $4.00
- Worst-case estimate before the next call: $0.272550

## Cost by phase

- plan: $0.003383
- explore: $0.031093
- journey: $0.069497
- adversarial: $0.309031
- review: $0.084042
- report: $0.074656

## Cost by model

- grok-4.3: $0.413004
- grok-4.6: $0.084042
- grok-4.7: $0.074656

## What to test next

- Comment as a member and confirm the guest Comment control stays disabled and posts nothing
- Guest state, description, and property writes on the detail page, then reload and read the activity log
- Add an existing work item to Cycle 1 with a picker, complete one item, and check completed versus total
- Whether a guest list refresh shows a work item an admin just created
- Double-click Save on New work item before the first request finishes
