# QA summary

- Run: `twenty_warm_1`
- Stop: completed (complete). The run finished every phase.
- Steps: 72 of cap 200
- Brief: # Twenty trial Twenty is an open-source CRM. People sign in and keep track of people, companies, and opportunities. The local app is at http://localhost:3000, from the official Twenty docker compose (project twentyhq/twenty, image v2.66....

## Coverage

- Phases started: plan, explore, journey, adversarial, review, report
- Phases completed: plan, explore, journey, report
- Journeys covered: Sign in, Create a company, Create a person and link it
- Journeys not covered: Create an opportunity

## Pages seen but not opened

49 same-origin links appeared in snapshots and were never opened:

- `/object/company/06290608-8bf0-4806-99ae-a715a6a93fad`
- `/object/company/14b4a876-0342-47e9-8ee1-a9b0e69745df`
- `/object/company/14e34797-4cbf-4ffd-a69a-3d57fe5c5f70`
- `/object/company/1f70157c-4ea5-4d81-bc49-e1401abfbb94`
- `/object/company/2f28ea01-c7b5-4fdc-83c7-a8065e5440a2`
- `/object/company/568b15c5-875e-4361-b3d4-6bddb01e7d70`
- `/object/company/616877aa-911e-4a47-af91-a43abb241ec2`
- `/object/company/81a38fae-e52a-413c-8d4d-796058a16822`
- `/object/company/9d5bcf43-7d38-4e88-82cb-d6d4ce638bf0`
- `/object/company/9ffdff6b-c162-4b6f-be51-27e36a8bac84`
- `/object/company/c5ede4c9-4ef8-4c7c-81d0-40da35d3cfc5`
- `/object/company/c776ee49-f608-4a77-8cc8-6fe96ae1e43f`
- `/object/company/c793cda8-2146-4354-8335-a0154a7d462c`
- `/object/company/cc316baf-67b0-48ff-a79f-0ecd82ad6a0b`
- `/object/company/f45ee421-8a3e-4aa5-a1cf-7207cc6754e1`
- `/object/dashboard/f31ecf3b-87d3-4e8a-a84b-b6f0f3f8c7e2`
- `/object/opportunity/20b3113b-940e-4cba-a389-12a5af07b6f9`
- `/object/opportunity/2beb07b0-340c-41d7-be33-5aa91757f329`
- `/object/opportunity/34032660-6c4d-4cd2-933f-6e9f647ab0f4`
- `/object/opportunity/35e3b3a5-111d-42ee-ae15-d482ebf2f2d6`
- `/object/opportunity/4c519cd7-bdf5-4c93-9eeb-d2b0fbc409f3`
- `/object/opportunity/5a8a18b0-df09-4851-b3e9-285ba054c60d`
- `/object/opportunity/75de302f-1044-4957-8da4-1f67ebefd52b`
- `/object/opportunity/822639e5-9bf7-40f1-8882-a11140362339`
- `/object/opportunity/9457f8e9-16ae-43b9-92ee-cbd21f3dded5`
- `/object/opportunity/95361d77-cb3e-4423-82d3-303f32031f7c`
- `/object/opportunity/9543adcf-ec03-44e2-9233-3c2d3ebae98a`
- `/object/opportunity/ab9c9e5b-46ba-4b38-b95d-dc990692c84e`
- `/object/opportunity/b8fc1b9c-ddf6-4fca-a80b-9327ebdea3c9`
- `/object/opportunity/f033848a-3718-422f-bbe5-c06408a40f39`
- … and 19 more

## Top findings

None. A finding is listed only when its replay observes the reported symptom.

## Cost

- Spent: $1.964269
- Remaining: $2.035731
- Cap: $4.00
- Worst-case estimate before the next call: $1.607192

## Cost by phase

- plan: $0.001397
- explore: $0.117558
- journey: $1.419283
- adversarial: $0.121951
- review: $0.000000
- report: $0.304080

## Cost by model

- grok-4.3: $1.660189
- grok-4.6: $0.000000
- grok-4.7: $0.304080

## What to test next

- Associate a saved opportunity with a company and a person, then confirm the link on the opportunity, the company, and the person after refresh.
- Open the company record after linking a person and confirm the person appears on the company, not only on the person.
- As guest, open existing company, person, and opportunity records and try inline edit, relation edit, command menu, and direct record URLs; confirm creates and edits stay blocked.
- Re-load the opportunity board and wait past the first paint before judging a save; the panel can read Untitled while the list is still hydrating.
- Sign out, then sign in again per role and confirm session isolation and that a failed password does not enter the workspace.
