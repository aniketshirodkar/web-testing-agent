"""Replay gate tests. The scripts are local files, not Plane."""

import ast
import json
import os
import tempfile
import unittest
from pathlib import Path

from agent.findings.gate import keep_if_replay_fails, replay_result
from agent.findings.model import Finding


def _blank_observation(url="http://localhost:8080/", **fields):
    observation = {
        "url": url,
        "console_errors": [],
        "failed_requests": [],
        "accessibility_summary": "",
    }
    observation.update(fields)
    return observation


def _history_step(step, role, action, outcome="ok", **observation):
    return {
        "step": step,
        "role": role,
        "outcome": outcome,
        "action": action,
        "observation": _blank_observation(**observation),
    }


def _spec_from_script(path):
    source = Path(path).read_text(encoding="utf-8")
    marker = "\nSPEC = "
    start = source.rindex(marker) + len(marker)
    end = source.index("\nif __name__", start)
    return ast.literal_eval(source[start:end])


class ReplayGateTests(unittest.TestCase):
    def _write(self, source: str) -> str:
        handle = tempfile.NamedTemporaryFile("w", suffix=".py", delete=False)
        handle.write(source)
        handle.close()
        self.addCleanup(os.remove, handle.name)
        return handle.name

    def test_failing_script_is_kept(self):
        path = self._write("import sys\nsys.exit(42)\n")
        self.assertTrue(keep_if_replay_fails(path))

    def test_passing_script_is_rejected(self):
        path = self._write("print('reproduced nothing')\n")
        self.assertFalse(keep_if_replay_fails(path))

    def test_crash_or_missing_script_is_inconclusive(self):
        self.assertEqual(replay_result("/tmp/does-not-exist-wta-replay.py"), "inconclusive")
        self.assertEqual(replay_result(self._write("raise RuntimeError('setup')")), "inconclusive")

    def test_isolated_environment(self):
        path = self._write("import os, sys\nassert 'XAI_API_KEY' not in os.environ\nassert 'PYTHONPATH' not in os.environ\nassert 'seeds' not in os.environ['PATH']\nsys.exit(42)")
        from unittest.mock import patch
        with patch.dict(os.environ, {"XAI_API_KEY": "fixture", "PYTHONPATH": "seeds", "PATH": "/fixture/seeds"}):
            self.assertEqual(replay_result(path), "reproduced")

    def test_timeout_before_browser_start_is_inconclusive(self):
        self.assertEqual(replay_result(self._write("import time\ntime.sleep(15)"), timeout=0.05),
                         "inconclusive")

    def test_finding_shape_numbers_fresh_session_steps(self):
        finding = Finding.from_dict(
            {
                "id": "f1",
                "title": "Guest saved a title",
                "severity": "major",
                "category": "access control",
                "role": "guest",
                "account_email": "guest@example.com",
                "steps": ["Open a fresh session", "2. Sign in as the guest"],
                "expected": "Change denied",
                "actual": "Title saved",
                "evidence": {
                    "screenshot_paths": ["shots/1.png"],
                    "console": ["TypeError"],
                    "network": ["POST /api/issues 500"],
                    "trace_step_ids": [3],
                },
                "replay_script": "replays/f1.py",
                "confidence": 0.4,
            }
        )
        self.assertEqual(
            finding.steps,
            ["1. Open a fresh session", "2. Sign in as the guest"],
        )
        self.assertEqual(finding.to_dict()["evidence"]["trace_step_ids"], [3])
        with self.assertRaises(ValueError):
            Finding.from_dict(
                {
                    "id": "f2",
                    "title": "Bad severity",
                    "severity": "high",
                    "category": "ui",
                    "role": "member",
                    "account_email": "",
                    "steps": ["Open a fresh session"],
                    "expected": "ok",
                    "actual": "not ok",
                    "confidence": 0.2,
                }
            )
        with self.assertRaises(ValueError):
            Finding.from_dict(
                {
                    "id": "f3",
                    "title": "Bad confidence",
                    "severity": "minor",
                    "category": "ui",
                    "role": "member",
                    "account_email": "",
                    "steps": ["Open a fresh session"],
                    "expected": "ok",
                    "actual": "not ok",
                    "confidence": 1.4,
                }
            )


    def test_replay_starts_on_the_app_then_signs_in(self):
        from agent.findings.model import Finding
        from agent.findings.replay import make_replay

        history = [
            {
                "step": 1,
                "role": "member",
                "outcome": "ok",
                "action": {"type": "type", "target": "Email", "value": "m@example.com"},
                "observation": {"url": "http://localhost:8080/", "console_errors": [], "failed_requests": [], "accessibility_summary": ""},
            },
            {
                "step": 2,
                "role": "member",
                "outcome": "ok",
                "action": {"type": "click", "target": "Continue", "value": ""},
                "observation": {"url": "http://localhost:8080/", "console_errors": [], "failed_requests": [], "accessibility_summary": ""},
            },
            {
                "step": 3,
                "role": "member",
                "outcome": "ok",
                "action": {"type": "type", "target": "Password", "value": "pw"},
                "observation": {"url": "http://localhost:8080/", "console_errors": [], "failed_requests": [], "accessibility_summary": ""},
            },
            {
                "step": 4,
                "role": "member",
                "outcome": "ok",
                "action": {"type": "click", "target": "Go to workspace", "value": ""},
                "observation": {"url": "http://localhost:8080/qa/", "console_errors": ["boom"], "failed_requests": [], "accessibility_summary": ""},
            },
            {
                "step": 5,
                "role": "member",
                "outcome": "ok",
                "action": {"type": "click", "target": "Projects", "value": ""},
                "observation": {
                    "url": "http://localhost:8080/qa/projects/",
                    "console_errors": ["Unable to read work item display properties"],
                    "failed_requests": [],
                    "accessibility_summary": "",
                },
            },
        ]
        finding = Finding.from_dict(
            {
                "id": "display",
                "title": "Parse error",
                "severity": "minor",
                "category": "console",
                "role": "member",
                "account_email": "m@example.com",
                "steps": ["Open a fresh session", "Open Projects"],
                "expected": "No console error",
                "actual": "Unable to read work item display properties",
                "evidence": {
                    "screenshot_paths": [],
                    "console": ["Unable to read work item display properties"],
                    "network": [],
                    "trace_step_ids": [5],
                },
                "replay_script": json.dumps(
                    {"steps": [5], "field": "console_errors", "contains": "Unable to read work item display properties"}
                ),
                "confidence": 0.4,
            }
        )
        path = make_replay(finding, history, "http://localhost:8080", Path(self._write("pass")).parent)
        source = Path(path).read_text(encoding="utf-8")
        self.assertIn("'type': 'navigate'", source)
        self.assertIn("'target': 'Email'", source)
        self.assertIn("qa/projects", source)

    def test_replay_inserts_navigate_and_role_signin_before_selected_email(self):
        from agent.findings.replay import make_replay

        history = [
            _history_step(1, "member", {"type": "type", "target": "Email", "value": "m@example.com"}),
            _history_step(2, "member", {"type": "click", "target": "Continue", "value": ""}),
            _history_step(3, "member", {"type": "type", "target": "Password", "value": "member-pw"}),
            _history_step(4, "member", {"type": "click", "target": "Go to workspace", "value": ""}),
            _history_step(5, "guest", {"type": "type", "target": "Email", "value": "old-guest@example.com"}),
            _history_step(6, "guest", {"type": "click", "target": "Continue", "value": ""}),
            _history_step(7, "guest", {"type": "type", "target": "Password", "value": "old-pw"}),
            _history_step(8, "guest", {"type": "click", "target": "Go to workspace", "value": ""}),
            _history_step(9, "guest", {"type": "type", "target": "Email", "value": "guest@example.com"}),
            _history_step(10, "guest", {"type": "click", "target": "Continue", "value": ""}),
            _history_step(11, "guest", {"type": "type", "target": "Password", "value": "guest-pw"}),
            _history_step(12, "guest", {"type": "click", "target": "Go to workspace", "value": ""}),
            _history_step(
                13,
                "guest",
                {"type": "click", "target": "Projects", "value": ""},
                url="http://localhost:8080/qa/projects/",
                console_errors=["Unable to read work item display properties"],
            ),
        ]
        finding = Finding.from_dict(
            {
                "id": "guest-email-first",
                "title": "Guest parse error",
                "severity": "minor",
                "category": "console",
                "role": "guest",
                "account_email": "guest@example.com",
                "steps": ["Type email", "Open Projects"],
                "expected": "No console error",
                "actual": "Unable to read work item display properties",
                "evidence": {
                    "screenshot_paths": [],
                    "console": ["Unable to read work item display properties"],
                    "network": [],
                    "trace_step_ids": [13],
                },
                "replay_script": json.dumps(
                    {
                        "steps": [9, 10, 11, 12, 13],
                        "field": "console_errors",
                        "contains": "Unable to read work item display properties",
                    }
                ),
                "confidence": 0.4,
            }
        )
        with tempfile.TemporaryDirectory() as directory:
            path = make_replay(finding, history, "http://localhost:8080", directory)
            spec = _spec_from_script(path)
        actions = spec["actions"]
        self.assertEqual(actions[0], {"type": "navigate", "target": "http://localhost:8080", "value": ""})
        self.assertEqual(
            [row.get("target") for row in actions[1:5]],
            ["Email", "Continue", "Password", "Go to workspace"],
        )
        self.assertEqual(actions[1]["value"], "guest@example.com")
        self.assertTrue(any("qa/projects" in str(row.get("target")) for row in actions))
        self.assertEqual(spec["role"], "guest")

    def test_make_replay_omits_browser_error_actions(self):
        from agent.findings.replay import make_replay

        history = [
            _history_step(1, "member", {"type": "type", "target": "Email", "value": "m@example.com"}),
            _history_step(2, "member", {"type": "click", "target": "Continue", "value": ""}),
            _history_step(3, "member", {"type": "type", "target": "Password", "value": "pw"}),
            _history_step(4, "member", {"type": "click", "target": "Go to workspace", "value": ""}),
            _history_step(
                5,
                "member",
                {"type": "click", "target": "Broken control", "value": ""},
                outcome="browser_error",
            ),
            _history_step(
                6,
                "member",
                {"type": "click", "target": "Projects", "value": ""},
                url="http://localhost:8080/qa/projects/",
                console_errors=["Unable to read work item display properties"],
            ),
        ]
        finding = Finding.from_dict(
            {
                "id": "skip-browser-error",
                "title": "Parse error",
                "severity": "minor",
                "category": "console",
                "role": "member",
                "account_email": "m@example.com",
                "steps": ["Sign in", "Open Projects"],
                "expected": "No console error",
                "actual": "Unable to read work item display properties",
                "evidence": {
                    "screenshot_paths": [],
                    "console": ["Unable to read work item display properties"],
                    "network": [],
                    "trace_step_ids": [6],
                },
                "replay_script": json.dumps(
                    {
                        "steps": [5, 6],
                        "field": "console_errors",
                        "contains": "Unable to read work item display properties",
                    }
                ),
                "confidence": 0.4,
            }
        )
        with tempfile.TemporaryDirectory() as directory:
            path = make_replay(finding, history, "http://localhost:8080", directory)
            actions = _spec_from_script(path)["actions"]
        targets = [row.get("target") for row in actions]
        self.assertNotIn("Broken control", targets)
        self.assertTrue(any("qa/projects" in str(target) for target in targets))

    def test_make_replay_fills_contiguous_ok_setup_before_create_project(self):
        from agent.findings.replay import make_replay

        history = [
            _history_step(1, "member", {"type": "navigate", "target": "http://localhost:8080", "value": ""}),
            _history_step(2, "member", {"type": "type", "target": "Email", "value": "m@example.com"}),
            _history_step(3, "member", {"type": "click", "target": "Continue", "value": ""}),
            _history_step(4, "member", {"type": "type", "target": "Password", "value": "pw"}),
            _history_step(5, "member", {"type": "click", "target": "Go to workspace", "value": ""}),
            _history_step(
                6,
                "member",
                {"type": "click", "target": "Projects", "value": ""},
                url="http://localhost:8080/qa/projects/",
            ),
            _history_step(
                7,
                "member",
                {"type": "click", "target": "Create new project", "value": ""},
                url="http://localhost:8080/qa/",
                console_errors=["create opened on the wrong page"],
            ),
        ]
        finding = Finding.from_dict(
            {
                "id": "contiguous-setup",
                "title": "Create project skipped setup",
                "severity": "minor",
                "category": "functional",
                "role": "member",
                "account_email": "m@example.com",
                "steps": ["Open a fresh session", "Create a project"],
                "expected": "Create dialog on the projects page",
                "actual": "Clicked Create new project on the wrong page",
                "evidence": {
                    "screenshot_paths": [],
                    "console": ["create opened on the wrong page"],
                    "network": [],
                    "trace_step_ids": [7],
                },
                "replay_script": json.dumps(
                    {
                        "steps": [7],
                        "field": "console_errors",
                        "contains": "create opened on the wrong page",
                    }
                ),
                "confidence": 0.4,
            }
        )
        with tempfile.TemporaryDirectory() as directory:
            path = make_replay(finding, history, "http://localhost:8080", directory)
            actions = _spec_from_script(path)["actions"]
        self.assertEqual(actions[0]["type"], "navigate")
        self.assertEqual(
            [row.get("target") for row in actions[1:5]],
            ["Email", "Continue", "Password", "Go to workspace"],
        )
        self.assertTrue(any("localhost:8080/qa" in str(row.get("target")) for row in actions if row.get("type") == "navigate"))
        self.assertNotIn("Create new project", [row.get("target") for row in actions])

    def test_replay_opens_failed_request_page_not_later_click(self):
        from agent.findings.replay import make_replay

        history = [
            _history_step(1, "member", {"type": "type", "target": "Email", "value": "m@example.com"}),
            _history_step(2, "member", {"type": "click", "target": "Continue", "value": ""}),
            _history_step(3, "member", {"type": "type", "target": "Password", "value": "${WTA_PASSWORD_WORKSPACE_MEMBER}"}),
            _history_step(4, "member", {"type": "click", "target": "Go to workspace", "value": ""}),
            _history_step(
                5,
                "member",
                {"type": "click", "target": "Pages", "value": ""},
                url="http://localhost:8080/qa/projects/abc/pages/",
            ),
            _history_step(
                6,
                "member",
                {"type": "click", "target": "Cycles", "value": ""},
                url="http://localhost:8080/qa/projects/abc/cycles/",
                console_errors=["Failed to load resource: the server responded with a status of 500 (Internal Server Error)"],
                failed_requests=[{"url": "http://localhost:8080/api/workspaces/qa/projects/abc/pages/", "status": 500}],
            ),
        ]
        finding = Finding.from_dict(
            {
                "id": "pages-500",
                "title": "Pages 500",
                "severity": "major",
                "category": "reliability",
                "role": "member",
                "account_email": "m@example.com",
                "steps": ["Open Pages"],
                "expected": "200",
                "actual": "500",
                "evidence": {
                    "screenshot_paths": [],
                    "console": ["500 (Internal Server Error)"],
                    "network": [],
                    "trace_step_ids": [5, 6],
                },
                "replay_script": json.dumps(
                    {"steps": [6], "field": "console_errors", "contains": "500 (Internal Server Error)"}
                ),
                "confidence": 0.9,
            }
        )
        with tempfile.TemporaryDirectory() as directory:
            actions = _spec_from_script(make_replay(finding, history, "http://localhost:8080", directory))["actions"]
        targets = [row.get("target") for row in actions]
        self.assertTrue(any(str(target).endswith("/qa/projects/abc/pages/") for target in targets))
        self.assertNotIn("Cycles", targets)
        self.assertNotIn("Pages", targets)

    def test_replay_posts_comment_before_refresh_when_finding_role_differs(self):
        from agent.findings.replay import make_replay

        history = [
            _history_step(1, "member", {"type": "type", "target": "Email", "value": "m@example.com"}),
            _history_step(2, "member", {"type": "click", "target": "Continue", "value": ""}),
            _history_step(3, "member", {"type": "type", "target": "Password", "value": "${WTA_PASSWORD_WORKSPACE_MEMBER}"}),
            _history_step(4, "member", {"type": "click", "target": "Go to workspace", "value": ""}),
            _history_step(
                5,
                "member",
                {"type": "click", "target": "Add comment", "value": ""},
                url="http://localhost:8080/qa/browse/APOLLO-4/",
            ),
            _history_step(
                6,
                "member",
                {"type": "type", "target": "Add comment", "value": "Test comment from member"},
                url="http://localhost:8080/qa/browse/APOLLO-4/",
            ),
            _history_step(
                7,
                "member",
                {"type": "click", "target": "Comment", "value": ""},
                url="http://localhost:8080/qa/browse/APOLLO-4/",
            ),
            _history_step(
                8,
                "member",
                {"type": "refresh", "target": "", "value": ""},
                url="http://localhost:8080/qa/browse/APOLLO-4/",
                accessibility_summary="QA Admin commented less than a minute ago",
            ),
        ]
        finding = Finding.from_dict(
            {
                "id": "dup-comment",
                "title": "Comment duplicated",
                "severity": "major",
                "category": "data-integrity",
                "role": "admin",
                "account_email": "admin@example.com",
                "steps": ["Comment", "Refresh"],
                "expected": "one comment",
                "actual": "two comments",
                "evidence": {
                    "screenshot_paths": [],
                    "console": [],
                    "network": [],
                    "trace_step_ids": [8],
                },
                "replay_script": json.dumps(
                    {"steps": [8], "field": "accessibility_summary", "contains": "QA Admin commented less than a minute ago"}
                ),
                "confidence": 0.9,
            }
        )
        with tempfile.TemporaryDirectory() as directory:
            spec = _spec_from_script(make_replay(finding, history, "http://localhost:8080", directory))
        actions = spec["actions"]
        self.assertEqual(spec["role"], "admin")
        self.assertEqual(actions[1]["value"], "admin@example.com")
        self.assertEqual(actions[3]["value"], "${WTA_PASSWORD_WORKSPACE_ADMIN}")
        self.assertTrue(any(row.get("type") == "type" and "comment" in str(row.get("target")).casefold() for row in actions))
        self.assertTrue(any(row.get("type") == "click" and row.get("target") == "Comment" for row in actions))
        self.assertEqual(actions[-1]["type"], "refresh")

    def test_console_error_replay_does_not_type_comment_after_list_refresh(self):
        from agent.findings.replay import make_replay

        history = [
            _history_step(1, "admin", {"type": "type", "target": "Email", "value": "admin@example.com"}),
            _history_step(2, "admin", {"type": "click", "target": "Continue", "value": ""}),
            _history_step(3, "admin", {"type": "type", "target": "Password", "value": "${WTA_PASSWORD_WORKSPACE_ADMIN}"}),
            _history_step(4, "admin", {"type": "click", "target": "Go to workspace", "value": ""}),
            _history_step(
                5,
                "admin",
                {"type": "type", "target": "Add comment", "value": "Test comment from admin"},
                url="http://localhost:8080/qa/projects/x/issues/",
            ),
            _history_step(
                6,
                "admin",
                {"type": "refresh", "target": "", "value": ""},
                url="http://localhost:8080/qa/projects/x/issues/",
                console_errors=["Unable to read work item display properties"],
            ),
        ]
        finding = Finding.from_dict(
            {
                "id": "json-parse",
                "title": "JSON.parse",
                "severity": "minor",
                "category": "console",
                "role": "admin",
                "account_email": "admin@example.com",
                "steps": ["Open issues", "Refresh"],
                "expected": "no console error",
                "actual": "JSON.parse",
                "evidence": {
                    "screenshot_paths": [],
                    "console": ["Unable to read work item display properties"],
                    "network": [],
                    "trace_step_ids": [6],
                },
                "replay_script": json.dumps(
                    {
                        "steps": [6],
                        "field": "console_errors",
                        "contains": "Unable to read work item display properties",
                    }
                ),
                "confidence": 0.8,
            }
        )
        with tempfile.TemporaryDirectory() as directory:
            actions = _spec_from_script(
                make_replay(finding, history, "http://localhost:8080", directory)
            )["actions"]
        self.assertTrue(any("issues" in str(row.get("target")) for row in actions))
        self.assertFalse(any("comment" in str(row.get("target") or "").casefold() for row in actions))
        self.assertFalse(any(row.get("type") == "refresh" for row in actions))

    def test_replay_types_title_when_match_is_saving(self):
        from agent.findings.replay import make_replay

        history = [
            _history_step(1, "guest", {"type": "type", "target": "Email", "value": "guest@example.com"}),
            _history_step(2, "guest", {"type": "click", "target": "Continue", "value": ""}),
            _history_step(3, "guest", {"type": "type", "target": "Password", "value": "${WTA_PASSWORD_WORKSPACE_GUEST}"}),
            _history_step(4, "guest", {"type": "click", "target": "Go to workspace", "value": ""}),
            _history_step(
                5,
                "guest",
                {"type": "navigate", "target": "http://localhost:8080/qa/browse/APOLLO-1/", "value": ""},
                url="http://localhost:8080/qa/browse/APOLLO-1/",
                accessibility_summary='textbox "Work item title" [value=Draft]\nstatus: Saving...',
            ),
        ]
        finding = Finding.from_dict(
            {
                "id": "guest-saving",
                "title": "Guest can save",
                "severity": "major",
                "category": "security",
                "role": "guest",
                "account_email": "guest@example.com",
                "steps": ["Open APOLLO-1"],
                "expected": "read only",
                "actual": "Saving...",
                "evidence": {
                    "screenshot_paths": [],
                    "console": [],
                    "network": [],
                    "trace_step_ids": [5],
                },
                "replay_script": json.dumps(
                    {"steps": [5], "field": "accessibility_summary", "contains": "Saving..."}
                ),
                "confidence": 0.8,
            }
        )
        with tempfile.TemporaryDirectory() as directory:
            spec = _spec_from_script(make_replay(finding, history, "http://localhost:8080", directory))
        actions = spec["actions"]
        self.assertTrue(any("/qa/browse/APOLLO-1/" in str(row.get("target")) for row in actions))
        self.assertTrue(any(row.get("type") == "type" and row.get("target") == "Work item title" for row in actions))
        self.assertEqual(spec["match"], "Guest write check")
        self.assertNotIn("APOLLO-1 Draft the launch checklist State, Backlog", [row.get("target") for row in actions])

    def test_replay_uses_the_finding_email_when_later_signin_used_another_account(self):
        from agent.findings.replay import make_replay

        history = [
            _history_step(1, "member", {"type": "type", "target": "Email", "value": "member@example.com"}),
            _history_step(2, "member", {"type": "click", "target": "Continue", "value": ""}),
            _history_step(3, "member", {"type": "type", "target": "Password", "value": "${WTA_PASSWORD_WORKSPACE_MEMBER}"}),
            _history_step(4, "member", {"type": "click", "target": "Go to workspace", "value": ""}),
            _history_step(5, "member", {"type": "type", "target": "Email", "value": "admin@example.com"}),
            _history_step(6, "member", {"type": "click", "target": "Continue", "value": ""}),
            _history_step(7, "member", {"type": "type", "target": "Password", "value": "${WTA_PASSWORD_WORKSPACE_ADMIN}"}),
            _history_step(8, "member", {"type": "click", "target": "Go to workspace", "value": ""}),
            _history_step(
                9,
                "member",
                {"type": "click", "target": "Your work", "value": ""},
                url="http://localhost:8080/qa/profiles/user-1/",
                accessibility_summary="Oops! Something went wrong.",
            ),
        ]
        finding = Finding.from_dict(
            {
                "id": "your-work-404",
                "title": "Your work 404",
                "severity": "major",
                "category": "functional",
                "role": "member",
                "account_email": "member@example.com",
                "steps": ["Open Your work"],
                "expected": "profile",
                "actual": "404",
                "evidence": {
                    "screenshot_paths": [],
                    "console": [],
                    "network": [],
                    "trace_step_ids": [9],
                },
                "replay_script": json.dumps(
                    {"steps": [9], "field": "accessibility_summary", "contains": "Oops! Something went wrong."}
                ),
                "confidence": 0.9,
            }
        )
        with tempfile.TemporaryDirectory() as directory:
            actions = _spec_from_script(make_replay(finding, history, "http://localhost:8080", directory))["actions"]
        self.assertEqual(actions[1]["value"], "member@example.com")
        self.assertEqual(actions[3]["value"], "${WTA_PASSWORD_WORKSPACE_MEMBER}")
        self.assertTrue(any("/qa/profiles/user-1/" in str(row.get("target")) for row in actions))
        self.assertNotIn("Your work", [row.get("target") for row in actions])

    def test_replay_opens_create_project_for_placeholder_only_name(self):
        from agent.findings.replay import make_replay

        snapshot = (
            '- dialog "Create project":\n'
            '  - textbox "Project name"\n'
            '  - textbox "Project ID"\n'
        )
        history = [
            _history_step(1, "admin", {"type": "navigate", "target": "http://localhost:8080", "value": ""}),
            _history_step(2, "admin", {"type": "type", "target": "Email", "value": "admin@example.com"}),
            _history_step(3, "admin", {"type": "click", "target": "Continue", "value": ""}),
            _history_step(4, "admin", {"type": "type", "target": "Password", "value": "${WTA_PASSWORD_WORKSPACE_ADMIN}"}),
            _history_step(5, "admin", {"type": "click", "target": "Go to workspace", "value": ""}),
            _history_step(
                6,
                "admin",
                {"type": "click", "target": "Create new project", "value": ""},
                url="http://localhost:8080/qa/",
                accessibility_summary=snapshot,
            ),
        ]
        finding = Finding.from_dict(
            {
                "id": "unlabeled-required-project-name",
                "title": "Create project required name field is unlabeled",
                "severity": "major",
                "category": "accessibility",
                "role": "admin",
                "account_email": "admin@example.com",
                "steps": ["Sign in", "Open Create project"],
                "expected": "persistent accessible name",
                "actual": "placeholder only",
                "evidence": {
                    "screenshot_paths": [],
                    "console": [],
                    "network": [],
                    "trace_step_ids": [6],
                },
                "replay_script": json.dumps(
                    {
                        "steps": [1, 2, 3, 4, 5, 6],
                        "field": "accessibility_summary",
                        "contains": 'textbox "Project name"',
                    }
                ),
                "confidence": 0.95,
            }
        )
        with tempfile.TemporaryDirectory() as directory:
            spec = _spec_from_script(make_replay(finding, history, "http://localhost:8080", directory))
        actions = spec["actions"]
        self.assertEqual(spec["field"], "accessibility_summary")
        self.assertIn('textbox "Project name"', spec["match"])
        self.assertEqual(actions[1]["value"], "admin@example.com")
        self.assertEqual(actions[3]["value"], "${WTA_PASSWORD_WORKSPACE_ADMIN}")
        self.assertTrue(any(row.get("type") == "click" and row.get("target") == "Create new project" for row in actions))
        self.assertEqual(actions[-1], {"type": "click", "target": "Create new project", "value": ""})

    def test_double_save_replay_opens_new_work_item_and_clicks_save_twice(self):
        from agent.findings.replay import make_replay

        post = {
            "url": "http://localhost:8080/api/workspaces/qa/projects/x/issues/",
            "status": 201,
            "method": "POST",
        }
        history = [
            _history_step(1, "member", {"type": "type", "target": "Email", "value": "m@example.com"}),
            _history_step(2, "member", {"type": "click", "target": "Continue", "value": ""}),
            _history_step(3, "member", {"type": "type", "target": "Password", "value": "${WTA_PASSWORD_WORKSPACE_MEMBER}"}),
            _history_step(4, "member", {"type": "click", "target": "Go to workspace", "value": ""}),
            _history_step(
                5,
                "member",
                {"type": "click", "target": "New work item", "value": ""},
                url="http://localhost:8080/qa/projects/x/issues/",
            ),
            _history_step(
                6,
                "member",
                {"type": "type", "target": "Title", "value": "Dup item"},
                url="http://localhost:8080/qa/projects/x/issues/",
            ),
            _history_step(
                7,
                "member",
                {"type": "click", "target": "Save", "value": ""},
                url="http://localhost:8080/qa/projects/x/issues/",
                network_posts=[post],
            ),
            _history_step(
                8,
                "member",
                {"type": "click", "target": "Save", "value": ""},
                url="http://localhost:8080/qa/projects/x/issues/",
                network_posts=[post],
            ),
        ]
        finding = Finding.from_dict(
            {
                "id": "double-click-save-creates-two-work-items",
                "title": "Double-click Save created two work items",
                "severity": "major",
                "category": "idempotency",
                "role": "member",
                "account_email": "m@example.com",
                "steps": ["Open New work item", "Click Save twice"],
                "expected": "one row",
                "actual": "two rows",
                "evidence": {
                    "screenshot_paths": [],
                    "console": [],
                    "network": [str(post)],
                    "trace_step_ids": [7, 8],
                },
                "replay_script": json.dumps(
                    {
                        "steps": [7, 8],
                        "field": "network_posts",
                        "contains": "/issues/",
                        "duplicate_title": "Dup item",
                        "unique_title": True,
                    }
                ),
                "confidence": 0.9,
            }
        )
        with tempfile.TemporaryDirectory() as directory:
            path = make_replay(finding, history, "http://localhost:8080", directory)
            spec = _spec_from_script(path)
            source = Path(path).read_text(encoding="utf-8")
        targets = [row.get("target") for row in spec["actions"]]
        self.assertEqual(spec["field"], "network_posts")
        self.assertTrue(spec.get("unique_title"))
        self.assertIn("New work item", targets)
        self.assertIn("Title", targets)
        self.assertEqual(targets[-2:], ["Save", "Save"])
        self.assertIn("el.click(); el.click();", source)
        self.assertIn("names.count(title) >= 2", source)


if __name__ == "__main__":
    unittest.main()
