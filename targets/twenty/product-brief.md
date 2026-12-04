# Twenty trial

Twenty is an open-source CRM. People sign in and keep track of people, companies, and opportunities.

The local app is at http://localhost:3000, from the official Twenty docker compose (project twentyhq/twenty, image v2.66.3). Email and password sign-in is enabled. There is no mail server, so do not use email invites.

Open http://localhost:3000 and sign in with one of the accounts below. After sign-in you land in the workspace **WTA Twenty**. The instance is seeded with sample companies (Airbnb, Anthropic, Figma, Notion, Stripe), people, and opportunities.

Passwords are also in `targets/twenty/accounts.env` (gitignored).

## Accounts

| Role | Email | Password |
| --- | --- | --- |
| Admin | admin@twenty.local | TwentyAdmin1! |
| Member | member@twenty.local | TwentyMember1! |
| Guest | guest@twenty.local | TwentyGuest1! |

The admin owns the workspace and has the built-in Admin role. The member has the built-in Member role and can create and edit records. The guest has a custom Guest role: they can see companies, people, and opportunities, and they cannot create or edit records.

## Journeys

1. **Sign in.** Sign out if needed, then sign in with an account from the table above. Confirm you are in the CRM and can see people, companies, and opportunities.
2. **Create a company.** Create a company with a name. Confirm it appears in the company list and opens again with that name.
3. **Create a person and link it.** Create a person and link that person to the company. Confirm the link shows on the person and on the company.
4. **Create an opportunity.** Create an opportunity and associate it with the company or the person. Confirm the opportunity is saved and shows that association.

## Permission check

Guests cannot edit records they do not own. The Guest role cannot create or edit companies, people, or opportunities at all.
