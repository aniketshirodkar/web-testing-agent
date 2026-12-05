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
    RECALL_LEARNING_PNG,
    RECALL_PNG,
    coverage_of,
    default_runs,
    load_runs,
    main,
    matched_seed_ids_for,
    unique_matched_series,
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
            "matched_seed_ids": ["seed-02", "seed-09"],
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
            "matched_seed_ids": ["seed-09"],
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
    def test_writes_live_pngs_from_stub_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stub = root / "runs.json"
            stub.write_text(json.dumps(STUB), encoding="utf-8")
            out = root / "out"
            self.assertEqual(main([str(stub), "--out", str(out)]), 0)
            for name in (COVERAGE_PNG, LEARNING_PNG, RECALL_PNG, RECALL_LEARNING_PNG):
                blob = (out / name).read_bytes()
                self.assertTrue(blob.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertGreater(len(blob), 500)
            self.assertFalse((out / "recall_vs_cost.png").exists())
            self.assertFalse((out / "learning_curve.png").exists())
            rows = load_runs(stub)
            warm = next(row for row in rows if row["run_id"] == "live_warm_7")
            self.assertAlmostEqual(warm["coverage"], 4 / 6)
            self.assertAlmostEqual(warm["recall"], 2 / 10)
            complete = next(row for row in rows if row["run_id"] == "warm_complete_1")
            self.assertAlmostEqual(complete["coverage"], 3 / 6)
            self.assertEqual(complete["kept"], 1)
            self.assertAlmostEqual(complete["recall"], 1 / 10)
            groups = unique_matched_series(rows)
            warm_series = next(bucket for bucket in groups if bucket["series"] == "warm_memory")
            self.assertEqual([row["unique_matched"] for row in warm_series["rows"]], [2, 2])

    def test_stdlib_pngs_when_matplotlib_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            with mock.patch("eval.live_charts._have_matplotlib", return_value=False):
                result = write_charts(out, STUB["runs"])
            self.assertEqual(result["backend"], "stdlib")
            for name in (COVERAGE_PNG, LEARNING_PNG, RECALL_PNG, RECALL_LEARNING_PNG):
                blob = (out / name).read_bytes()
                self.assertTrue(blob.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertGreater(len(blob), 500)
            self.assertEqual(len(result["files"]), 4)

    def test_naive_empty_defined_still_scores_against_six_journeys(self):
        coverage = coverage_of({"journeys_completed": [], "journeys_defined": []})
        self.assertEqual(coverage, 0.0)
        coverage = coverage_of({"journeys_completed": 0, "journeys_defined": 0})
        self.assertEqual(coverage, 0.0)

    def test_default_runs_hunt_v1_recall_is_matched_over_ten(self):
        rows = {row["run_id"]: row for row in default_runs()}
        hunt = rows["hunt_v1"]
        self.assertEqual(set(hunt["matched_seed_ids"]), {"seed-01", "seed-02", "seed-03", "seed-07", "seed-09"})
        self.assertAlmostEqual(hunt["recall"], 0.5)
        self.assertEqual(hunt["page_coverage"], 1.0)
        self.assertTrue(hunt["seen_only_pages"])
        self.assertGreater(hunt["page_count"], 0)
        surfaces = rows["hunt_surfaces_2"]
        self.assertEqual(surfaces["matched_seed_ids"], ["seed-02"])
        self.assertAlmostEqual(surfaces["recall"], 0.1)
        self.assertEqual(rows["live_warm_7"]["recall"], 0.2)
        self.assertEqual(rows["cold_r2"]["recall"], 0.0)
        self.assertNotIn("scripted_r1", rows)
        scripted = rows["scripted_logged_in_r1"]
        self.assertEqual(scripted["matched_seed_ids"], ["seed-02"])
        self.assertAlmostEqual(scripted["recall"], 0.1)
        self.assertEqual(scripted["kept"], 1)
        self.assertEqual(scripted["cost"], 0.0)
        self.assertEqual(rows["scripted_logged_in_r2"]["kept"], 1)
        self.assertEqual(rows["scripted_logged_in_r3"]["kept"], 1)
        self.assertAlmostEqual(rows["scripted_logged_in_r3"]["recall"], 0.1)
        groups = unique_matched_series(default_runs())
        hunt_series = next(bucket for bucket in groups if bucket["series"] == "cold_hunt")
        self.assertEqual([row["unique_matched"] for row in hunt_series["rows"]], [5, 5, 5, 5])
        remaining = rows["hunt_remaining_1"]
        self.assertEqual(remaining["matched_seed_ids"], [])
        self.assertAlmostEqual(remaining["recall"], 0.0)
        self.assertEqual(remaining["kept"], 0)
        remaining_2 = rows["hunt_remaining_2"]
        self.assertEqual(set(remaining_2["matched_seed_ids"]), {"seed-01", "seed-03"})
        self.assertAlmostEqual(remaining_2["recall"], 0.2)
        self.assertEqual(remaining_2["kept"], 2)
        self.assertEqual(rows["warm_v2_n1"]["matched_seed_ids"], ["seed-01"])
        self.assertEqual(rows["warm_v2_n2"]["matched_seed_ids"], [])
        self.assertEqual(set(rows["warm_v2_n3"]["matched_seed_ids"]), {"seed-01", "seed-03", "seed-09"})
        self.assertNotIn("seed-02", set(rows["warm_v2_n1"]["matched_seed_ids"] + rows["warm_v2_n2"]["matched_seed_ids"] + rows["warm_v2_n3"]["matched_seed_ids"]))
        v2_series = next(bucket for bucket in unique_matched_series(default_runs()) if bucket["series"] == "v2_warm_memory")
        self.assertEqual([row["run_id"] for row in v2_series["rows"]], ["warm_v2_n1", "warm_v2_n2", "warm_v2_n3"])
        self.assertEqual([row["unique_matched"] for row in v2_series["rows"]], [1, 1, 3])
        self.assertEqual(set(rows["probe_04"]["matched_seed_ids"]), {"seed-01", "seed-04"})
        self.assertEqual(set(rows["probe_05"]["matched_seed_ids"]), {"seed-02", "seed-05"})
        self.assertEqual(set(rows["probe_06"]["matched_seed_ids"]), {"seed-01", "seed-02", "seed-03"})
        self.assertEqual(set(rows["probe_08"]["matched_seed_ids"]), {"seed-02", "seed-08", "seed-09"})
        self.assertEqual(set(rows["probe_10"]["matched_seed_ids"]), {"seed-01", "seed-02", "seed-03", "seed-10"})
        self.assertEqual(set(rows["probe_06b"]["matched_seed_ids"]), {"seed-01", "seed-02", "seed-03", "seed-06"})
        probe_series = next(bucket for bucket in unique_matched_series(default_runs()) if bucket["series"] == "warm_probes")
        self.assertEqual([row["run_id"] for row in probe_series["rows"]], ["probe_04", "probe_05", "probe_06", "probe_08", "probe_10", "probe_06b"])
        self.assertEqual([row["unique_matched"] for row in probe_series["rows"]], [2, 4, 5, 7, 8, 9])
        self.assertEqual(rows["warm_learn_1"]["matched_seed_ids"], ["seed-01"])
        self.assertEqual(set(rows["warm_learn_2"]["matched_seed_ids"]), {"seed-01", "seed-02", "seed-03", "seed-09", "seed-10"})
        self.assertEqual(set(rows["warm_learn_3"]["matched_seed_ids"]), {"seed-02", "seed-08"})
        learn_series = next(bucket for bucket in unique_matched_series(default_runs()) if bucket["series"] == "warm_after_probes")
        self.assertEqual([row["run_id"] for row in learn_series["rows"]], ["warm_learn_1", "warm_learn_2", "warm_learn_3"])
        self.assertEqual([row["unique_matched"] for row in learn_series["rows"]], [1, 5, 6])

    def test_matched_seeds_require_kept_reproduced_seeded(self):
        triage = {
            "items": [
                {"run_id": "x", "seed_id": "seed-01", "kept": True, "reproduced": True, "verdict": "seeded"},
                {"run_id": "x", "seed_id": "seed-02", "kept": False, "reproduced": True, "verdict": "seeded"},
                {"run_id": "x", "seed_id": "seed-03", "kept": True, "reproduced": False, "verdict": "seeded"},
                {"run_id": "x", "seed_id": "seed-02", "kept": True, "reproduced": True, "verdict": "duplicate"},
            ]
        }
        self.assertEqual(matched_seed_ids_for("x", triage), ["seed-01"])


if __name__ == "__main__":
    unittest.main()
