"""Scoring over a tiny fake run dir. No network and no real runs."""

from __future__ import annotations

import json
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from eval.score import V1_SEEDS, learning_chain, main, score_run, summarize

TRIAGE = {
    "run_a": {"finding-1": "seed-01", "finding-2": None},
}
RULES = [{"match": "display properties", "seed": "seed-02"}]


def _write(folder, name, payload):
    (folder / name).write_text(json.dumps(payload), encoding="utf-8")


class ScoreTest(unittest.TestCase):
    def test_seeded_finding_counts_and_false_positive_does_not(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "run_a"
            run.mkdir()
            _write(run, "run.json", {
                "cost": 1.0, "seconds": 60.0,
                "journeys_defined": ["Sign in", "Comment"],
                "journeys_completed": ["Sign in"],
                "pages_visited": ["http://localhost:8080/qa/"],
                "pages_discovered": [
                    "http://localhost:8080/qa/",
                    "http://localhost:8080/qa/settings/",
                ],
            })
            _write(run, "findings.json", [
                {"id": "finding-1", "title": "Your work 404", "actual": "opens an error page"},
                {"id": "finding-2", "title": "Row click opens a dialog", "actual": "nested control"},
            ])
            _write(run, "replay-results.json", [
                {"id": "finding-1", "verdict": "reproduced"},
                {"id": "finding-2", "verdict": "reproduced"},
            ])
            row = score_run(tmp, {"id": "run_a", "config": "cold"}, TRIAGE, RULES)
        self.assertEqual(row["matched"], ["seed-01"])
        self.assertEqual(row["recall"], 1 / len(V1_SEEDS))
        # One seeded finding out of two kept.
        self.assertEqual(row["precision"], 0.5)
        self.assertEqual(row["replay_rate"], 1.0)
        self.assertEqual(row["journey_coverage"], 0.5)
        self.assertEqual(row["journeys_completed"], ["Sign in"])
        self.assertEqual(row["page_coverage"], 0.5)
        self.assertEqual(row["cost_per_valid"], 1.0)

    def test_scripted_rules_match_symptoms_and_penalize_duplicates(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "run_b"
            run.mkdir()
            _write(run, "run.json", {"cost": 0.0, "seconds": 10.0})
            _write(run, "findings.json", [
                {"id": "S-001", "title": "Console error", "actual": "Unable to read work item display properties"},
                {"id": "S-002", "title": "Console error", "actual": "Minified React error #418"},
                {"id": "S-003", "title": "Console error", "actual": "Unable to read work item display properties"},
            ])
            row = score_run(tmp, {"id": "run_b", "config": "scripted"}, {"run_b": "auto"}, RULES)
        self.assertEqual(row["matched"], ["seed-02"])
        self.assertEqual(row["precision"], 1 / 3)
        # Nothing was replayed, so the rate is zero rather than unknown.
        self.assertEqual(row["replay_rate"], 0.0)

    def test_cli_rejects_missing_runs_before_writing_reports(self):
        with TemporaryDirectory() as tmp, redirect_stderr(StringIO()) as stderr:
            out = Path(tmp) / "out"
            with self.assertRaises(SystemExit) as exc:
                main(["--runs-dir", tmp, "--out", str(out)])
            self.assertEqual(exc.exception.code, 2)
            self.assertIn("clean_cold_1/run.json", stderr.getvalue())
            self.assertFalse(out.exists())

    def test_chain_counts_unique_seeds_in_order(self):
        rows = [
            {"id": "cold_1", "chain": 1, "matched": ["seed-01", "seed-03"], "cost": 2.0},
            {"id": "warm_1", "chain": 2, "matched": ["seed-01", "seed-06"], "cost": 1.0},
            {"id": "other", "chain": None, "matched": ["seed-09"], "cost": 1.0},
        ]
        chain = learning_chain(rows)
        self.assertEqual([point["unique"] for point in chain], [2, 3])
        self.assertEqual([point["matched_this_run"] for point in chain], [2, 2])
        self.assertEqual([point["id"] for point in chain], ["cold_1", "warm_1"])

    def test_summary_skips_runs_that_reported_nothing(self):
        rows = [
            {"config": "naive", "recall": 0.0, "precision": None, "replay_rate": None,
             "journey_coverage": None, "cost": 0.01, "cost_per_valid": None, "seconds": 40.0},
            {"config": "naive", "recall": 0.0, "precision": None, "replay_rate": None,
             "journey_coverage": None, "cost": 0.03, "cost_per_valid": None, "seconds": 80.0},
        ]
        table = summarize(rows)
        self.assertEqual(table["naive"]["precision"]["n"], 0)
        self.assertIsNone(table["naive"]["precision"]["mean"])
        self.assertAlmostEqual(table["naive"]["cost"]["mean"], 0.02)


if __name__ == "__main__":
    unittest.main()
