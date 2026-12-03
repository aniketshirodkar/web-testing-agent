"""Validator, budget stop, and token cost."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agent.trace.budget import LONG_CONTEXT_FROM, Budget
from agent.trace.cost import cost
from agent.trace.model import (
    PHASES,
    REQUIRED_FIELDS,
    append_step,
    read_steps,
    validate_step,
)

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "viewer" / "sample.jsonl"
SCHEMA = ROOT / "schema" / "step.schema.json"


def _valid_step() -> dict:
    return {
        "run_id": "run-sample-001",
        "step": 1,
        "ts": "2026-12-02T18:00:00Z",
        "phase": "plan",
        "intent": "Plan the admin sign-in journey before touching the product.",
        "action": {"type": "none", "target": None, "value": None},
        "observation": {
            "url": "http://localhost:8080/",
            "status": 200,
            "screenshot": None,
            "console_errors": [],
            "failed_requests": [],
        },
        "model_call": {
            "model": "grok-4.3",
            "input_tokens": 1500,
            "cached_input_tokens": 1000,
            "output_tokens": 200,
            "cost_usd": 0.001325,
            "latency_ms": 812,
        },
        "budget_remaining_usd": 3.998675,
        "outcome": "Next step is to open the sign-in page.",
        "finding_ids": [],
        "note": "extra keys are allowed",
    }


class TraceTests(unittest.TestCase):
    def test_valid_step(self) -> None:
        step = _valid_step()
        validate_step(step)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runs" / "sample.jsonl"
            append_step(path, step)
            second = _valid_step()
            second["step"] = 2
            second["phase"] = "explore"
            append_step(path, second)
            got = read_steps(path)
        self.assertEqual([item["step"] for item in got], [1, 2])
        self.assertEqual(got[0]["note"], "extra keys are allowed")
        self.assertEqual(got[0]["model_call"]["cost_usd"], step["model_call"]["cost_usd"])

        sample = read_steps(SAMPLE)
        self.assertEqual(len(sample), 3)
        self.assertEqual([item["phase"] for item in sample], ["plan", "explore", "journey"])
        for item in sample:
            self.assertAlmostEqual(item["model_call"]["cost_usd"], cost(item["model_call"]), places=8)

        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        self.assertEqual(schema["required"], list(REQUIRED_FIELDS))
        self.assertEqual(schema["properties"]["phase"]["enum"], list(PHASES))

    def test_missing_field(self) -> None:
        step = _valid_step()
        del step["outcome"]
        with self.assertRaises(ValueError) as caught:
            validate_step(step)
        self.assertIn("missing field: outcome", str(caught.exception))

        nested = _valid_step()
        del nested["observation"]["url"]
        with self.assertRaises(ValueError) as caught:
            validate_step(nested)
        self.assertIn("missing field: observation.url", str(caught.exception))

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.jsonl"
            with self.assertRaises(ValueError) as caught:
                append_step(path, step)
            self.assertIn("missing field: outcome", str(caught.exception))
            self.assertFalse(path.exists())

    def test_budget_stop(self) -> None:
        budget = Budget()
        self.assertEqual(budget.cap_usd, 4.0)
        self.assertEqual(budget.time_cap_s, 40 * 60)
        self.assertEqual(budget.remaining(), 4.0)
        # A call that spends the cap exactly may start. One cent past may not.
        self.assertFalse(budget.would_exceed(4.0))
        self.assertTrue(budget.would_exceed(4.01))
        budget.charge(3.95)
        self.assertFalse(budget.would_exceed(0.05))
        self.assertTrue(budget.would_exceed(0.06))
        # Stopped before the call, so the over-cap amount was not charged.
        self.assertAlmostEqual(budget.remaining(), 0.05, places=8)

        clock = {"t": 100.0}
        timed = Budget(time_cap_s=40 * 60, monotonic=lambda: clock["t"])
        self.assertFalse(timed.would_exceed(0.01))
        clock["t"] = 100.0 + 40 * 60
        self.assertTrue(timed.would_exceed(0.01))
        self.assertEqual(timed.remaining(), 4.0)

    def test_cost_math(self) -> None:
        # grok-4.3 below 200k, per 1M tokens: input 1.25, cached 0.20, output 2.50.
        # 100_000 tokens stays on the short-context rates.
        uncached = cost(
            {
                "model": "grok-4.3",
                "input_tokens": 100_000,
                "cached_input_tokens": 0,
                "output_tokens": 0,
            }
        )
        cached = cost(
            {
                "model": "grok-4.3",
                "input_tokens": 100_000,
                "cached_input_tokens": 100_000,
                "output_tokens": 0,
            }
        )
        self.assertAlmostEqual(uncached, 0.125, places=8)
        self.assertAlmostEqual(cached, 0.02, places=8)
        self.assertLess(cached, uncached)

        # 400 uncached @ 1.25, 800 cached @ 0.20, 180 output @ 2.50
        # = (500 + 160 + 450) / 1e6 = 0.00111
        mixed = cost(
            {
                "model": "grok-4.3",
                "input_tokens": 1200,
                "cached_input_tokens": 800,
                "output_tokens": 180,
            }
        )
        self.assertAlmostEqual(mixed, 0.00111, places=8)

        # Prompt at the threshold uses long-context rates for every token.
        self.assertEqual(LONG_CONTEXT_FROM, 200_000)
        long = cost(
            {
                "model": "grok-4.7",
                "input_tokens": 200_000,
                "cached_input_tokens": 50_000,
                "output_tokens": 1_000,
            }
        )
        # uncached 150_000 @ 4.00, cached 50_000 @ 1.00, output 1_000 @ 12.00
        # = (600_000 + 50_000 + 12_000) / 1e6 = 0.662
        self.assertAlmostEqual(long, 0.662, places=8)
        short = cost(
            {
                "model": "grok-4.7",
                "input_tokens": 199_999,
                "cached_input_tokens": 0,
                "output_tokens": 0,
            }
        )
        self.assertAlmostEqual(short, 199_999 * 2.00 / 1_000_000, places=8)


if __name__ == "__main__":
    unittest.main()
