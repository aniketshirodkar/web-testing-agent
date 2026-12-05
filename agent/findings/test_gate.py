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
        self.assertIn("'target': 'Projects'", source)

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
            actions = _spec_from_script(path)["actions"]
        original = [dict(row["action"]) for row in history[8:13]]
        self.assertEqual(actions[0], {"type": "navigate", "target": "http://localhost:8080", "value": ""})
        self.assertEqual(
            [row.get("target") for row in actions[1:5]],
            ["Email", "Continue", "Password", "Go to workspace"],
        )
        self.assertEqual(actions[1]["value"], "guest@example.com")
        self.assertEqual(actions[1:], original)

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
        self.assertIn("Projects", targets)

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
        self.assertNotEqual(actions[0].get("target"), "Email")
        targets = [row.get("target") for row in actions]
        self.assertIn("Projects", targets)
        self.assertIn("Create new project", targets)
        self.assertLess(targets.index("Projects"), targets.index("Create new project"))
        self.assertEqual(
            [row.get("target") for row in actions[1:5]],
            ["Email", "Continue", "Password", "Go to workspace"],
        )


if __name__ == "__main__":
    unittest.main()
