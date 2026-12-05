# QA summary

- Run: `twenty_policy_2`
- Stop: completed (complete). The run finished every phase.
- Steps: 50 of cap 200
- Brief: # Twenty trial Twenty is an open-source CRM. People sign in and keep track of people, companies, and opportunities. The local app is at http://localhost:3000, from the official Twenty docker compose (project twentyhq/twenty, image v2.66....

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, adversarial, review, report
- Journeys covered: none
- Journeys not covered: Sign in, Create a company, Create a person and link it, Create an opportunity

## Top findings

None. A finding is listed only when its replay observes the reported symptom.

## Cost

- Spent: $1.059665
- Remaining: $2.940335
- Cap: $4.00
- Worst-case estimate before the next call: $0.426376

## Cost by phase

- plan: $0.001648
- explore: $0.003741
- journey: $0.694375
- adversarial: $0.058549
- review: $0.149864
- report: $0.151488

## Cost by model

- grok-4.3: $0.758313
- grok-4.6: $0.149864
- grok-4.7: $0.151488

## What to test next

- Create an opportunity, associate it with a company or person, and confirm the link on both records.
- Reopen the person record and link it to a company from the open panel, then confirm the link on the person and the company.
- Sign out and sign in as member, then confirm Created by is the member before treating creates or denials as that role.
- As guest, try create and edit on companies, people, and opportunities from the list and the detail surface, reload, and check the saved value.
- Reopen a guest company side panel without refreshing to see if it stays empty.
