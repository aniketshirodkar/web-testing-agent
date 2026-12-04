"""Matrix command tests. No network and no API key."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class MatrixTest(unittest.TestCase):
    def _env_without_key(self):
        env = os.environ.copy()
        env.pop("XAI_API_KEY", None)
        return env

    def test_score_writes_results_without_api_key(self):
        payload = {
            "seed_ids": ["s1"],
            "runs": [{
                "config": "tiny",
                "cost": 0.5,
                "seconds": 3,
                "finding_ids": ["f1"],
                "valid_finding_ids": ["f1"],
                "matched_seed_ids": ["s1"],
                "replay_failures": [],
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runs_path = root / "runs.json"
            runs_path.write_text(json.dumps(payload), encoding="utf-8")
            out_dir = root / "out"
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "eval.matrix",
                    "--runs",
                    str(runs_path),
                    "--out",
                    str(out_dir),
                ],
                cwd=ROOT,
                env=self._env_without_key(),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            text = (out_dir / "results.md").read_text(encoding="utf-8")
            self.assertIn("| tiny | 1 |", text)

    def test_execute_with_key_still_reports_not_run(self):
        from unittest.mock import patch
        from eval.matrix import main
        from contextlib import redirect_stdout
        from io import StringIO
        output = StringIO()
        with patch.dict(os.environ, {"XAI_API_KEY": "fixture"}), redirect_stdout(output):
            self.assertEqual(main(["--execute"]), 2)
        self.assertIn("NOT_RUN", output.getvalue())

    def test_execute_without_key_exits_2(self):
        proc = subprocess.run(
            [sys.executable, "-m", "eval.matrix", "--execute"],
            cwd=ROOT,
            env=self._env_without_key(),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("not run from this command", proc.stdout)


if __name__ == "__main__":
    unittest.main()
