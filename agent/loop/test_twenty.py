import unittest

from agent.loop.twenty import covered_crm_journeys

BASE = "http://localhost:3000"
BRIEF = """# Twenty trial

| Role | Email | Password |
| --- | --- | --- |
| Admin | admin@twenty.local | TwentyAdmin1! |
| Member | member@twenty.local | TwentyMember1! |
| Guest | guest@twenty.local | TwentyGuest1! |

## Journeys

1. **Sign in.** Sign out if needed.
2. **Create a company.** Create a company with a name.
3. **Create a person and link it.** Create a person and link that person to the company.
4. **Create an opportunity.** Create an opportunity and associate it with the company or the person.
"""

JOURNEYS = [
    "Sign in",
    "Create a company",
    "Create a person and link it",
    "Create an opportunity",
]


def event(field, rows, **extra):
    return dict(field=field, rows=rows, **extra)


def step(role, *events, url="/objects/companies", outcome="ok"):
    return {
        "role": role,
        "outcome": outcome,
        "action": {"type": "wait"},
        "observation": {"url": BASE + url, "crm_events": list(events)},
    }


class TwentyCoverageTest(unittest.TestCase):
    def test_unauthenticated_creates_do_not_count(self):
        history = [
            step(
                "member",
                event("createCompany", [{"id": "c1", "name": "Test Company"}]),
                event("company", [{"id": "c1", "name": "Test Company", "people": []}]),
            )
        ]
        self.assertEqual(covered_crm_journeys(JOURNEYS, history, BASE, BRIEF), [])

    def test_sign_in_requires_trial_email_and_crm_page(self):
        login = event("currentUser", [{"id": "u1", "email": "member@twenty.local"}])
        welcome = step("member", login, url="/welcome")
        self.assertEqual(covered_crm_journeys(["Sign in"], [welcome], BASE, BRIEF), [])
        opened = step("member", url="/objects/companies")
        self.assertEqual(
            covered_crm_journeys(["Sign in"], [welcome, opened], BASE, BRIEF),
            ["Sign in"],
        )

    def test_nested_email_counts_as_sign_in(self):
        login = event(
            "me",
            [{"id": "u1", "emails": {"primaryEmail": "Admin@twenty.local"}}],
        )
        history = [step("admin", login, url="/objects/people")]
        self.assertEqual(covered_crm_journeys(["Sign in"], history, BASE, BRIEF), ["Sign in"])

    def test_unknown_email_does_not_sign_in(self):
        login = event("currentUser", [{"id": "u1", "email": "other@example.com"}])
        history = [step("member", login)]
        self.assertEqual(covered_crm_journeys(["Sign in"], history, BASE, BRIEF), [])

    def test_create_company_requires_authenticated_write_and_readback(self):
        login = event("currentUser", [{"id": "u1", "email": "member@twenty.local"}])
        create = event("createCompany", [{"id": "c1", "name": "Test Company"}])
        read = event("companies", [{"id": "c1", "name": "Test Company"}])
        history = [step("member", login, create)]
        self.assertEqual(
            covered_crm_journeys(["Sign in", "Create a company"], history, BASE, BRIEF),
            ["Sign in"],
        )
        self.assertEqual(
            covered_crm_journeys(
                ["Sign in", "Create a company"],
                history + [step("member", read)],
                BASE,
                BRIEF,
            ),
            ["Sign in", "Create a company"],
        )

    def test_create_company_counts_when_the_record_url_is_opened(self):
        history = [
            step(
                "member",
                event("currentUser", [{"id": "u1", "email": "member@twenty.local"}]),
                event("createCompany", [{"id": "c1", "name": "Test Company"}]),
                url="/objects/companies?panel=%2Fobject%2Fcompany%2Fc1",
            )
        ]
        self.assertEqual(
            covered_crm_journeys(["Create a company"], history, BASE, BRIEF),
            ["Create a company"],
        )

    def test_create_person_link_requires_both_sides(self):
        login = event("currentUser", [{"id": "u1", "email": "member@twenty.local"}])
        company = event("createCompany", [{"id": "c1", "name": "Acme"}])
        person = event("createPerson", [{"id": "p1", "companyId": "c1"}])
        person_read = event("people", [{"id": "p1", "companyId": "c1"}])
        company_read = event("company", [{"id": "c1", "name": "Acme", "people": ["p1"]}])
        names = ["Create a person and link it"]
        partial = [step("member", login, company, person, person_read)]
        self.assertEqual(covered_crm_journeys(names, partial, BASE, BRIEF), [])
        self.assertEqual(
            covered_crm_journeys(names, partial + [step("member", company_read)], BASE, BRIEF),
            names,
        )

    def test_create_opportunity_counts_on_readback_without_association_ids(self):
        names = ["Create an opportunity"]
        history = [
            step(
                "member",
                event("currentUser", [{"id": "u1", "email": "member@twenty.local"}]),
                event("createOpportunity", [{"id": "o1", "name": "Deal"}]),
                event("opportunity", [{"id": "o1", "name": "Deal"}]),
            )
        ]
        self.assertEqual(covered_crm_journeys(names, history, BASE, BRIEF), names)

    def test_create_opportunity_counts_when_the_record_url_is_opened(self):
        history = [
            step(
                "member",
                event("currentUser", [{"id": "u1", "email": "member@twenty.local"}]),
                event("createOpportunity", [{"id": "o1", "name": "Deal"}]),
                url="/objects/opportunities?panel=%2Fobject%2Fopportunity%2Fo1",
            )
        ]
        self.assertEqual(
            covered_crm_journeys(["Create an opportunity"], history, BASE, BRIEF),
            ["Create an opportunity"],
        )

    def test_guest_create_does_not_count_as_create_company(self):
        history = [
            step(
                "guest",
                event("currentUser", [{"id": "g1", "email": "guest@twenty.local"}]),
                event("createCompany", [{"id": "c1", "name": "Hacked"}]),
                event("company", [{"id": "c1", "name": "Hacked"}]),
            )
        ]
        self.assertEqual(
            covered_crm_journeys(["Sign in", "Create a company"], history, BASE, BRIEF),
            ["Sign in"],
        )

    def test_guest_denied_write_counts_only_when_denied(self):
        names = ["Guest is denied a change"]
        login = event("currentUser", [{"id": "g1", "email": "guest@twenty.local"}])
        denied = event("createCompany", [], denied=True)
        succeeded = event("createCompany", [{"id": "c1", "name": "Hacked"}])
        self.assertEqual(
            covered_crm_journeys(names, [step("guest", login, denied)], BASE, BRIEF),
            names,
        )
        self.assertEqual(
            covered_crm_journeys(names, [step("guest", login, succeeded)], BASE, BRIEF),
            [],
        )

    def test_full_member_path_matches_brief_names(self):
        history = [
            step(
                "member",
                event("currentUser", [{"id": "u1", "email": "member@twenty.local"}]),
                event("createCompany", [{"id": "c1", "name": "Test Company", "people": []}]),
                event("company", [{"id": "c1", "name": "Test Company", "people": ["p1"]}]),
                event("createPerson", [{"id": "p1", "companyId": "c1"}]),
                event("person", [{"id": "p1", "companyId": "c1"}]),
                event("createOpportunity", [{"id": "o1", "name": "Deal", "companyId": "c1"}]),
                event("opportunities", [{"id": "o1", "name": "Deal", "companyId": "c1"}]),
            )
        ]
        self.assertEqual(covered_crm_journeys(JOURNEYS, history, BASE, BRIEF), JOURNEYS)
