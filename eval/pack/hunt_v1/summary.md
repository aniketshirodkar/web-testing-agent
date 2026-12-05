# QA summary

- Run: `hunt_v1`
- Stop: completed (complete). The run finished every phase.
- Steps: 84 of cap 200
- Brief: # Plane trial Plane is an open-source work tracker. People sign in, work in a workspace, and track work inside projects. A project holds work items, cycles (time boxes), and modules (groupings of work). This trial is the local instance a...

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: Sign in, Create a project, Create and update a work item, Comment, Add a work item to a cycle
- Journeys not covered: Guest is denied a change

## Top findings

Replay was re-run with URL-first bootstrap after this trace completed. All five proposed findings reproduced (exit 42):

1. **Your work sidebar link 404s for workspace member** (major, functional) — seed-01
2. **Apollo Pages API returns HTTP 500** (major, reliability) — seed-03
3. **Work item comment is duplicated after refresh** (major, data-integrity) — seed-07
4. **Guest work item detail is editable and appears to auto-save** (major, security) — seed-09
5. **Work items list throws JSON parse error for display properties** (minor, reliability) — seed-02

## Cost

- Spent: $1.050742
- Remaining: $2.949258
- Cap: $4.00
- Worst-case estimate before the next call: $0.425304

## Cost by phase

- plan: $0.001274
- explore: $0.060592
- journey: $0.637958
- adversarial: $0.090516
- review: $0.133026
- report: $0.127376

## Cost by model

- grok-4.3: $0.790340
- grok-4.6: $0.133026
- grok-4.7: $0.127376

## What to test next

- Guest detail denial: as guest, try to change title, description, and state on a work item the guest did not create, reload, and confirm nothing persisted. List controls were disabled, but the detai...
- Member-only session: later create, update, and comment steps ran while signed in as admin. Repeat those as the member and confirm one comment is stored once.
- Add an existing Apollo work item to Cycle 1 and to module Core. Cycle Add work item opened a create-new dialog instead of attaching an item already in the project.
- Reproduce the Your work not-found page and the Pages list HTTP 500 as admin and guest, and open project Settings, which was not in the project sidebar.
- Double-submit Save on an open create-work-item dialog after a real navigation. The adversarial phase stayed on a blank page and never reached a form.
