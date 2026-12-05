# QA summary

- Run: `twenty_cold_2`
- Stop: completed (complete). The run finished every phase.
- Steps: 95 of cap 200
- Brief: # Twenty trial Twenty is an open-source CRM. People sign in and keep track of people, companies, and opportunities. The local app is at http://localhost:3000, from the official Twenty docker compose (project twentyhq/twenty, image v2.66....

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: none
- Journeys not covered: Sign in, Create a company, Create a person and link it, Create an opportunity

## Top findings

None. A finding is listed only when its replay observes the reported symptom.

## Cost

- Spent: $2.104339
- Remaining: $1.895661
- Cap: $4.00
- Worst-case estimate before the next call: $1.436612

## Cost by phase

- plan: $0.001077
- explore: $0.002457
- journey: $1.515176
- adversarial: $0.052568
- review: $0.266092
- report: $0.266970

## Cost by model

- grok-4.3: $1.571277
- grok-4.6: $0.266092
- grok-4.7: $0.266970

## What to test next

- As guest, open People and Opportunities and confirm Create is absent, then open a company, person, and opportunity and confirm fields and relations cannot be edited or deleted
- Finish the person-company link both ways: set it on create, reopen the person and the company, and confirm the relation shows on both
- Create an opportunity with both company and point of contact set, reopen it, and confirm both associations persist
- As guest, try a direct record URL and in-record relation or inline edit to see if write permission is enforced beyond hidden buttons
- In admin settings, confirm the Guest role cannot create or update companies, people, or opportunities, and compare member edit of records they do not own
- Duplicate-name create, required-field validation, and logout reliability after the welcome redirect
