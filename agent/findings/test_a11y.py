"""Unlabeled create-project name scanner. Uses packed snapshots, not Plane."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent.findings.a11y import (
    FINDING_ACTUAL,
    FINDING_ID,
    FINDING_TITLE,
    merge_unlabeled_project_name_findings,
    propose_unlabeled_project_name,
    snapshot_has_unlabeled_project_name,
    unlabeled_project_name_hits,
)
from agent.findings.model import Evidence, Finding
from agent.loop.runner import run

# Copied from eval/pack/probe_04/trace.jsonl step 11 (Create new project).
PROBE_04_CREATE_SNAPSHOT = """- region "Notifications"
- dialog "Create project":
  - img "Project cover image"
  - button "Close"
  - button "Change cover"
  - button "😀"
  - textbox "Project name"
  - textbox "Project ID"
  - button "Helps you identify work items in the project uniquely. Max 50 characters."
  - textbox "Description"
  - button "Select network, Public": Public
  - button "Lead"
  - button "Cancel"
  - button "Create project"
"""

LABELED_CREATE_SNAPSHOT = """- dialog "Create project":
  - text: Project name
  - textbox "Project name":
    - /placeholder: Enter a name
  - textbox "Project ID"
  - textbox "Description"
  - button "Create project"
"""

SIGN_IN_SNAPSHOT = """- main:
  - text: Work in all dimensions. Welcome back to Plane. Email
  - textbox "Email":
    - /placeholder: name@company.com
  - button "Continue" [disabled]
"""

SUCCESS_DIALOG_SNAPSHOT = """- dialog "Create project":
  - heading "Projects and work items" [level=3]
  - text: Congrats! 😀
  - paragraph: Test Project QA
  - button "Close"
  - button "Open project"
"""


def _history(snapshot, *, step=11, opener="Create new project"):
    return [
        {
            "step": 2,
            "role": "admin",
            "outcome": "ok",
            "action": {"type": "navigate", "target": "http://localhost:8080", "value": ""},
            "observation": {"url": "http://localhost:8080/", "accessibility_summary": SIGN_IN_SNAPSHOT, "screenshot": "shots/001.png"},
        },
        {
            "step": 3,
            "role": "admin",
            "outcome": "ok",
            "action": {"type": "type", "target": "Email", "value": "admin@example.com"},
            "observation": {"url": "http://localhost:8080/", "accessibility_summary": SIGN_IN_SNAPSHOT, "screenshot": "shots/002.png"},
        },
        {
            "step": 4,
            "role": "admin",
            "outcome": "ok",
            "action": {"type": "click", "target": "Continue", "value": ""},
            "observation": {"url": "http://localhost:8080/", "accessibility_summary": "", "screenshot": "shots/003.png"},
        },
        {
            "step": 5,
            "role": "admin",
            "outcome": "ok",
            "action": {"type": "type", "target": "Password", "value": "${WTA_PASSWORD_WORKSPACE_ADMIN}"},
            "observation": {"url": "http://localhost:8080/", "accessibility_summary": "", "screenshot": "shots/004.png"},
        },
        {
            "step": 6,
            "role": "admin",
            "outcome": "ok",
            "action": {"type": "click", "target": "Go to workspace", "value": ""},
            "observation": {"url": "http://localhost:8080/qa/", "accessibility_summary": "", "screenshot": "shots/005.png"},
        },
        {
            "step": step,
            "role": "member",
            "outcome": "ok",
            "action": {"type": "click", "target": opener, "value": ""},
            "observation": {
                "url": "http://localhost:8080/qa/",
                "accessibility_summary": snapshot,
                "screenshot": "shots/010.png",
                "console_errors": [],
                "failed_requests": [],
            },
        },
    ]


class UnlabeledProjectNameTests(unittest.TestCase):
    def test_probe_snapshot_is_placeholder_only_name(self):
        hits = unlabeled_project_name_hits(PROBE_04_CREATE_SNAPSHOT)
        self.assertEqual(hits, ['- textbox "Project name"'])
        self.assertTrue(snapshot_has_unlabeled_project_name(PROBE_04_CREATE_SNAPSHOT))

    def test_labeled_name_with_distinct_placeholder_is_not_a_hit(self):
        self.assertEqual(unlabeled_project_name_hits(LABELED_CREATE_SNAPSHOT), [])

    def test_sign_in_email_placeholder_is_not_a_hit(self):
        self.assertEqual(unlabeled_project_name_hits(SIGN_IN_SNAPSHOT), [])

    def test_success_dialog_without_name_field_is_not_a_hit(self):
        self.assertEqual(unlabeled_project_name_hits(SUCCESS_DIALOG_SNAPSHOT), [])

    def test_unnamed_required_textbox_in_create_dialog(self):
        snapshot = (
            '- dialog "Create project":\n'
            "  - textbox [required]\n"
            '  - textbox "Project ID"\n'
        )
        self.assertEqual(unlabeled_project_name_hits(snapshot), ["- textbox [required]"])

    def test_placeholder_child_on_unnamed_name_field(self):
        snapshot = (
            '- dialog "Create project":\n'
            "  - textbox:\n"
            "    - /placeholder: Project name\n"
            '  - textbox "Project ID"\n'
        )
        self.assertEqual(unlabeled_project_name_hits(snapshot), ["- textbox:"])

    def test_propose_uses_probe_snapshot_and_admin_role(self):
        findings = propose_unlabeled_project_name(_history(PROBE_04_CREATE_SNAPSHOT))
        self.assertEqual(len(findings), 1)
        finding = findings[0]
        self.assertEqual(finding.id, FINDING_ID)
        self.assertEqual(finding.title, FINDING_TITLE)
        self.assertEqual(finding.actual, FINDING_ACTUAL)
        self.assertEqual(finding.category, "accessibility")
        self.assertEqual(finding.severity, "major")
        self.assertEqual(finding.role, "admin")
        self.assertEqual(finding.account_email, "admin@example.com")
        self.assertNotIn("seed-04", json.dumps(finding.to_dict()))
        self.assertNotIn("seed_04", json.dumps(finding.to_dict()))
        plan = json.loads(finding.replay_script)
        self.assertEqual(plan["field"], "accessibility_summary")
        self.assertEqual(plan["contains"], '- textbox "Project name"')
        self.assertEqual(plan["steps"][:5], [2, 3, 4, 5, 6])
        self.assertEqual(plan["steps"][-1], 11)
        self.assertIn(11, finding.evidence.trace_step_ids)

    def test_no_history_means_no_proposal(self):
        self.assertEqual(propose_unlabeled_project_name([]), [])
        self.assertEqual(propose_unlabeled_project_name(_history(SIGN_IN_SNAPSHOT)), [])

    def test_merge_appends_when_review_filed_something_else(self):
        other = Finding(
            id="your-work-not-found",
            title="Your work sidebar link opens a not-found error page",
            severity="major",
            category="functional",
            role="admin",
            account_email="admin@example.com",
            steps=["Open Your work"],
            expected="profile",
            actual="Oops! Something went wrong.",
            evidence=Evidence(trace_step_ids=[7]),
            replay_script="{}",
            confidence=0.9,
        )
        merged = merge_unlabeled_project_name_findings([other], _history(PROBE_04_CREATE_SNAPSHOT))
        self.assertEqual([item.id for item in merged], ["your-work-not-found", FINDING_ID])

    def test_merge_dedupes_by_title_and_actual(self):
        existing = propose_unlabeled_project_name(_history(PROBE_04_CREATE_SNAPSHOT))
        merged = merge_unlabeled_project_name_findings(existing, _history(PROBE_04_CREATE_SNAPSHOT))
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].id, FINDING_ID)

    def test_review_window_pins_unlabeled_create_project_name(self):
        from agent.loop.runner import _messages

        history = []
        for i in range(1, 101):
            a11y = PROBE_04_CREATE_SNAPSHOT if i == 11 else "ok"
            history.append({
                "step": i,
                "phase": "explore",
                "role": "admin",
                "intent": "look around",
                "action": {"type": "click", "target": "Create new project" if i == 11 else "Home", "value": ""},
                "observation": {
                    "url": "http://localhost:8080/qa/",
                    "status": 200,
                    "screenshot": "",
                    "accessibility_summary": a11y,
                    "console_errors": [],
                    "failed_requests": [],
                },
                "outcome": "ok",
                "finding_ids": [],
            })
        body = json.loads(_messages("review", "review", "brief", [], history, "")[1]["content"])
        self.assertIn(11, {row["step"] for row in body["history"]})

    def test_packed_probe_04_trace_is_enough_to_propose(self):
        pack = Path(__file__).resolve().parents[2] / "eval" / "pack" / "probe_04" / "trace.jsonl"
        if not pack.is_file():
            self.skipTest("eval/pack/probe_04/trace.jsonl is not in this worktree")
        history = [json.loads(line) for line in pack.read_text(encoding="utf-8").splitlines() if line]
        findings = propose_unlabeled_project_name(history)
        self.assertEqual(len(findings), 1)
        plan = json.loads(findings[0].replay_script)
        self.assertEqual(plan["contains"], '- textbox "Project name"')
        evidence = history[plan["steps"][-1] - 1]
        self.assertIn(plan["contains"], evidence["observation"]["accessibility_summary"])

    def test_runner_merges_proposal_before_keep_when_review_is_silent(self):
        class SnapshotBrowser:
            role = "admin"
            base_url = "http://localhost:8080"

            def do(self, action):
                return {
                    "url": "http://localhost:8080/qa/",
                    "status": 200,
                    "screenshot": "shots/001.png",
                    "console_errors": [],
                    "failed_requests": [],
                    "accessibility_summary": PROBE_04_CREATE_SNAPSHOT,
                }

            def observe(self):
                return self.do({"type": "wait", "target": "", "value": ""})

        class SilentReview:
            def __init__(self):
                self.calls = []

            def complete(self, messages, *, purpose, timeout=120):
                self.calls.append(purpose)
                from agent.loop.model import ModelResponse
                return ModelResponse(
                    content=json.dumps({"type": "navigate", "target": "http://localhost:8080", "value": "", "intent": "open"}),
                    model="fake",
                    input_tokens=1,
                    cached_input_tokens=0,
                    output_tokens=1,
                    cost_usd=0.0,
                    latency_ms=1,
                )

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        trace = os.path.join(tmp.name, "trace.jsonl")
        summary = os.path.join(tmp.name, "summary.md")
        captured = {}

        def fake_keep(findings, directory, history, base_url, deadline, clock, secrets=None):
            captured["ids"] = [item.id for item in findings]
            captured["count"] = len(findings)
            return [], []

        with patch("agent.loop.runner._keep_findings", side_effect=fake_keep):
            run(
                "Plane is a work tracker.",
                ["sign in"],
                browser=SnapshotBrowser(),
                model=SilentReview(),
                trace_path=trace,
                summary_path=summary,
                max_steps=1,
            )
        self.assertEqual(captured["ids"], [FINDING_ID])
        proposed = json.loads(Path(tmp.name, "proposed-findings.json").read_text(encoding="utf-8"))
        self.assertEqual(proposed[0]["id"], FINDING_ID)
        self.assertEqual(proposed[0]["category"], "accessibility")


if __name__ == "__main__":
    unittest.main()
