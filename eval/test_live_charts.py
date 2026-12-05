"""Live charts write two PNGs from stub JSON. No network, no fixture overwrite."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from eval.live_charts import (
    COVERAGE_PNG,
    LEARNING_PNG,
    coverage_of,
    load_runs,
    main,
    write_charts,
)

STUB = {
    "runs": [
        {
            "run_id": "live_warm_7",
            "config": "warm",
            "cost": 1.727464,
            "journeys_completed": 4,
            "journeys_defined": 6,
            "kept": 2,
            "series": "warm_memory",
            "order": 1,
        },
        {
            "run_id": "warm_complete_1",
            "config": "warm",
            "cost": 2.104657,
            "journeys_completed": ["Sign in", "Create a project", "Create and update a work item"],
            "journeys_defined": 6,
            "kept": 1,
            "series": "warm_memory",
            "order": 2,
        },
        {
            "run_id": "cold_r1",
            "config": "cold",
            "cost": 1.576218,
            "journeys_completed": 3,
            "journeys_defined": 6,
            "kept": 1,
            "series": "cold_rediscovery",
            "order": 1,
        },
        {
            "run_id": "naive_r1",
            "config": "naive",
            "cost": 0.03,
            "journeys_completed": 0,
            "journeys_defined": 6,
            "kept": 0,
        },
        {
            "run_id": "scripted_r1",
            "config": "scripted",
            "cost": 0.0,
            "journeys_completed": 0,
            "journeys_defined": 6,
            "kept": 9,
        },
    ]
}


class LiveChartsTest(unittest.TestCase):
    def test_writes_two_live_pngs_from_stub_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stub = root / "runs.json"
            stub.write_text(json.dumps(STUB), encoding="utf-8")
            out = root / "out"
            self.assertEqual(main([str(stub), "--out", str(out)]), 0)
            coverage = out / COVERAGE_PNG
            learning = out / LEARNING_PNG
            for path in (coverage, learning):
                blob = path.read_bytes()
                self.assertTrue(blob.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertGreater(len(blob), 500)
            self.assertFalse((out / "recall_vs_cost.png").exists())
            self.assertFalse((out / "learning_curve.png").exists())
            rows = load_runs(stub)
            warm = next(row for row in rows if row["run_id"] == "live_warm_7")
            self.assertAlmostEqual(warm["coverage"], 4 / 6)
            complete = next(row for row in rows if row["run_id"] == "warm_complete_1")
            self.assertAlmostEqual(complete["coverage"], 3 / 6)
            self.assertEqual(complete["kept"], 1)
            self.assertNotIn("recall", warm)

    def test_stdlib_pngs_when_matplotlib_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            with mock.patch("eval.live_charts._have_matplotlib", return_value=False):
                result = write_charts(out, STUB["runs"])
            self.assertEqual(result["backend"], "stdlib")
            for name in (COVERAGE_PNG, LEARNING_PNG):
                blob = (out / name).read_bytes()
                self.assertTrue(blob.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertGreater(len(blob), 500)

    def test_naive_empty_defined_still_scores_against_six_journeys(self):
        coverage = coverage_of({"journeys_completed": [], "journeys_defined": []})
        self.assertEqual(coverage, 0.0)
        coverage = coverage_of({"journeys_completed": 0, "journeys_defined": 0})
        self.assertEqual(coverage, 0.0)


if __name__ == "__main__":
    unittest.main()
