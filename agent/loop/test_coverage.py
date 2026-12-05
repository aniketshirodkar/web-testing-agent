import unittest

from agent.loop.coverage import covered_journeys

BASE = "http://app.test"
BRIEF = "| Workspace member | m@example.com | pw |\n| Workspace guest | g@example.com | pw |"
PROJECTS = "/api/workspaces/qa/projects/"


def event(method, path, rows, status=200, **extra):
    return dict(method=method, path=path, rows=rows, status=status, **extra)


def step(role, *events):
    return {"role": role, "outcome": "ok", "action": {"type": "wait"},
            "journey_completed": "Create a project",
            "observation": {"url": BASE + "/qa/projects/", "journey_events": events}}


class CoverageTest(unittest.TestCase):
    def test_create_requires_same_role_authenticated_write_and_readback(self):
        name = ["Create a project"]
        project = {"id": "abc", "name": "QA project"}
        login = event("GET", "/api/users/me/", [{"email": "m@example.com"}])
        create = event("POST", PROJECTS, [project], 201)
        observe = event("GET", PROJECTS + "details/", [project])
        history = [step("member", login, create)]
        self.assertEqual(covered_journeys(name, history, BASE, BRIEF), [])
        self.assertEqual(covered_journeys(name, history + [step("guest", observe)], BASE, BRIEF), [])
        self.assertEqual(covered_journeys(name, history + [step("member", observe)], BASE, BRIEF), name)
        self.assertEqual(covered_journeys(name, [step("guest")], BASE, BRIEF), [])

    def test_work_item_update_requires_matching_persisted_value(self):
        names = ["Create and update a work item"]
        items = PROJECTS + "p/issues/"
        item = {"id": "i", "name": "Before", "description_html": "<p>desc</p>"}
        updated = dict(item, name="After")
        history = [step("member", event("GET", "/api/users/me/", [{"email": "m@example.com"}]),
                        event("POST", items, [item], 201), event("GET", items + "i/", [item]),
                        event("PATCH", items + "i/", [updated], changes={"name": "After"}))]
        self.assertEqual(covered_journeys(names, history + [step("member", event("GET", items+"i/", [item]))], BASE, BRIEF), [])
        self.assertEqual(covered_journeys(names, history + [step("member", event("GET", items+"i/", [updated]))], BASE, BRIEF), names)

    def test_cycle_requires_new_membership_and_readback(self):
        names = ["Add a work item to a cycle"]
        path = PROJECTS + "p/cycles/c/cycle-issues/"
        login = event("GET", "/api/users/me/", [{"email": "m@example.com"}])
        add = event("POST", path, [], 201, added=["i"])
        listing = event("GET", path, [{"issue": "i"}], complete_list=True)
        prior_empty = event("GET", path, [], complete_list=True)
        def covered(before):
            return covered_journeys(names, [step("member", login, before, add, listing)], BASE, BRIEF)
        self.assertEqual(covered(prior_empty), names)
        self.assertEqual(covered(listing), [])

    def test_create_counts_when_the_new_project_url_is_opened(self):
        name = ["Create a project"]
        project = {"id": "abc", "name": "QA project"}
        login = event("GET", "/api/users/me/", [{"email": "m@example.com"}])
        create = event("POST", PROJECTS, [project], 201)
        opened = {
            "role": "member",
            "outcome": "ok",
            "action": {"type": "click"},
            "observation": {"url": BASE + "/qa/projects/abc/issues/", "journey_events": []},
        }
        history = [step("member", login, create), opened]
        self.assertEqual(covered_journeys(name, history, BASE, BRIEF), name)

    def test_work_item_create_does_not_need_description_html(self):
        names = ["Create and update a work item"]
        items = PROJECTS + "p/issues/"
        item = {"id": "i", "name": "Before"}
        updated = dict(item, name="After")
        history = [step("member", event("GET", "/api/users/me/", [{"email": "m@example.com"}]),
                        event("POST", items, [item], 201), event("GET", items + "i/", [item]),
                        event("PATCH", items + "i/", [updated], changes={"name": "After"}))]
        self.assertEqual(
            covered_journeys(names, history + [step("member", event("GET", items + "i/", [updated]))], BASE, BRIEF),
            names,
        )

    def test_sign_in_counts_one_authenticated_role(self):
        login = event("GET", "/api/users/me/", [{"email": "m@example.com"}])
        self.assertEqual(covered_journeys(["Sign in"], [step("member", login)], BASE, BRIEF), ["Sign in"])

    def test_trial_email_counts_when_the_browser_slot_name_differs(self):
        brief = "| Workspace admin | admin@example.com | pw |\n| Workspace member | m@example.com | pw |"
        project = {"id": "abc", "name": "QA project"}
        history = [
            step("member", event("GET", "/api/users/me/", [{"email": "admin@example.com"}]),
                 event("POST", PROJECTS, [project], 201)),
            {
                "role": "member",
                "outcome": "ok",
                "action": {"type": "click"},
                "observation": {"url": BASE + "/qa/projects/abc/issues/", "journey_events": []},
            },
        ]
        self.assertEqual(
            covered_journeys(["Sign in", "Create a project"], history, BASE, brief),
            ["Sign in", "Create a project"],
        )

    def test_patch_204_on_created_item_counts_update(self):
        items = PROJECTS + "p/issues/"
        item = {"id": "i", "name": "Before"}
        history = [step("member", event("GET", "/api/users/me/", [{"email": "m@example.com"}]),
                        event("POST", items, [item], 201),
                        event("PATCH", items + "i/", [], 204, changes={"name": "After"}))]
        self.assertEqual(
            covered_journeys(["Create and update a work item"], history, BASE, BRIEF),
            ["Create and update a work item"],
        )

    def test_cycle_post_without_prior_list_counts(self):
        path = PROJECTS + "p/cycles/c/cycle-issues/"
        history = [step("member", event("GET", "/api/users/me/", [{"email": "m@example.com"}]),
                        event("POST", path, [], 201, added=["i"]))]
        self.assertEqual(
            covered_journeys(["Add a work item to a cycle"], history, BASE, BRIEF),
            ["Add a work item to a cycle"],
        )

    def test_cycle_post_of_id_already_in_complete_list_does_not_count(self):
        path = PROJECTS + "p/cycles/c/cycle-issues/"
        history = [step("member", event("GET", "/api/users/me/", [{"email": "m@example.com"}]),
                        event("GET", path, [{"issue": "i"}], complete_list=True),
                        event("POST", path, [], 201, added=["i"]))]
        self.assertEqual(
            covered_journeys(["Add a work item to a cycle"], history, BASE, BRIEF),
            [],
        )

    def test_sign_in_counts_admin_email_on_member_slot(self):
        brief = "| Workspace admin | admin@example.com | pw |\n| Workspace member | m@example.com | pw |"
        login = event("GET", "/api/users/me/", [{"email": "admin@example.com"}])
        self.assertEqual(
            covered_journeys(["Sign in"], [step("member", login)], BASE, brief),
            ["Sign in"],
        )

    def test_create_counts_empty_post_201_when_name_is_read_back(self):
        name = ["Create a project"]
        login = event("GET", "/api/users/me/", [{"email": "m@example.com"}])
        create = event("POST", PROJECTS, [], 201, changes={"name": "Trial Project"})
        project = {"id": "abc", "name": "Trial Project"}
        history = [step("member", login, create)]
        self.assertEqual(covered_journeys(name, history, BASE, BRIEF), [])
        self.assertEqual(
            covered_journeys(
                name, history + [step("member", event("GET", PROJECTS + "details/", [project]))], BASE, BRIEF
            ),
            name,
        )
        self.assertEqual(
            covered_journeys(name, history + [step("member", event("GET", PROJECTS, [project]))], BASE, BRIEF),
            name,
        )
        opened = {
            "role": "member",
            "outcome": "ok",
            "action": {"type": "click"},
            "observation": {
                "url": BASE + "/qa/projects/abc/issues/",
                "journey_events": [event("GET", PROJECTS, [project])],
            },
        }
        self.assertEqual(covered_journeys(name, history + [opened], BASE, BRIEF), name)
        listed = {
            "role": "member",
            "outcome": "ok",
            "action": {"type": "navigate"},
            "observation": {
                "url": BASE + "/qa/projects/",
                "journey_events": [],
                "accessibility_summary": '- link "💼 Trial Project"\n- row "Trial Project"',
            },
        }
        self.assertEqual(covered_journeys(name, history + [listed], BASE, BRIEF), name)

    def test_guest_patch_204_does_not_count_as_denied(self):
        item = PROJECTS + "p/issues/i/"
        history = [step("guest",
                        event("GET", "/api/users/me/", [{"id": "g", "email": "g@example.com"}]),
                        event("GET", item, [{"id": "i", "name": "Draft", "created_by": "owner"}]),
                        event("PATCH", item, [], 204, changes={"name": "Hacked"}))]
        self.assertEqual(
            covered_journeys(["Guest is denied a change"], history, BASE, BRIEF),
            [],
        )

    def test_guest_patch_403_on_another_users_item_counts_as_denied(self):
        item = PROJECTS + "p/issues/i/"
        other = PROJECTS + "p/issues/j/"
        history = [step("guest",
                        event("GET", "/api/users/me/", [{"id": "g", "email": "g@example.com"}]),
                        event("GET", item, [{"id": "i", "name": "Draft", "created_by": "owner"}]),
                        event("PATCH", item, [], 204, changes={"name": "Hacked"}),
                        event("GET", other, [{"id": "j", "name": "Other", "created_by": "owner"}]),
                        event("PATCH", other, [], 403, changes={"name": "Nope"}))]
        self.assertEqual(
            covered_journeys(["Guest is denied a change"], history, BASE, BRIEF),
            ["Guest is denied a change"],
        )
