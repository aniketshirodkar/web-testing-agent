"""Pure metric tests. No run files and no network."""

from __future__ import annotations

import unittest

from eval.metrics import (
    accepted_valid_count,
    cost_per_valid,
    journey_coverage,
    mean_and_range,
    page_coverage,
    precision,
    replay_rate,
    same_origin_paths,
    seeded_recall,
)


class MetricsTest(unittest.TestCase):
    def test_seeded_recall_is_a_human_root_cause_match(self):
        # The human matched s1 only. "other" is not a seed. The repeated s1 counts once.
        self.assertEqual(seeded_recall(["s1", "s1", "other"], ["s1", "s2"]), 0.5)
        self.assertEqual(seeded_recall(["s1", "s2", "s3", "s4"], ["s1", "s2", "s3", "s4"]), 1.0)
        self.assertEqual(seeded_recall([], ["s1"]), 0.0)
        self.assertIsNone(seeded_recall(["s1"], []))

    def test_precision_counts_unseeded_bugs_and_not_duplicates(self):
        # First a is valid, the second a is a duplicate left in the report, b is valid, c is not.
        self.assertEqual(precision(["a", "b"], ["a", "a", "b", "c"]), 0.5)
        # A real bug that was not seeded still counts. This function does not know the seed list.
        self.assertEqual(precision(["real-unseeded"], ["real-unseeded"]), 1.0)
        self.assertEqual(precision(3, 4), 0.75)
        self.assertEqual(accepted_valid_count(["a", "b"], ["a", "a", "b", "c"]), 2)
        self.assertIsNone(precision([], []))
        self.assertIsNone(precision(0, 0))

    def test_replay_rate_is_the_share_that_reproduces(self):
        # f1 did not reproduce. The other three did.
        self.assertEqual(replay_rate(["f2", "f3", "f4"], ["f1", "f2", "f3", "f4"]), 0.75)
        self.assertEqual(replay_rate(3, 4), 0.75)
        self.assertEqual(replay_rate([], ["a"]), 0.0)
        self.assertEqual(replay_rate(5, 4), 1.0)
        self.assertIsNone(replay_rate([], []))

    def test_journey_and_page_coverage(self):
        self.assertEqual(journey_coverage(["sign_in", "extra"], ["sign_in", "comment"]), 0.5)
        self.assertEqual(journey_coverage(["sign_in", "sign_in"], ["sign_in"]), 1.0)
        self.assertIsNone(journey_coverage(["sign_in"], []))
        self.assertEqual(page_coverage(["/a", "/a", "/missing"], ["/a", "/b"]), 0.5)
        self.assertIsNone(page_coverage(["/a"], []))
        self.assertEqual(
            same_origin_paths(
                [
                    "http://localhost:8080/qa/projects/",
                    "http://localhost:8080/qa/projects/?next=1",
                    "https://other.example/qa/",
                    "/already-a-path",
                ],
                origin="http://localhost:8080",
            ),
            ["/qa/projects/", "/already-a-path"],
        )

    def test_cost_per_valid(self):
        self.assertEqual(cost_per_valid(4.0, 2), 2.0)
        self.assertEqual(cost_per_valid(0, 4), 0.0)
        self.assertIsNone(cost_per_valid(4.0, 0))
        self.assertIsNone(cost_per_valid(0, 0))

    def test_mean_and_range(self):
        self.assertEqual(mean_and_range([10, -2, 4]), {"mean": 4.0, "min": -2.0, "max": 10.0})
        self.assertEqual(mean_and_range([2]), {"mean": 2.0, "min": 2.0, "max": 2.0})
        self.assertEqual(mean_and_range([]), {"mean": None, "min": None, "max": None})


if __name__ == "__main__":
    unittest.main()
