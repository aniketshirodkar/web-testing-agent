"""Harness table and chart files from the sample runs. No network."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from eval.harness import evaluate, format_range
from eval.metrics import mean_and_range

SAMPLE = Path(__file__).resolve().parent / "fixtures" / "sample_runs.json"
CONFIGS = ("warm", "cold", "naive", "scripted")


class HarnessTest(unittest.TestCase):
    def _evaluate(self, runs_path, monkey_matplotlib=None):
        out = tempfile.TemporaryDirectory()
        self.addCleanup(out.cleanup)
        out_dir = Path(out.name)
        if monkey_matplotlib is None:
            result = evaluate(runs_path, out_dir)
        else:
            with mock.patch("eval.harness._have_matplotlib", return_value=monkey_matplotlib):
                result = evaluate(runs_path, out_dir)
        return out_dir, result

    def test_sample_table_has_mean_and_range_for_four_configs(self):
        out_dir, result = self._evaluate(SAMPLE)
        self.assertEqual(len(result["rows"]), 12)
        self.assertEqual([item["config"] for item in result["summary"]], list(CONFIGS))
        for item in result["summary"]:
            self.assertEqual(item["runs"], 3)

        text = (out_dir / "results.md").read_text(encoding="utf-8")
        self.assertIn("mean", text)
        self.assertIn("range", text)
        self.assertIn("root-cause", text)
        self.assertIn("unseeded", text)
        self.assertIn("duplicate left in the report is not valid", text)
        for config in CONFIGS:
            self.assertRegex(text, rf"\|\s*{config}\s*\|\s*3\s*\|")
        for item in result["summary"]:
            for key in ("recall", "precision", "replay_rate", "journey_coverage",
                        "page_coverage", "cost", "seconds", "cost_per_valid"):
                self.assertIn(format_range(item[key]), text)

        scripted = next(item for item in result["summary"] if item["config"] == "scripted")
        self.assertEqual(scripted["cost"], {"mean": 0.0, "min": 0.0, "max": 0.0})
        self.assertIn("0.000 (0.000–0.000)", text)

        warm_recall = [row["recall"] for row in result["rows"] if row["config"] == "warm"]
        self.assertEqual(warm_recall, [1.0, 0.75, 1.0])
        self.assertEqual(format_range(mean_and_range(warm_recall)), format_range(
            next(item for item in result["summary"] if item["config"] == "warm")["recall"]
        ))
        naive_run_2 = next(row for row in result["rows"] if row["config"] == "naive" and row["run"] == 2)
        self.assertEqual(naive_run_2["recall"], 0.5)
        self.assertEqual(naive_run_2["precision"], 1.0)
        naive_run_3 = next(row for row in result["rows"] if row["config"] == "naive" and row["run"] == 3)
        self.assertAlmostEqual(naive_run_3["precision"], 1 / 3)
        scripted_run_3 = next(row for row in result["rows"] if row["config"] == "scripted" and row["run"] == 3)
        self.assertEqual(scripted_run_3["recall"], 0.0)
        self.assertEqual(scripted_run_3["cost_per_valid"], 0.0)

    def test_csvs_and_pngs(self):
        out_dir, result = self._evaluate(SAMPLE)
        with (out_dir / "recall_vs_cost.csv").open(encoding="utf-8", newline="") as handle:
            recall_rows = list(csv.reader(handle))
        with (out_dir / "learning_curve.csv").open(encoding="utf-8", newline="") as handle:
            curve_rows = list(csv.reader(handle))
        self.assertEqual(recall_rows[0], ["config", "run", "recall", "cost"])
        self.assertEqual(curve_rows[0], ["run_index", "recall", "cost"])
        self.assertEqual(len(recall_rows), 13)
        self.assertEqual(len(curve_rows), 4)
        self.assertEqual([row[0] for row in curve_rows[1:]], [str(i) for i in range(1, 4)])
        scripted_costs = [float(row[3]) for row in recall_rows[1:] if row[0] == "scripted"]
        self.assertEqual(scripted_costs, [0.0, 0.0, 0.0])
        for row, record in zip(recall_rows[1:], result["rows"]):
            self.assertEqual(row[0], record["config"])
            self.assertEqual(int(row[1]), record["run"])
            self.assertAlmostEqual(float(row[2]), record["recall"])
            self.assertAlmostEqual(float(row[3]), record["cost"])
        for name in ("recall_vs_cost.png", "learning_curve.png"):
            blob = (out_dir / name).read_bytes()
            self.assertTrue(blob.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertGreater(len(blob), 500)

    def test_stdlib_png_when_matplotlib_is_missing(self):
        out_dir, result = self._evaluate(SAMPLE, monkey_matplotlib=False)
        self.assertEqual(result["charts"], "stdlib")
        for name in ("recall_vs_cost.png", "learning_curve.png"):
            blob = (out_dir / name).read_bytes()
            self.assertTrue(blob.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertGreater(len(blob), 500)
        self.assertTrue((out_dir / "recall_vs_cost.csv").is_file())
        self.assertTrue((out_dir / "learning_curve.csv").is_file())

    def test_undefined_metrics_render_as_na(self):
        payload = {
            "seed_ids": ["s1"],
            "journeys_defined": ["sign_in"],
            "pages_discovered": ["/"],
            "runs": [{
                "config": "empty",
                "run": 1,
                "cost": 1.0,
                "seconds": 10,
                "finding_ids": [],
                "valid_finding_ids": [],
                "matched_seed_ids": [],
                "replay_failures": [],
                "journeys_completed": [],
                "pages_visited": [],
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runs_path = root / "runs.json"
            runs_path.write_text(json.dumps(payload), encoding="utf-8")
            out_dir, result = self._evaluate(runs_path, monkey_matplotlib=False)
        row = result["rows"][0]
        self.assertIsNone(row["precision"])
        self.assertIsNone(row["replay_rate"])
        self.assertIsNone(row["cost_per_valid"])
        self.assertEqual(row["recall"], 0.0)
        text = (out_dir / "results.md").read_text(encoding="utf-8")
        self.assertIn("n/a", text)
        self.assertIn("| empty | 1 |", text)

    def test_missing_discovered_uses_same_origin_paths_the_run_saw(self):
        payload = {
            "seed_ids": ["s1"],
            "journeys_defined": ["sign_in"],
            "runs": [{
                "config": "live",
                "run": 1,
                "cost": 1.0,
                "seconds": 10,
                "finding_ids": ["f1"],
                "valid_finding_ids": ["f1"],
                "matched_seed_ids": ["s1"],
                "replay_failures": [],
                "journeys_completed": ["sign_in"],
                "pages_visited": [
                    "http://localhost:8080/qa/",
                    "http://localhost:8080/qa/projects/",
                    "http://localhost:8080/qa/",
                ],
                "origin": "http://localhost:8080",
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runs_path = root / "runs.json"
            runs_path.write_text(json.dumps(payload), encoding="utf-8")
            _out_dir, result = self._evaluate(runs_path, monkey_matplotlib=False)
        self.assertEqual(result["rows"][0]["page_coverage"], 1.0)


if __name__ == "__main__":
    unittest.main()
