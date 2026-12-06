# QA summary

- Run: `twenty_cold_1`
- Stop: budget (partial). Stopped before a model call whose worst-case cost exceeded the remaining budget. No further model call was made.
- Steps: 135 of cap 200
- Brief: # Twenty trial Twenty is an open-source CRM. People sign in and keep track of people, companies, and opportunities. The local app is at http://localhost:3000, from the official Twenty docker compose (project twentyhq/twenty, image v2.66....

## Coverage

- Phases started: plan, explore, journey, adversarial
- Phases completed: plan, explore, journey
- Journeys covered: Sign in, Create a company, Create a person and link it
- Journeys not covered: Create an opportunity

## Pages seen but not opened

42 same-origin links appeared in snapshots and were never opened:

- `/object/company/06290608-8bf0-4806-99ae-a715a6a93fad`
- `/object/company/14b4a876-0342-47e9-8ee1-a9b0e69745df`
- `/object/company/14e34797-4cbf-4ffd-a69a-3d57fe5c5f70`
- `/object/company/1f70157c-4ea5-4d81-bc49-e1401abfbb94`
- `/object/company/568b15c5-875e-4361-b3d4-6bddb01e7d70`
- `/object/company/616877aa-911e-4a47-af91-a43abb241ec2`
- `/object/company/9d5bcf43-7d38-4e88-82cb-d6d4ce638bf0`
- `/object/company/9ffdff6b-c162-4b6f-be51-27e36a8bac84`
- `/object/company/c5ede4c9-4ef8-4c7c-81d0-40da35d3cfc5`
- `/object/company/c776ee49-f608-4a77-8cc8-6fe96ae1e43f`
- `/object/company/c793cda8-2146-4354-8335-a0154a7d462c`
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
- `/object/opportunity/9543adcf-ec03-44e2-9233-3c2d3ebae98a`
- `/object/opportunity/ab9c9e5b-46ba-4b38-b95d-dc990692c84e`
- `/object/opportunity/f033848a-3718-422f-bbe5-c06408a40f39`
- `/object/opportunity/fc747edc-cb00-4078-8d6b-1fab2611dae4`
- `/object/person/42c67353-b918-4b8f-9995-ae187701e6ce`
- `/object/person/63a90911-67c8-49aa-8c65-d1d4c19db871`
- `/object/person/6db1ea7e-8679-4b7d-8713-311abb8e47db`
- `/object/person/765f3c49-837e-4729-9f61-0655afd3e944`
- … and 12 more

## Top findings

None. A finding is listed only when its replay observes the reported symptom.

## Cost

- Spent: $3.551489
- Remaining: $0.448511
- Cap: $4.00
- Worst-case estimate before the next call: $2.944860

## Cost by phase

- plan: $0.001169
- explore: $0.067372
- journey: $3.270323
- adversarial: $0.212624

## Cost by model

- grok-4.3: $3.551489

## What to test next

- Create an opportunity
