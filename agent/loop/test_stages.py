"""Seeded traces through the stage gates that changed. No browser, no network."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent.findings.model import Finding
from agent.findings.replay import make_replay
from agent.loop import runner
from agent.loop.summary import _unopened_pages
from agent.loop.twenty import covered_crm_journeys
from eval.harness import score_run
from eval.metrics import page_coverage


def _row(step, phase, action, *, role="member", outcome="ok", url="http://localhost:8080/app/", **obs):
    observation = {
        "url": url,
        "status": 200,
        "screenshot": "",
        "console_errors": [],
        "failed_requests": [],
        "accessibility_summary": "",
    }
    observation.update(obs)
    return {
        "step": step,
        "phase": phase,
        "role": role,
        "intent": "",
        "action": action,
        "observation": observation,
        "outcome": outcome,
        "finding_ids": [],
    }


def _act(kind, target="", value=""):
    return {"type": kind, "target": target, "value": value}


class SeededStageTests(unittest.TestCase):
    def test_adversarial_gate_requires_the_new_behaviours(self):
        complete = [
            _row(1, "adversarial", _act("select", "State", "Done"),
                 url="http://localhost:8080/orders"),
            _row(2, "adversarial", _act("refresh"), url="http://localhost:8080/orders"),
            _row(3, "adversarial", _act("new_tab")),
            _row(4, "adversarial", _act("back")),
            _row(5, "adversarial", _act("double_click", "Save")),
            _row(6, "adversarial", _act("type", "Quantity", "-1")),
            _row(7, "adversarial", _act("navigate", "http://localhost:8080/records/4"),
                 url="http://localhost:8080/records/4"),
            _row(8, "adversarial", _act("navigate", "http://localhost:8080/records/5"),
                 url="http://localhost:8080/records/5", role="guest"),
            _row(9, "adversarial", _act("click", "Invite members"), role="guest"),
        ]
        self.assertEqual(runner._phase_none_blocked("adversarial", complete, "guest", []), "")
        blocked = runner._phase_none_blocked("adversarial", complete[:-1], "guest", [])
        self.assertIn("Invite", blocked)
        distant = complete[:6] + [
            _row(7, "adversarial", _act("navigate", "http://localhost:8080/records/4"),
                 url="http://localhost:8080/records/4"),
            _row(8, "adversarial", _act("navigate", "http://localhost:8080/records/99"),
                 url="http://localhost:8080/records/99", role="guest"),
        ] + complete[8:]
        self.assertIn("id changed", runner._phase_none_blocked("adversarial", distant, "guest", []))
        same_role = complete[:6] + [
            _row(7, "adversarial", _act("navigate", "http://localhost:8080/records/4"),
                 url="http://localhost:8080/records/4"),
            _row(8, "adversarial", _act("navigate", "http://localhost:8080/records/5"),
                 url="http://localhost:8080/records/5"),
        ] + complete[8:]
        self.assertIn("id changed", runner._phase_none_blocked("adversarial", same_role, "guest", []))
        title = complete[:5] + [_row(6, "adversarial", _act("type", "Title", "-1"))] + complete[6:]
        self.assertIn("negative number", runner._phase_none_blocked("adversarial", title, "guest", []))
        detail_refresh = complete[:1] + [
            _row(2, "adversarial", _act("refresh"), url="http://localhost:8080/records/4"),
        ] + complete[2:]
        self.assertIn("state or status", runner._phase_none_blocked("adversarial", detail_refresh, "guest", []))

    def test_journey_gate_skips_permission_denial_journeys(self):
        signed_in = [
            _row(1, "journey", _act("navigate", "http://localhost:8080/app/"), role=name)
            for name in ("admin", "member", "guest")
        ]
        journeys = ["Sign in", "Create a project", "Guest is denied a change"]
        with patch.object(runner, "JOURNEY_COVERAGE_GATE", True):
            blocked = runner._phase_none_blocked(
                "journey", signed_in, "guest", journeys, covered=["Sign in"]
            )
            self.assertIn("Create a project", blocked)
            self.assertNotIn("denied", blocked.casefold())
            self.assertEqual(
                runner._phase_none_blocked(
                    "journey",
                    signed_in,
                    "guest",
                    journeys,
                    covered=["Sign in", "Create a project"],
                ),
                "",
            )

    def test_warm_memory_is_a_hypothesis_not_a_skip(self):
        body = json.loads(runner._messages(
            "action",
            "journey",
            "brief",
            ["Sign in"],
            [],
            "Last run: create a project already passed.",
        )[1]["content"])
        self.assertIn("re-check", body["memory_use"])
        self.assertIn("Do not skip", body["memory_use"])

    def test_review_proposes_slow_security_and_layout_from_seeded_observations(self):
        history = [
            _row(1, "explore", _act("navigate", "http://localhost:8080/slow"),
                 url="http://localhost:8080/slow", duration_ms=4500),
            _row(2, "explore", _act("navigate", "http://localhost:8080/app/"),
                 security_gaps=["content-security-policy", "x-frame-options"]),
            _row(3, "explore", _act("click", "Home"),
                 layout_issues=["empty document title"]),
        ]
        proposed = runner.automatic_proposals(history)
        categories = {item.category for item in proposed}
        self.assertEqual(categories, {"performance", "security", "ui"})
        fields = {json.loads(item.replay_script)["field"] for item in proposed}
        self.assertEqual(fields, {"duration_ms", "security_gaps", "layout_issues"})

    def test_replay_accepts_the_new_observation_fields(self):
        history = [
            _row(1, "explore", _act("navigate", "http://localhost:8080/slow"),
                 url="http://localhost:8080/slow", duration_ms=4500,
                 security_gaps=["content-security-policy"],
                 layout_issues=["empty document title"]),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for field, contains, extra in (
                ("duration_ms", "4500", {"min_ms": 3000}),
                ("security_gaps", "content-security-policy", {}),
                ("layout_issues", "empty document title", {}),
            ):
                plan = {"steps": [1], "field": field, "contains": contains, **extra}
                finding = Finding.from_dict({
                    "id": field,
                    "title": field,
                    "severity": "minor",
                    "category": "ui",
                    "role": "member",
                    "account_email": "",
                    "steps": ["1. Open the page."],
                    "expected": "ok",
                    "actual": contains,
                    "evidence": {
                        "screenshot_paths": [],
                        "console": [],
                        "network": [],
                        "trace_step_ids": [1],
                    },
                    "replay_script": json.dumps(plan),
                    "confidence": 0.8,
                })
                path = make_replay(finding, history, "http://localhost:8080", Path(tmp))
                spec = path.read_text(encoding="utf-8")
                self.assertIn(f"'field': '{field}'", spec)
                if field == "duration_ms":
                    self.assertIn("'min_ms': 3000", spec)

    def test_opportunity_counts_on_create_and_readback(self):
        history = [
            {
                "role": "member",
                "outcome": "ok",
                "action": {"type": "wait"},
                "observation": {
                    "url": "http://localhost:3000/objects/opportunities",
                    "crm_events": [
                        {"field": "currentUser", "rows": [{"id": "u1", "email": "member@twenty.local"}]},
                        {"field": "createOpportunity", "rows": [{"id": "o1", "name": "Deal"}]},
                        {"field": "opportunity", "rows": [{"id": "o1", "name": "Deal"}]},
                    ],
                },
            }
        ]
        brief = "| Member | member@twenty.local | x |"
        self.assertEqual(
            covered_crm_journeys(["Create an opportunity"], history, "http://localhost:3000", brief),
            ["Create an opportunity"],
        )

    def test_page_coverage_uses_linked_but_unopened_paths(self):
        history = [
            _row(
                1,
                "explore",
                _act("navigate", "http://localhost:8080/app/"),
                accessibility_summary='link "Settings" /url: /app/settings/',
            )
        ]
        origin = "http://localhost:8080"
        unopened = _unopened_pages(history, origin)
        self.assertEqual(unopened, ["/app/settings"])
        visited = ["http://localhost:8080/app/"]
        discovered = visited + [origin + path for path in unopened]
        self.assertLess(page_coverage(visited, discovered), 1.0)
        self.assertIsNone(page_coverage(visited, []))
        row = score_run({
            "config": "cold",
            "run": 1,
            "cost": 1.0,
            "seconds": 10,
            "finding_ids": [],
            "valid_finding_ids": [],
            "matched_seed_ids": [],
            "pages_visited": visited,
            "origin": origin,
        })
        self.assertIsNone(row["page_coverage"])

    def test_compact_passes_the_new_observation_fields_to_review(self):
        compact = runner._compact(_row(
            4,
            "explore",
            _act("navigate", "http://localhost:8080/slow"),
            url="http://localhost:8080/slow",
            duration_ms=4500,
            security_gaps=["referrer-policy"],
            layout_issues=["clipped text: Save"],
        ))
        self.assertEqual(compact["duration_ms"], 4500)
        self.assertEqual(compact["security_gaps"], ["referrer-policy"])
        self.assertEqual(compact["layout_issues"], ["clipped text: Save"])


if __name__ == "__main__":
    unittest.main()
