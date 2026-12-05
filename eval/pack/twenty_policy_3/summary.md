# QA summary

- Run: `twenty_policy_3`
- Stop: completed (complete). The run finished every phase.
- Steps: 77 of cap 200
- Brief: # Twenty trial Twenty is an open-source CRM. People sign in and keep track of people, companies, and opportunities. The local app is at http://localhost:3000, from the official Twenty docker compose (project twentyhq/twenty, image v2.66....

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, review, report
- Journeys covered: Sign in, Create a company, Create a person and link it
- Journeys not covered: Create an opportunity

## Top findings

None. A finding is listed only when its replay observes the reported symptom.

## Cost

- Spent: $1.870407
- Remaining: $2.129593
- Cap: $4.00
- Worst-case estimate before the next call: $1.308012

## Cost by phase

- plan: $0.001516
- explore: $0.013571
- journey: $0.968380
- adversarial: $0.398292
- review: $0.242914
- report: $0.245734

## Cost by model

- grok-4.3: $1.381759
- grok-4.6: $0.242914
- grok-4.7: $0.245734

## What to test next

- Sign out explicitly, then sign in as admin, member, and guest from the welcome form and confirm each role's create affordances
- Create an opportunity, link it to a company or person, and confirm the association on both records after reload
- Reopen the linked company and confirm the new person appears there, not only on the person
- As guest, attempt inline and detail edits on a record they do not own, reload, and check the value and activity log
- Close the post-create side panel, refresh, and reopen by record id so duplicate display names are not treated as one row
- Reproduce the opportunities board painting empty until refresh, and check people and companies for the same first-paint gap
- On a member create form, enter a non-numeric amount and double-click Create to check validation and duplicate submits
