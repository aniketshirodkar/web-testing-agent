"""Replay gate tests. The scripts are local files, not Plane."""

import os
import tempfile
import unittest

from agent.findings.gate import keep_if_replay_fails
from agent.findings.model import Finding


class ReplayGateTests(unittest.TestCase):
    def _write(self, source: str) -> str:
        handle = tempfile.NamedTemporaryFile("w", suffix=".py", delete=False)
        handle.write(source)
        handle.close()
        self.addCleanup(os.remove, handle.name)
        return handle.name

    def test_failing_script_is_kept(self):
        path = self._write("import sys\nsys.exit(1)\n")
        self.assertTrue(keep_if_replay_fails(path))

    def test_passing_script_is_rejected(self):
        path = self._write("print('reproduced nothing')\n")
        self.assertFalse(keep_if_replay_fails(path))

    def test_missing_script_raises(self):
        with self.assertRaises(FileNotFoundError):
            keep_if_replay_fails("/tmp/does-not-exist-wta-replay.py")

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


if __name__ == "__main__":
    unittest.main()
