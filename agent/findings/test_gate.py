"""Replay gate tests. The scripts are local files, not Plane."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from agent.findings.gate import keep_if_replay_fails, replay_result
from agent.findings.model import Finding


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


if __name__ == "__main__":
    unittest.main()
