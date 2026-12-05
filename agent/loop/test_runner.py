"""Loop tests. No network. FakeModel and FakeBrowser stand in for xAI and the browser."""

import json
import os
import tempfile
import unittest
from unittest.mock import patch

from agent.memory import MemoryStore
from agent.loop.model import (
    FAST_MODEL,
    REVIEW_MODEL,
    STRONG_MODEL,
    MissingApiKeyError,
    ModelClient,
    ModelResponse,
    cost_usd,
    default_worst_case_cost_usd,
    model_for_purpose,
)
from agent.findings.model import Finding
from agent.loop.runner import run, _fill_replay_plan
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

# Required before adversarial type none: refresh, new_tab or switch_tab,
# consecutive clicks on the same Save target, back, and type of a negative number.
ADVERSARIAL_GATES = [
    {"type": "back", "target": "", "value": "", "intent": "adversarial back"},
    {"type": "refresh", "target": "", "value": "", "intent": "adversarial refresh"},
    {"type": "new_tab", "target": "", "value": "", "intent": "adversarial new tab"},
    {"type": "click", "target": "Save", "value": "", "intent": "first save"},
    {"type": "click", "target": "Save", "value": "", "intent": "double save"},
    {"type": "type", "target": "Months", "value": "-1", "intent": "invalid numeric"},
]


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
        self.role = "member"
        self.base_url = "http://localhost:8080"

    def do(self, action):
        self.calls.append(dict(action))
        kind = action.get("type")
        target = str(action.get("target") or "")
        if kind == "switch_role":
            self.role = action.get("target")
            url = "http://localhost:8080/qa/"
        elif kind == "navigate":
            url = action.get("target") or "http://localhost:8080/qa/"
        elif "save" in target.casefold():
            url = "http://localhost:8080/qa/projects/x/issues/"
        elif "cycle" in target.casefold():
            url = "http://localhost:8080/qa/projects/x/cycles/"
        else:
            url = "http://localhost:8080/qa/"
        return {
            "url": url,
            "status": 200,
            "screenshot": "shots/step.png",
            "console_errors": ["fixture error"],
            "failed_requests": [],
        }

    def observe(self):
        return {
            "url": "http://localhost:8080/qa/",
            "status": 200,
            "screenshot": "shots/step.png",
            "console_errors": [],
            "failed_requests": [],
        }


def _finding(finding_id, title, replay_script, actual="The title was saved", category="access control"):
    return {
        "id": finding_id,
        "title": title,
        "severity": "major",
        "category": category,
        "role": "guest",
        "account_email": "guest@example.com",
        "steps": [
            "Open a fresh session",
            "Sign in as guest@example.com",
            "Open a work item",
            "Change the title",
        ],
        "expected": "The guest is denied the change",
        "actual": actual,
        "evidence": {
            "screenshot_paths": ["shots/step.png"],
            "console": [],
            "network": [],
            "trace_step_ids": [4],
        },
        "replay_script": replay_script,
        "confidence": 0.7,
    }


def _script(fail_replay=None, pass_replay=None):
    if fail_replay is None:
        fail_replay = "import sys\nsys.exit(1)\n"
    if pass_replay is None:
        pass_replay = "import sys\nsys.exit(0)\n"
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
        {"type": "switch_role", "target": "admin", "value": "", "intent": "admin"},
        {"type": "switch_role", "target": "guest", "value": "", "intent": "guest"},
        {"type": "navigate", "target": "http://localhost:8080/qa/browse/APOLLO-2", "value": "", "intent": "guest sequence"},
        {"type": "select", "target": "Cycle 1", "value": "Done", "intent": "complete cycle item"},
        {"type": "none", "target": "", "value": "", "intent": "journey finished"},
        *ADVERSARIAL_GATES,
        {"type": "destroy", "target": "body", "value": "", "intent": "bad type action"},
        {"type": "none", "target": "", "value": "", "intent": "adversarial finished"},
        {
            "type": "none",
            "target": "",
            "value": "",
            "intent": "review the run",
            "findings": [
                _finding("f-guest", "Guest can edit a work item", fail_replay),
                _finding(
                    "f-clean",
                    "Clean pass should vanish",
                    pass_replay,
                    actual="Nothing was saved",
                ),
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

    @patch("agent.loop.runner.replay_diagnostic", return_value=("reproduced", "exit_42"))
    def test_short_run_writes_valid_jsonl(self, replay):
        plan = json.dumps({"steps": [2, 4], "field": "console_errors", "contains": "fixture error"})
        model = FakeModel(_script(plan, "invalid replay"))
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
        self.assertEqual(len(lines), 19)
        rows = [json.loads(line) for line in lines]
        phases = []
        for index, row in enumerate(rows, start=1):
            self.assertEqual(list(row.keys()), [*TRACE_KEYS, "role"])
            self.assertIn(row["role"], ("", "member", "admin", "guest"))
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
        for kind in ("back", "refresh", "new_tab", "type", "destroy"):
            self.assertIn(kind, adversarial)
        typed = [row["action"]["value"] for row in rows if row["phase"] == "adversarial" and row["action"]["type"] == "type"]
        self.assertIn("-1", typed)
        self.assertNotIn("destroy", ACTION_TYPES)
        requested = [call["type"] for call in browser.calls]
        for kind in ("back", "refresh", "new_tab", "type", "destroy"):
            self.assertIn(kind, requested)
        self.assertNotIn("none", requested)
        purposes = [call["purpose"] for call in model.calls]
        self.assertTrue(all(purpose == "action" for purpose in purposes[:-2]))
        self.assertEqual(purposes[-2:], ["review", "report"])
        review_row = next(row for row in rows if row["phase"] == "review")
        self.assertEqual(review_row["finding_ids"], ["f-guest", "f-clean"])
        self.assertEqual([item.id for item in result.findings], ["f-guest"])
        stored = json.loads(self._text(os.path.join(self.tmpdir.name, "findings.json")))
        self.assertEqual(stored, [result.findings[0].to_dict()])
        self.assertTrue(os.path.isfile(os.path.join(self.tmpdir.name, stored[0]["replay_script"])))
        self.assertEqual(result.findings[0].steps[0], "1. Open a fresh session")
        summary = self._text(self.summary_path)
        self.assertIn("## Coverage", summary)
        self.assertIn("## Top findings", summary)
        self.assertIn("## Cost", summary)
        self.assertIn("## Cost by phase", summary)
        self.assertIn("## Cost by model", summary)
        self.assertIn("- plan: $0.000000", summary)
        self.assertIn("- fake: $0.000000", summary)
        self.assertIn("## What to test next", summary)
        self.assertIn("Stop: completed", summary)
        self.assertIn("- Journeys covered: none", summary)
        self.assertIn("sign in", summary)
        self.assertIn("guest is denied a change", summary)
        self.assertIn("Guest can edit a work item", summary)
        self.assertNotIn("Clean pass should vanish", summary)
        review = model.calls[-2]["messages"][0]["content"]
        self.assertIn("one JSON object only", review)
        self.assertIn(
            "broken behavior, wrong data, console and network errors, dead ends, "
            "confusing copy, accessibility, layout, slow pages, and basic security hygiene",
            review,
        )
        action = model.calls[0]["messages"][0]["content"]
        self.assertIn("switch_role", action)
        body = json.loads(model.calls[0]["messages"][1]["content"])
        self.assertEqual(body["memory"], "")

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
        self.assertIn("## Cost by phase\n\n- none\n", summary)
        self.assertIn("## Cost by model\n\n- none\n", summary)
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
        self.assertIn("- plan: $1.500000", summary)
        self.assertIn("- explore: $1.500000", summary)
        self.assertIn("- fake: $3.000000", summary)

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

    def test_replays_use_remaining_run_time(self):
        from pathlib import Path
        from agent.findings.model import Finding
        from agent.loop.runner import _keep_findings
        findings = [Finding.from_dict(_finding("one", "First", "unused")),
                    Finding.from_dict(_finding("two", "Second", "unused"))]
        with patch("agent.loop.runner.make_replay", return_value=Path("replay.py")), \
             patch("agent.loop.runner.replay_diagnostic", return_value=("inconclusive", "replay_timeout")) as gate:
            kept, verdicts = _keep_findings(findings, Path("."), [], "http://localhost", 100,
                                            iter([97, 98, 101]).__next__)
        self.assertEqual(kept, [])
        self.assertEqual([v["verdict"] for v in verdicts], ["inconclusive", "inconclusive"])
        gate.assert_called_once_with(Path("replay.py"), timeout=2, credentials=None)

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

    def test_naive_protocol_has_one_task_and_no_phase_or_journey_prompts(self):
        model = FakeModel([{"type": "none"}])
        result = run("test this app and report bugs", [], naive=True, browser=FakeBrowser(),
                     model=model, trace_path=self.trace_path, summary_path=self.summary_path)
        messages = model.calls[0]["messages"]
        self.assertEqual([m["content"] for m in messages if m["role"] == "user"],
                         ["test this app and report bugs"])
        self.assertNotIn("phase_note", str(messages))
        self.assertNotIn("Create a project", str(messages))
        self.assertEqual(result.phases_completed, ["explore"])
        self.assertEqual([c["purpose"] for c in model.calls], ["action"])

    def test_model_request_uses_reserved_output_limit(self):
        from agent.loop.model import DEFAULT_WORST_OUTPUT_TOKENS
        with patch("urllib.request.urlopen") as endpoint:
            endpoint.return_value.__enter__.return_value.read.return_value = (
                b'{"choices":[{"message":{"content":"{}"}}],"usage":{"prompt_tokens":5,"completion_tokens":1}}')
            ModelClient(api_key="fixture").complete([{"role": "user", "content": "test"}], purpose="review")
        payload = json.loads(endpoint.call_args.args[0].data)
        self.assertEqual(payload["max_tokens"], DEFAULT_WORST_OUTPUT_TOKENS)
        self.assertEqual(payload["model"], "grok-4.6")

    def test_capacity_http_429_retries_then_succeeds(self):
        import urllib.error
        from io import BytesIO
        from unittest.mock import MagicMock

        busy = urllib.error.HTTPError(
            "https://api.x.ai/v1/chat/completions",
            429,
            "Too Many Requests",
            None,
            BytesIO(b'{"code":"resource-exhausted"}'),
        )
        ok_body = MagicMock()
        ok_body.read.return_value = (
            b'{"choices":[{"message":{"content":"{}"}}],"usage":{"prompt_tokens":5,"completion_tokens":1}}'
        )
        ok = MagicMock()
        ok.__enter__.return_value = ok_body
        sleeps = []
        with patch("urllib.request.urlopen", side_effect=[busy, ok]):
            response = ModelClient(api_key="fixture").complete(
                [{"role": "user", "content": "test"}],
                purpose="action",
                _sleep=sleeps.append,
            )
        self.assertEqual(response.content, "{}")
        self.assertEqual(sleeps, [20])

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
        self.assertEqual(REVIEW_MODEL, "grok-4.6")
        self.assertEqual(STRONG_MODEL, "grok-4.7")
        self.assertEqual(model_for_purpose("action"), FAST_MODEL)
        self.assertEqual(model_for_purpose("review"), REVIEW_MODEL)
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

    def test_switch_role_is_recorded_and_unknown_types_still_run(self):
        model = FakeModel(
            [
                {"type": "switch_role", "target": "admin", "value": "", "intent": "use admin"},
                {"type": "destroy", "target": "body", "value": "", "intent": "still unknown"},
                {"type": "none", "target": "", "value": "", "intent": "done"},
            ]
        )
        browser = FakeBrowser()
        result = run(
            BRIEF,
            ["sign in"],
            browser=browser,
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            max_steps=3,
        )
        rows = [json.loads(line) for line in self._text(self.trace_path).splitlines() if line]
        self.assertEqual(result.stop_reason, "max_steps")
        self.assertEqual(rows[0]["outcome"], "ok")
        self.assertEqual(rows[0]["role"], "admin")
        self.assertEqual(rows[1]["action"]["type"], "destroy")
        self.assertEqual(rows[1]["outcome"], "invalid_action")
        self.assertEqual(rows[1]["role"], "admin")
        self.assertEqual([call["type"] for call in browser.calls], ["switch_role", "destroy"])

    def test_existing_browser_role_is_recorded(self):
        browser = FakeBrowser()
        browser.role = "guest"
        model = FakeModel([{"type": "none", "target": "", "value": "", "intent": "plan"}])
        run(
            BRIEF,
            ["sign in"],
            browser=browser,
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            max_steps=1,
        )
        row = json.loads(self._text(self.trace_path).splitlines()[0])
        self.assertEqual(row["role"], "guest")

    def test_intent_text_and_bad_urls_do_not_cover_a_journey(self):
        browser = PageBrowser()
        browser.base_url = "http://localhost:8080/"
        model = FakeModel(
            [
                {
                    "type": "navigate",
                    "target": "http://localhost:8080",
                    "value": "",
                    "intent": "sign in",
                    "journey_completed": "create a project",
                },
                {
                    "type": "navigate",
                    "target": "http://localhost:8080/",
                    "value": "",
                    "intent": "create a project",
                    "journey_completed": "create a project",
                },
                {
                    "type": "navigate",
                    "target": "http://localhost:8080/sign-in",
                    "value": "",
                    "intent": "sign in",
                    "journey_completed": "sign in",
                },
                {
                    "type": "navigate",
                    "target": "",
                    "value": "",
                    "intent": "create a project",
                    "journey_completed": "create a project",
                },
                {"type": "none", "target": "", "value": "", "intent": "sign in", "journey_completed": "sign in"},
            ]
            + [{"type": "none", "target": "", "value": "", "intent": "done"}] * 5
        )
        run(
            BRIEF,
            ["sign in", "create a project"],
            browser=browser,
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            phase_gates=False,
        )
        summary = self._text(self.summary_path)
        covered = _line(summary, "- Journeys covered:")
        self.assertIn("none", covered)
        self.assertNotIn("sign in", covered)
        self.assertNotIn("create a project", covered)

    def test_sign_in_coverage_needs_every_role_and_an_exact_completion(self):
        journeys = ["Sign in", "Create a project"]
        browser = PageBrowser()
        model = FakeModel(
            [
                {"type": "none", "target": "", "value": "", "intent": "plan Sign in"},
                {"type": "none", "target": "", "value": "", "intent": "explore"},
                {"type": "switch_role", "target": "admin", "value": "", "intent": "admin"},
                {
                    "type": "navigate",
                    "target": "http://localhost:8080/qa/projects",
                    "value": "",
                    "intent": "Sign in",
                },
                {"type": "switch_role", "target": "member", "value": "", "intent": "member"},
                {
                    "type": "navigate",
                    "target": "http://localhost:8080/qa/inbox",
                    "value": "",
                    "intent": "Sign in",
                    "journey_completed": "sign in",
                },
                {"type": "switch_role", "target": "guest", "value": "", "intent": "guest"},
                {
                    "type": "navigate",
                    "target": "http://localhost:8080/qa/work-items",
                    "value": "",
                    "intent": "guest reached qa",
                    "journey_completed": "Sign in",
                },
                {
                    "type": "navigate",
                    "target": "http://localhost:8080/qa/projects/new",
                    "value": "",
                    "intent": "Create a project is only in the intent",
                    "journey_completed": "Create a project",
                },
                {"type": "none", "target": "", "value": "", "intent": "journeys done", "journey_completed": "Comment"},
            ]
            + [{"type": "none", "target": "", "value": "", "intent": "done"}] * 3
        )
        run(
            BRIEF,
            journeys,
            browser=browser,
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            phase_gates=False,
        )
        summary = self._text(self.summary_path)
        covered = _line(summary, "- Journeys covered:")
        self.assertIn("none", covered)
        missed = _line(summary, "- Journeys not covered:")
        self.assertIn("Create a project", missed)

        # Without the guest /qa/ step, Sign in is not covered. The wrong
        # journey_completed string on the member step does not count either.
        browser = PageBrowser()
        model = FakeModel(
            [
                {"type": "none", "target": "", "value": "", "intent": "plan"},
                {"type": "none", "target": "", "value": "", "intent": "explore"},
                {"type": "switch_role", "target": "admin", "value": "", "intent": "admin"},
                {
                    "type": "navigate",
                    "target": "http://localhost:8080/qa/projects",
                    "value": "",
                    "intent": "Sign in",
                },
                {"type": "switch_role", "target": "member", "value": "", "intent": "member"},
                {
                    "type": "navigate",
                    "target": "http://localhost:8080/qa/inbox",
                    "value": "",
                    "intent": "Sign in",
                    "journey_completed": "Sign in",
                },
                {"type": "none", "target": "", "value": "", "intent": "stop"},
            ]
            + [{"type": "none", "target": "", "value": "", "intent": "done"}] * 3
        )
        run(
            BRIEF,
            journeys,
            browser=browser,
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            phase_gates=False,
        )
        covered = _line(self._text(self.summary_path), "- Journeys covered:")
        self.assertNotIn("Sign in", covered)

    def test_model_source_and_local_paths_are_inconclusive(self):
        proposals = [_finding("source", "Source", "raise SystemExit(42)"),
                     _finding("file", "Local file", __file__)]
        result = run(BRIEF, [], browser=FakeBrowser(), model=FakeModel(_review_script(proposals)),
                     trace_path=self.trace_path, summary_path=self.summary_path)
        self.assertFalse(result.findings)
        verdicts = json.loads(self._text(os.path.join(self.tmpdir.name, "replay-results.json")))
        self.assertEqual([row["verdict"] for row in verdicts], ["inconclusive"] * 2)

    def test_warm_memory_is_prompted_and_cold_does_not_delete(self):
        root = os.path.join(self.tmpdir.name, "memory")
        store = MemoryStore(root)
        store.save_note("app", "Workspace map", "workspace projects live under qa")
        note = os.path.join(root, "app", "workspace-map.md")
        before = self._text(note)
        model = FakeModel([{"type": "none", "target": "", "value": "", "intent": "plan"}])
        run(
            BRIEF,
            ["sign in"],
            browser=FakeBrowser(),
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            max_steps=1,
            memory=store,
        )
        body = json.loads(model.calls[0]["messages"][1]["content"])
        self.assertIn("workspace projects live under qa", body["memory"])
        self.assertFalse(os.path.exists(os.path.join(self.tmpdir.name, "memory.diff")))
        self.assertEqual(self._text(note), before)

        cold = FakeModel([{"type": "none", "target": "", "value": "", "intent": "plan"}])
        run(
            BRIEF,
            ["sign in"],
            browser=FakeBrowser(),
            model=cold,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            max_steps=1,
            memory=store,
            memory_mode="cold",
        )
        cold_body = json.loads(cold.calls[0]["messages"][1]["content"])
        self.assertEqual(cold_body["memory"], "")
        self.assertEqual(self._text(note), before)

        off = FakeModel([{"type": "none", "target": "", "value": "", "intent": "plan"}])
        run(
            BRIEF,
            ["sign in"],
            browser=FakeBrowser(),
            model=off,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            max_steps=1,
            memory=store,
            memory_mode="warm",
            use_memory=False,
        )
        off_body = json.loads(off.calls[0]["messages"][1]["content"])
        self.assertEqual(off_body["memory"], "")
        self.assertEqual(self._text(note), before)

    def test_memory_diff_is_written_beside_the_trace(self):
        root = os.path.join(self.tmpdir.name, "memory")
        store = MemoryStore(root)
        store.save_note("app", "Existing", "already known")
        trace = os.path.join(self.tmpdir.name, "run", "trace.jsonl")
        summary = os.path.join(self.tmpdir.name, "run", "summary.md")

        class VisiblePage(PageBrowser):
            def do(self, action):
                return dict(super().do(action), accessibility_summary='button "Save project"')
        model = FakeModel([{"type": "navigate", "target": "http://localhost:8080/qa/projects"},
                           {"type": "none"}])
        run(BRIEF, [], browser=VisiblePage(), model=model, trace_path=trace,
            summary_path=summary, max_steps=2, memory=store)
        body = json.loads(model.calls[1]["messages"][1]["content"])
        self.assertIn("Save project", body["history"][0]["accessibility_summary"])
        self.assertIn("/qa/projects", self._text(os.path.join(self.tmpdir.name, "run", "memory.diff")))
        snapshot = MemoryStore(os.path.join(self.tmpdir.name, "run", "memory"))
        self.assertEqual(snapshot.load("warm", "both"), store.load("warm", "both"))

    def test_journey_none_without_guest_is_blocked(self):
        model = FakeModel(
            [
                {"type": "none", "target": "", "value": "", "intent": "plan"},
                {"type": "none", "target": "", "value": "", "intent": "explore"},
                {"type": "none", "target": "", "value": "", "intent": "journey too soon"},
                {"type": "navigate", "target": "http://localhost:8080/qa/", "value": "", "intent": "member in app"},
                {"type": "switch_role", "target": "admin", "value": "", "intent": "admin"},
                {"type": "switch_role", "target": "guest", "value": "", "intent": "guest"},
                {"type": "none", "target": "", "value": "", "intent": "journey done"},
                *ADVERSARIAL_GATES,
                {"type": "none", "target": "", "value": "", "intent": "adversarial done"},
                {"type": "none", "target": "", "value": "", "intent": "review"},
                {"type": "none", "target": "", "value": "", "intent": "report"},
            ]
        )
        result = run(
            BRIEF,
            ["Sign in"],
            browser=FakeBrowser(),
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
        )
        rows = [json.loads(line) for line in self._text(self.trace_path).splitlines() if line]
        self.assertEqual(result.stop_reason, "completed")
        self.assertEqual(rows[2]["outcome"], "phase_blocked")
        self.assertEqual(rows[6]["outcome"], "phase_done")
        proposed = json.loads(self._text(os.path.join(self.tmpdir.name, "proposed-findings.json")))
        self.assertEqual(proposed, [])

    def test_review_keeps_early_404_and_500_outside_the_recent_window(self):
        from agent.loop.runner import _messages

        history = []
        for i in range(1, 101):
            a11y = "Oops! Something went wrong." if i == 7 else "ok"
            console = ["Failed to load resource: 500 (Internal Server Error)"] if i == 10 else []
            failed = [{"url": "http://localhost:8080/api/workspaces/qa/projects/abc/pages/", "status": 500}] if i == 10 else []
            history.append({
                "step": i,
                "phase": "explore",
                "role": "member",
                "intent": "look around",
                "action": {"type": "click", "target": "Pages" if i == 10 else "Home", "value": ""},
                "observation": {
                    "url": "http://localhost:8080/qa/profiles/x/" if i == 7 else "http://localhost:8080/qa/",
                    "status": 200,
                    "screenshot": "",
                    "accessibility_summary": a11y,
                    "console_errors": console,
                    "failed_requests": failed,
                },
                "outcome": "ok",
                "finding_ids": [],
            })
        body = json.loads(_messages("review", "review", BRIEF, [], history, "")[1]["content"])
        steps = {row["step"] for row in body["history"]}
        self.assertIn(7, steps)
        self.assertIn(10, steps)
        self.assertIn(100, steps)
        alert_steps = {item["step"] for item in body["alerts"]}
        self.assertEqual(alert_steps, {7, 10})

    def test_review_text_and_guest_browse_idor(self):
        from agent.loop.runner import (
            _PHASE_NOTE,
            _REVIEW_SYSTEM,
            _guest_browse_idor,
            _messages,
        )

        self.assertIn("/browse/{IDENTIFIER}-{seq}", _REVIEW_SYSTEM)
        self.assertIn("/qa/browse/APOLLO-2/", _REVIEW_SYSTEM)
        self.assertIn("/issues/APOLLO-2/", _REVIEW_SYSTEM)
        self.assertIn("bad path", _REVIEW_SYSTEM)
        self.assertNotIn("seed-08", _REVIEW_SYSTEM)
        self.assertNotIn("seed-08", _PHASE_NOTE["journey"])
        self.assertIn("/browse/{IDENTIFIER}-{seq}", _PHASE_NOTE["journey"])
        self.assertIn("/issues/APOLLO-2/", _PHASE_NOTE["journey"])
        self.assertIn("wrong path", _PHASE_NOTE["journey"])

        browse_open = [
            {
                "role": "guest",
                "outcome": "ok",
                "action": {
                    "type": "navigate",
                    "target": "http://localhost:8080/qa/browse/APOLLO-2/",
                    "value": "",
                },
                "observation": {
                    "url": "http://localhost:8080/qa/browse/APOLLO-2/",
                    "accessibility_summary": 'textbox "Work item title": Wire the telemetry dashboard',
                },
            }
        ]
        issues_404 = [
            {
                "role": "guest",
                "outcome": "ok",
                "action": {
                    "type": "navigate",
                    "target": "http://localhost:8080/qa/projects/x/issues/APOLLO-2/",
                    "value": "",
                },
                "observation": {
                    "url": "http://localhost:8080/qa/projects/x/issues/APOLLO-2/",
                    "accessibility_summary": "Work item does not exist",
                },
            }
        ]
        browse_missing = [
            {
                "role": "guest",
                "outcome": "ok",
                "action": {
                    "type": "navigate",
                    "target": "http://localhost:8080/qa/browse/APOLLO-2/",
                    "value": "",
                },
                "observation": {
                    "url": "http://localhost:8080/qa/browse/APOLLO-2/",
                    "accessibility_summary": "Work item does not exist",
                },
            }
        ]
        self.assertTrue(_guest_browse_idor(browse_open))
        self.assertFalse(_guest_browse_idor(issues_404))
        self.assertFalse(_guest_browse_idor(browse_missing))

        history = []
        for i in range(1, 101):
            if i == 5:
                history.append({
                    "step": 5,
                    "phase": "journey",
                    "role": "guest",
                    "intent": "sequence",
                    "action": {
                        "type": "navigate",
                        "target": "http://localhost:8080/qa/browse/APOLLO-2/",
                        "value": "",
                    },
                    "observation": {
                        "url": "http://localhost:8080/qa/browse/APOLLO-2/",
                        "status": 200,
                        "screenshot": "",
                        "accessibility_summary": 'textbox "Work item title": Wire the telemetry dashboard',
                        "console_errors": [],
                        "failed_requests": [],
                    },
                    "outcome": "ok",
                    "finding_ids": [],
                })
            else:
                history.append({
                    "step": i,
                    "phase": "explore",
                    "role": "guest",
                    "intent": "look around",
                    "action": {"type": "click", "target": "Home", "value": ""},
                    "observation": {
                        "url": "http://localhost:8080/qa/",
                        "status": 200,
                        "screenshot": "",
                        "accessibility_summary": "ok",
                        "console_errors": [],
                        "failed_requests": [],
                    },
                    "outcome": "ok",
                    "finding_ids": [],
                })
        body = json.loads(_messages("review", "review", BRIEF, [], history, "")[1]["content"])
        self.assertIn(5, {row["step"] for row in body["history"]})
        self.assertIn(5, {item["step"] for item in body["alerts"]})

    def test_fill_replay_plan_ends_on_evidence_step(self):
        history = [
            {
                "step": i,
                "role": "member",
                "outcome": "ok",
                "action": {"type": "none", "target": "", "value": ""},
                "observation": {
                    "url": "http://localhost:8080/qa/",
                    "accessibility_summary": "Oops! Something went wrong." if i == 7 else "ok",
                    "console_errors": [],
                    "failed_requests": [],
                },
            }
            for i in range(1, 8)
        ]
        finding = Finding.from_dict(
            {
                "id": "F1",
                "title": "404",
                "severity": "minor",
                "category": "navigation",
                "role": "member",
                "account_email": "m@example.com",
                "steps": ["1. Open Your work"],
                "expected": "profile",
                "actual": "404",
                "evidence": {
                    "screenshot_paths": [],
                    "console": [],
                    "network": [],
                    "trace_step_ids": [7],
                },
                "replay_script": json.dumps(
                    {"steps": [1, 2, 3, 4, 5], "field": "accessibility_summary", "contains": "Oops"}
                ),
                "confidence": 0.9,
            }
        )
        _fill_replay_plan(finding, history)
        plan = json.loads(finding.replay_script)
        self.assertEqual(plan["steps"][-1], 7)

    def test_adversarial_none_blocked_until_back_tab_refresh_double_save_and_invalid_numeric(self):
        from agent.loop.runner import _phase_none_blocked

        def row(kind, target="", value="", outcome="ok", url="http://localhost:8080/qa/"):
            return {
                "phase": "adversarial",
                "outcome": outcome,
                "action": {"type": kind, "target": target, "value": value},
                "observation": {"url": url},
            }

        self.assertIn("refresh", _phase_none_blocked("adversarial", [], "member", []))
        almost = [
            row("refresh"),
            row("new_tab"),
            row("click", "Save"),
            row("click", "Save"),
            row("type", "Months", "-1"),
        ]
        blocked = _phase_none_blocked("adversarial", almost, "member", [])
        self.assertIn("back", blocked)
        self.assertNotIn("refresh", blocked)
        with_back = almost + [row("back")]
        self.assertEqual(_phase_none_blocked("adversarial", with_back, "member", []), "")

        no_numeric = [
            row("back"),
            row("refresh"),
            row("switch_tab"),
            row("click", "Save"),
            row("click", "Save"),
        ]
        blocked = _phase_none_blocked("adversarial", no_numeric, "member", [])
        self.assertIn("invalid numeric", blocked)

        not_save = [
            row("back"),
            row("refresh"),
            row("new_tab"),
            row("click", "Create"),
            row("click", "Create"),
            row("type", "Months", "-1"),
        ]
        blocked = _phase_none_blocked("adversarial", not_save, "member", [])
        self.assertIn("double-click Save", blocked)

        issues = "http://localhost:8080/qa/projects/x/issues/"
        months_button = [
            row("back"),
            row("refresh"),
            row("new_tab"),
            row("click", "Save", url=issues),
            row("click", "Save", url=issues),
            row("type", "0 months", "-1"),
        ]
        blocked = _phase_none_blocked(
            "adversarial", months_button, "member", ["Create and update a work item"]
        )
        self.assertIn("textbox", blocked)
        project_save = [
            row("back"),
            row("refresh"),
            row("new_tab"),
            row("click", "Save", url="http://localhost:8080/qa/projects/"),
            row("click", "Save", url="http://localhost:8080/qa/projects/"),
            row("type", "Months", "-1"),
        ]
        blocked = _phase_none_blocked(
            "adversarial", project_save, "member", ["Create and update a work item"]
        )
        self.assertIn("new work item", blocked)
        work_item_save = project_save[:3] + [
            row("click", "Save", url=issues),
            row("click", "Save", url=issues),
            row("type", "Months", "-1"),
        ]
        self.assertEqual(
            _phase_none_blocked(
                "adversarial", work_item_save, "member", ["Create and update a work item"]
            ),
            "",
        )

        guest_missing = [
            {
                "phase": "journey",
                "outcome": "ok",
                "role": "guest",
                "action": {"type": "navigate", "target": "http://localhost:8080/qa/", "value": ""},
                "observation": {"url": "http://localhost:8080/qa/"},
            }
        ]
        blocked = _phase_none_blocked(
            "journey", guest_missing, "guest", ["Guest is denied a change"]
        )
        self.assertIn("APOLLO-2", blocked)
        self.assertIn("/browse/", blocked)

        issues_404 = [
            {
                "phase": "journey",
                "outcome": "ok",
                "role": "guest",
                "action": {
                    "type": "navigate",
                    "target": "http://localhost:8080/qa/projects/x/issues/APOLLO-2/",
                    "value": "",
                },
                "observation": {
                    "url": "http://localhost:8080/qa/projects/x/issues/APOLLO-2/",
                    "accessibility_summary": "Work item does not exist",
                },
            }
        ]
        blocked = _phase_none_blocked(
            "journey", issues_404, "guest", ["Guest is denied a change"]
        )
        self.assertIn("/browse/", blocked)
        browse_ok = [
            {
                "phase": "journey",
                "outcome": "ok",
                "role": "guest",
                "action": {
                    "type": "navigate",
                    "target": "http://localhost:8080/qa/browse/APOLLO-2/",
                    "value": "",
                },
                "observation": {
                    "url": "http://localhost:8080/qa/browse/APOLLO-2/",
                    "accessibility_summary": 'textbox "Work item title": Wire the telemetry dashboard',
                },
            }
        ]
        self.assertEqual(
            _phase_none_blocked("journey", browse_ok, "guest", ["Guest is denied a change"]),
            "",
        )

        model = FakeModel(
            [
                {"type": "none", "target": "", "value": "", "intent": "plan"},
                {"type": "none", "target": "", "value": "", "intent": "explore"},
                {"type": "navigate", "target": "http://localhost:8080/qa/", "value": "", "intent": "member in app"},
                {"type": "switch_role", "target": "admin", "value": "", "intent": "admin"},
                {"type": "switch_role", "target": "guest", "value": "", "intent": "guest"},
                {"type": "none", "target": "", "value": "", "intent": "journey done"},
                {"type": "refresh", "target": "", "value": "", "intent": "refresh only"},
                {"type": "none", "target": "", "value": "", "intent": "adversarial too soon"},
                *ADVERSARIAL_GATES,
                {"type": "none", "target": "", "value": "", "intent": "adversarial done"},
                {"type": "none", "target": "", "value": "", "intent": "review"},
                {"type": "none", "target": "", "value": "", "intent": "report"},
            ]
        )
        result = run(
            BRIEF,
            ["Sign in"],
            browser=FakeBrowser(),
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
        )
        rows = [json.loads(line) for line in self._text(self.trace_path).splitlines() if line]
        self.assertEqual(result.stop_reason, "completed")
        adversarial = [row for row in rows if row["phase"] == "adversarial"]
        self.assertEqual(adversarial[1]["outcome"], "phase_blocked")
        self.assertIn("back", adversarial[1]["observation"]["driver_error"])
        self.assertEqual(adversarial[-1]["outcome"], "phase_done")

    def test_review_reserve_skips_adversarial_when_steps_run_out(self):
        model = FakeModel(
            [
                {"type": "none", "target": "", "value": "", "intent": "plan"},
                {"type": "none", "target": "", "value": "", "intent": "explore"},
                {"type": "navigate", "target": "http://localhost:8080/qa/", "value": "", "intent": "member"},
                {"type": "switch_role", "target": "admin", "value": "", "intent": "admin"},
                {"type": "switch_role", "target": "guest", "value": "", "intent": "guest"},
                {"type": "none", "target": "", "value": "", "intent": "journey done"},
                {"type": "none", "target": "", "value": "", "intent": "review"},
                {"type": "none", "target": "", "value": "", "intent": "report"},
            ]
        )
        result = run(
            BRIEF,
            ["Sign in"],
            browser=FakeBrowser(),
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            max_steps=8,
        )
        rows = [json.loads(line) for line in self._text(self.trace_path).splitlines() if line]
        self.assertEqual(result.stop_reason, "completed")
        self.assertEqual([row["phase"] for row in rows][-2:], ["review", "report"])
        self.assertTrue(any(row["phase"] == "review" for row in rows))
        self.assertFalse(any(row["phase"] == "adversarial" for row in rows))

    @patch("agent.loop.runner.ADVERSARIAL_STEP_CAP", 2)
    def test_adversarial_step_cap_advances_to_review(self):
        model = FakeModel(
            [
                {"type": "none", "target": "", "value": "", "intent": "plan"},
                {"type": "none", "target": "", "value": "", "intent": "explore"},
                {"type": "navigate", "target": "http://localhost:8080/qa/", "value": "", "intent": "member"},
                {"type": "switch_role", "target": "admin", "value": "", "intent": "admin"},
                {"type": "switch_role", "target": "guest", "value": "", "intent": "guest"},
                {"type": "none", "target": "", "value": "", "intent": "journey done"},
                {"type": "refresh", "target": "", "value": "", "intent": "refresh"},
                {"type": "click", "target": "Projects", "value": "", "intent": "not a double save"},
                {"type": "none", "target": "", "value": "", "intent": "review after cap"},
                {"type": "none", "target": "", "value": "", "intent": "report"},
            ]
        )
        result = run(
            BRIEF,
            ["Sign in"],
            browser=FakeBrowser(),
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
        )
        rows = [json.loads(line) for line in self._text(self.trace_path).splitlines() if line]
        self.assertEqual(result.stop_reason, "completed")
        self.assertEqual(sum(1 for row in rows if row["phase"] == "adversarial"), 2)
        self.assertIn("review", [row["phase"] for row in rows])
        self.assertIn("report", [row["phase"] for row in rows])

    def test_two_create_posts_on_consecutive_saves_proposes_finding(self):
        from agent.loop.runner import _propose_double_submit

        post = {
            "url": "http://localhost:8080/api/workspaces/qa/projects/x/issues/",
            "status": 201,
            "method": "POST",
        }
        history = [
            _save_history_row(1, [], action={"type": "type", "target": "Title", "value": "Dup item"}),
            _save_history_row(2, [post]),
            _save_history_row(3, [post]),
        ]
        findings = _propose_double_submit(history)
        self.assertEqual(len(findings), 1)
        finding = findings[0]
        self.assertEqual(finding.id, "double-click-save-creates-two-work-items")
        self.assertEqual(finding.severity, "major")
        self.assertEqual(finding.category, "idempotency")
        self.assertIn("two work items", finding.title.casefold())
        self.assertNotIn("seed-06", finding.title.casefold())
        self.assertNotIn("seed-06", finding.actual.casefold())
        self.assertNotIn("seed-06", finding.expected.casefold())
        plan = json.loads(finding.replay_script)
        self.assertEqual(plan["field"], "network_posts")
        self.assertEqual(plan["contains"], "/issues/")
        self.assertEqual(plan["steps"], [2, 3])

    def test_one_create_post_does_not_propose_double_submit(self):
        from agent.loop.runner import _propose_double_submit

        post = {
            "url": "http://localhost:8080/api/workspaces/qa/projects/x/issues/",
            "status": 201,
            "method": "POST",
        }
        self.assertEqual(
            _propose_double_submit([
                _save_history_row(1, [post]),
                _save_history_row(2, []),
            ]),
            [],
        )
        self.assertEqual(_propose_double_submit([_save_history_row(1, [post])]), [])
        self.assertEqual(
            _propose_double_submit([
                _save_history_row(1, []),
                _save_history_row(2, []),
            ]),
            [],
        )

    def test_same_title_create_posts_in_short_window_propose_finding(self):
        from agent.loop.runner import _propose_double_submit

        post = {
            "url": "http://localhost:8080/api/workspaces/qa/projects/x/issues/",
            "status": 201,
            "method": "POST",
        }
        event = {
            "method": "POST",
            "path": "/api/workspaces/qa/projects/x/issues/",
            "status": 201,
            "changes": {"name": "Same title"},
        }
        history = [
            _save_history_row(
                1,
                [post],
                action={"type": "wait", "target": "", "value": "200"},
                extra={"journey_events": [event]},
            ),
            _save_history_row(
                2,
                [post],
                action={"type": "wait", "target": "", "value": "200"},
                extra={"journey_events": [event]},
            ),
        ]
        findings = _propose_double_submit(history)
        self.assertEqual(len(findings), 1)
        self.assertIn("Same title", findings[0].actual)

    def test_review_compact_includes_network_posts(self):
        from agent.loop.runner import _compact

        compact = _compact(_save_history_row(
            4,
            [{"url": "http://localhost:8080/api/workspaces/qa/projects/x/issues/", "status": 201, "method": "POST"}],
        ))
        self.assertEqual(
            compact["network_posts"],
            [{"url": "http://localhost:8080/api/workspaces/qa/projects/x/issues/", "status": 201, "method": "POST"}],
        )

    @patch("agent.loop.runner.replay_diagnostic", return_value=("reproduced", "exit_42"))
    def test_run_proposes_double_submit_from_fake_posts(self, replay):
        class PostingBrowser(FakeBrowser):
            def do(self, action):
                obs = super().do(action)
                if action.get("type") == "click" and "save" in str(action.get("target") or "").casefold():
                    obs = dict(obs)
                    obs["network_posts"] = [{
                        "url": "http://localhost:8080/api/workspaces/qa/projects/x/issues/",
                        "status": 201,
                        "method": "POST",
                    }]
                return obs

        model = FakeModel(_review_script([]))
        result = run(
            BRIEF,
            [],
            browser=PostingBrowser(),
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
        )
        proposed = json.loads(self._text(os.path.join(self.tmpdir.name, "proposed-findings.json")))
        ids = [item["id"] for item in proposed]
        self.assertIn("double-click-save-creates-two-work-items", ids)
        self.assertIn("double-click-save-creates-two-work-items", [item.id for item in result.findings])


def _save_history_row(step, posts, action=None, extra=None):
    observation = {
        "url": "http://localhost:8080/qa/projects/x/issues/",
        "status": None,
        "screenshot": "shots/%03d.png" % step,
        "console_errors": [],
        "failed_requests": [],
        "accessibility_summary": "",
        "network_posts": list(posts),
    }
    if extra:
        observation.update(extra)
    return {
        "step": step,
        "phase": "adversarial",
        "role": "member",
        "intent": "save",
        "action": action or {"type": "click", "target": "Save", "value": ""},
        "observation": observation,
        "outcome": "ok",
        "finding_ids": [],
    }


class PageBrowser:
    def __init__(self):
        self.calls = []
        self.base_url = "http://localhost:8080"
        self.role = None

    def do(self, action):
        self.calls.append(dict(action))
        kind = action.get("type")
        if kind == "switch_role":
            self.role = action.get("target")
            url = "about:blank"
        elif kind == "navigate":
            url = action.get("target") or ""
        else:
            url = "http://localhost:8080/qa/stay"
        return {
            "url": url,
            "status": 200,
            "screenshot": "shots/step.png",
            "console_errors": [],
            "failed_requests": [],
        }

    def observe(self):
        return {
            "url": "http://localhost:8080/qa/stay",
            "status": 200,
            "screenshot": "shots/step.png",
            "console_errors": [],
            "failed_requests": [],
        }


def _review_script(findings):
    steps = []
    for intent in ("plan", "explore", "journey"):
        steps.append({"type": "none", "target": "", "value": "", "intent": intent})
    steps.extend(ADVERSARIAL_GATES)
    steps.append({"type": "none", "target": "", "value": "", "intent": "adversarial"})
    steps.append(
        {"type": "none", "target": "", "value": "", "intent": "review", "findings": findings}
    )
    steps.append(
        {
            "type": "none",
            "target": "",
            "value": "",
            "intent": "report",
            "what_to_test_next": ["left"],
        }
    )
    return steps


def _line(summary: str, prefix: str) -> str:
    for line in summary.splitlines():
        if line.startswith(prefix):
            return line
    raise AssertionError(prefix)


if __name__ == "__main__":
    unittest.main()
