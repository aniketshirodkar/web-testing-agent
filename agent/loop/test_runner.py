"""Loop tests. No network. FakeModel and FakeBrowser stand in for xAI and the browser."""

import json
import os
import tempfile
import unittest

from agent.loop.model import (
    FAST_MODEL,
    STRONG_MODEL,
    MissingApiKeyError,
    ModelClient,
    ModelResponse,
    cost_usd,
    default_worst_case_cost_usd,
    model_for_purpose,
)
from agent.loop.runner import run
from agent.loop.shape import (
    ACTION_TYPES,
    BUDGET_CAP_USD,
    MODEL_CALL_KEYS,
    OBSERVATION_KEYS,
    TRACE_KEYS,
)
from agent.loop.trace import TraceWriter

JOURNEYS = [
    "sign in",
    "create a project",
    "create and update a work item",
    "comment",
    "add it to a cycle",
    "guest is denied a change",
]

BRIEF = "Plane is a work tracker at http://localhost:8080. Roles: admin, member, guest."


class FakeModel:
    def __init__(self, script, cost_usd: float = 0.0):
        self.script = list(script)
        self.cost_usd = cost_usd
        self.calls = []

    def complete(self, messages, *, purpose, timeout=120):
        self.calls.append({"purpose": purpose, "timeout": timeout, "messages": messages})
        if not self.script:
            raise RuntimeError("FakeModel script exhausted")
        item = self.script.pop(0)
        content = item if isinstance(item, str) else json.dumps(item)
        return ModelResponse(
            content=content,
            model="fake",
            input_tokens=10,
            cached_input_tokens=0,
            output_tokens=5,
            cost_usd=self.cost_usd,
            latency_ms=1,
        )


class FakeBrowser:
    def __init__(self):
        self.calls = []

    def do(self, action):
        self.calls.append(dict(action))
        return {
            "url": "http://localhost:8080/",
            "status": 200,
            "screenshot": "shots/step.png",
            "console_errors": [],
            "failed_requests": [],
        }


def _script():
    return [
        {"type": "none", "target": "", "value": "", "intent": "plan the run from the brief"},
        {
            "type": "navigate",
            "target": "http://localhost:8080",
            "value": "",
            "intent": "open the app",
        },
        {"type": "none", "target": "", "value": "", "intent": "explore finished"},
        {"type": "click", "target": "Sign in", "value": "", "intent": "sign in"},
        {"type": "none", "target": "", "value": "", "intent": "journey finished"},
        {"type": "back", "target": "", "value": "", "intent": "adversarial back"},
        {"type": "refresh", "target": "", "value": "", "intent": "adversarial refresh"},
        {"type": "new_tab", "target": "", "value": "", "intent": "adversarial new tab"},
        {"type": "destroy", "target": "body", "value": "", "intent": "bad type action"},
        {"type": "none", "target": "", "value": "", "intent": "adversarial finished"},
        {
            "type": "none",
            "target": "",
            "value": "",
            "intent": "review the run",
            "findings": [
                {
                    "id": "f-guest",
                    "title": "Guest can edit a work item",
                    "severity": "major",
                    "category": "access control",
                    "role": "guest",
                    "account_email": "guest@example.com",
                    "steps": [
                        "Open a fresh session",
                        "Sign in as guest@example.com",
                        "Open a work item",
                        "Change the title",
                    ],
                    "expected": "The guest is denied the change",
                    "actual": "The title was saved",
                    "evidence": {
                        "screenshot_paths": ["shots/step.png"],
                        "console": [],
                        "network": [],
                        "trace_step_ids": [4],
                    },
                    "replay_script": "replays/f-guest.py",
                    "confidence": 0.7,
                }
            ],
        },
        {
            "type": "none",
            "target": "",
            "value": "",
            "intent": "report",
            "what_to_test_next": ["guest is denied a change"],
        },
    ]


class LoopTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.trace_path = os.path.join(self.tmpdir.name, "trace.jsonl")
        self.summary_path = os.path.join(self.tmpdir.name, "summary.md")

    def _text(self, path: str) -> str:
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def test_short_run_writes_valid_jsonl(self):
        model = FakeModel(_script())
        browser = FakeBrowser()
        result = run(
            BRIEF,
            JOURNEYS,
            browser=browser,
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
        )
        self.assertEqual(result.stop_reason, "completed")
        self.assertEqual(result.phases_completed, list(
            ("plan", "explore", "journey", "adversarial", "review", "report")
        ))
        lines = [line for line in self._text(self.trace_path).splitlines() if line]
        self.assertEqual(len(lines), 12)
        rows = [json.loads(line) for line in lines]
        phases = []
        for index, row in enumerate(rows, start=1):
            self.assertEqual(list(row.keys()), list(TRACE_KEYS))
            self.assertEqual(row["step"], index)
            self.assertEqual(row["run_id"], result.run_id)
            self.assertLessEqual(row["budget_remaining_usd"], BUDGET_CAP_USD)
            self.assertEqual(set(row["action"]), {"type", "target", "value"})
            self.assertEqual(set(row["observation"]), set(OBSERVATION_KEYS))
            self.assertEqual(set(row["model_call"]), set(MODEL_CALL_KEYS))
            self.assertIsInstance(row["finding_ids"], list)
            if not phases or phases[-1] != row["phase"]:
                phases.append(row["phase"])
        self.assertEqual(
            phases,
            ["plan", "explore", "journey", "adversarial", "review", "report"],
        )
        adversarial = [row["action"]["type"] for row in rows if row["phase"] == "adversarial"]
        for kind in ("back", "refresh", "new_tab", "destroy"):
            self.assertIn(kind, adversarial)
        self.assertNotIn("destroy", ACTION_TYPES)
        requested = [call["type"] for call in browser.calls]
        for kind in ("back", "refresh", "new_tab", "destroy"):
            self.assertIn(kind, requested)
        self.assertNotIn("none", requested)
        purposes = [call["purpose"] for call in model.calls]
        self.assertTrue(all(purpose == "action" for purpose in purposes[:-2]))
        self.assertEqual(purposes[-2:], ["review", "report"])
        self.assertEqual(rows[10]["finding_ids"], ["f-guest"])
        self.assertEqual(result.findings[0].steps[0], "1. Open a fresh session")
        summary = self._text(self.summary_path)
        self.assertIn("## Coverage", summary)
        self.assertIn("## Top findings", summary)
        self.assertIn("## Cost", summary)
        self.assertIn("## What to test next", summary)
        self.assertIn("Stop: completed", summary)
        self.assertIn("sign in", summary)
        self.assertIn("guest is denied a change", summary)

    def test_budget_stop_writes_summary_without_a_model_call(self):
        model = FakeModel(_script())
        browser = FakeBrowser()
        result = run(
            BRIEF,
            JOURNEYS,
            browser=browser,
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            worst_case_cost=5.0,
        )
        self.assertEqual(result.stop_reason, "budget")
        self.assertEqual(result.steps, 0)
        self.assertEqual(model.calls, [])
        self.assertEqual(browser.calls, [])
        self.assertEqual(self._text(self.trace_path), "")
        summary = self._text(self.summary_path)
        self.assertIn("Stop: budget", summary)
        self.assertIn("partial", summary)
        self.assertIn("## Coverage", summary)
        self.assertIn("## Top findings", summary)
        self.assertIn("## Cost", summary)
        self.assertIn("## What to test next", summary)
        self.assertIn("sign in", summary)
        self.assertIn("worst-case cost exceeded", summary)

    def test_budget_stop_mid_run_does_not_start_the_over_budget_call(self):
        model = FakeModel(_script(), cost_usd=1.5)
        browser = FakeBrowser()
        result = run(
            BRIEF,
            JOURNEYS,
            browser=browser,
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            worst_case_cost=1.5,
        )
        self.assertEqual(result.stop_reason, "budget")
        self.assertEqual(len(model.calls), 2)
        self.assertEqual(result.steps, 2)
        self.assertAlmostEqual(result.cost_usd, 3.0)
        self.assertAlmostEqual(result.budget_remaining_usd, 1.0)
        summary = self._text(self.summary_path)
        self.assertIn("Stop: budget", summary)
        self.assertIn("partial", summary)

    def test_time_cap_writes_summary_without_a_model_call(self):
        reads = {"n": 0}

        def clock():
            reads["n"] += 1
            return 0 if reads["n"] == 1 else 10_000

        model = FakeModel(_script())
        result = run(
            BRIEF,
            ["sign in"],
            browser=FakeBrowser(),
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            clock=clock,
        )
        self.assertEqual(result.stop_reason, "time_cap")
        self.assertEqual(model.calls, [])
        summary = self._text(self.summary_path)
        self.assertIn("Stop: time_cap", summary)
        self.assertIn("partial", summary)

    def test_max_steps_stops_a_model_that_never_finishes(self):
        model = FakeModel(
            [{"type": "wait", "target": "", "value": "", "intent": "spin"}] * 10
        )
        result = run(
            BRIEF,
            ["sign in"],
            browser=FakeBrowser(),
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            max_steps=3,
        )
        self.assertEqual(result.stop_reason, "max_steps")
        self.assertEqual(result.steps, 3)
        self.assertEqual(len(model.calls), 3)
        self.assertIn("Stop: max_steps", self._text(self.summary_path))

    def test_missing_api_key_raises_before_any_network_call(self):
        previous = os.environ.pop("XAI_API_KEY", None)
        try:
            with self.assertRaises(MissingApiKeyError) as raised:
                ModelClient()
            self.assertIn("XAI_API_KEY", str(raised.exception))
            with self.assertRaises(MissingApiKeyError):
                ModelClient(api_key="  ")
        finally:
            if previous is not None:
                os.environ["XAI_API_KEY"] = previous

    def test_documented_model_ids_and_prices(self):
        self.assertEqual(FAST_MODEL, "grok-4.3")
        self.assertEqual(STRONG_MODEL, "grok-4.7")
        self.assertEqual(model_for_purpose("action"), FAST_MODEL)
        self.assertEqual(model_for_purpose("review"), STRONG_MODEL)
        self.assertEqual(model_for_purpose("finding"), STRONG_MODEL)
        self.assertEqual(model_for_purpose("report"), STRONG_MODEL)
        # Short-context rates (prompt under 200k tokens).
        self.assertAlmostEqual(cost_usd("grok-4.3", 100_000, 0, 0), 0.125)
        self.assertAlmostEqual(cost_usd("grok-4.3", 100_000, 100_000, 0), 0.020)
        self.assertAlmostEqual(cost_usd("grok-4.3", 0, 0, 100_000), 0.250)
        self.assertAlmostEqual(cost_usd("grok-4.7", 100_000, 0, 0), 0.20)
        self.assertAlmostEqual(cost_usd("grok-4.7", 100_000, 100_000, 0), 0.05)
        self.assertAlmostEqual(cost_usd("grok-4.7", 0, 0, 100_000), 0.60)
        # At 200k tokens the whole request uses the long-context rates.
        self.assertAlmostEqual(cost_usd("grok-4.3", 1_000_000, 0, 0), 2.50)
        self.assertAlmostEqual(cost_usd("grok-4.3", 1_000_000, 1_000_000, 0), 0.40)
        self.assertAlmostEqual(cost_usd("grok-4.7", 200_000, 0, 0), 0.80)
        self.assertAlmostEqual(cost_usd("grok-4.7", 200_000, 0, 1_000), 0.80 + 0.012)
        self.assertAlmostEqual(default_worst_case_cost_usd(), 0.096)
        self.assertLess(default_worst_case_cost_usd() * 40, BUDGET_CAP_USD)
        client = ModelClient(api_key="test-key")
        self.assertEqual(client.base_url, "https://api.x.ai/v1")

    def test_trace_writer_rejects_a_short_record(self):
        writer = TraceWriter(self.trace_path)
        with self.assertRaises(ValueError):
            writer.append({"run_id": "x"})


if __name__ == "__main__":
    unittest.main()
