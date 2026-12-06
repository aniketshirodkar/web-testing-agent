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
    {"type": "double_click", "target": "Save", "value": "", "intent": "double submit"},
    {"type": "type", "target": "Quantity", "value": "-1", "intent": "invalid numeric"},
    {"type": "switch_role", "target": "member", "value": "", "intent": "stronger role"},
    {"type": "navigate", "target": "http://localhost:8080/qa/items/1", "value": "", "intent": "open a record"},
    {"type": "switch_role", "target": "guest", "value": "", "intent": "weaker role"},
    {"type": "navigate", "target": "http://localhost:8080/qa/items/2", "value": "", "intent": "change the id"},
    {"type": "select", "target": "State", "value": "Done", "intent": "change state"},
    {"type": "click", "target": "Cycles", "value": "", "intent": "reopen the grouping"},
    {"type": "click", "target": "Invite members", "value": "", "intent": "privilege"},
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
        {"type": "select", "target": "State", "value": "Done", "intent": "change state"},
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
        explore_gate = patch("agent.loop.runner.EXPLORE_MIN_PAGES", 0)
        explore_gate.start()
        self.addCleanup(explore_gate.stop)
        journey_gate = patch("agent.loop.runner.JOURNEY_COVERAGE_GATE", False)
        journey_gate.start()
        self.addCleanup(journey_gate.stop)
        naive_steps = patch("agent.loop.runner.NAIVE_MIN_STEPS", 0)
        naive_steps.start()
        self.addCleanup(naive_steps.stop)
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
        self.assertEqual(len(lines), 24)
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

    def test_prompts_name_no_target_specific_surface(self):
        from agent.loop.runner import _ACTION_SYSTEM, _PHASE_NOTE, _REPORT_SYSTEM, _REVIEW_SYSTEM

        prompts = " ".join([_ACTION_SYSTEM, _REVIEW_SYSTEM, _REPORT_SYSTEM, *_PHASE_NOTE.values()])
        for word in ("Apollo", "APOLLO", "Cycle 1", "months", "work item", "/browse/", "/qa/", "seed"):
            self.assertNotIn(word, prompts)

    def test_review_pins_an_early_error_status_outside_the_recent_window(self):
        from agent.loop.runner import _messages

        history = []
        for i in range(1, 101):
            history.append({
                "step": i,
                "phase": "adversarial" if i == 5 else "explore",
                "role": "guest",
                "intent": "look around",
                "action": {"type": "navigate" if i == 5 else "click",
                           "target": "http://localhost:8080/r/2" if i == 5 else "Home", "value": ""},
                "observation": {
                    "url": "http://localhost:8080/r/2" if i == 5 else "http://localhost:8080/",
                    "status": 403 if i == 5 else 200,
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
        self.assertEqual({item["step"] for item in body["alerts"]}, {5})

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

    def test_adversarial_none_blocked_until_each_real_user_behaviour(self):
        from agent.loop.runner import _phase_none_blocked

        def row(kind, target="", value="", outcome="ok", url="http://localhost:8080/", role="member"):
            return {
                "phase": "adversarial",
                "outcome": outcome,
                "role": role,
                "action": {"type": kind, "target": target, "value": value},
                "observation": {"url": url},
            }

        self.assertIn("refresh", _phase_none_blocked("adversarial", [], "member", []))
        complete = [
            row("select", "State", "Done", url="http://localhost:8080/orders"),
            row("refresh", url="http://localhost:8080/orders"),
            row("new_tab"),
            row("back"),
            row("double_click", "Submit"),
            row("type", "Quantity", "-1"),
            row("navigate", "http://localhost:8080/orders/41", url="http://localhost:8080/orders/41"),
            row("navigate", "http://localhost:8080/orders/42", url="http://localhost:8080/orders/42",
                role="guest"),
            row("click", "Invite members", role="guest"),
        ]
        self.assertEqual(_phase_none_blocked("adversarial", complete, "member", []), "")
        for index, expected in (
            (1, "refresh"),
            (2, "new_tab"),
            (3, "back"),
            (4, "double_click"),
            (5, "invalid value"),
            (7, "id changed"),
            (0, "state or status"),
            (8, "Invite"),
        ):
            partial = complete[:index] + complete[index + 1:]
            self.assertIn(expected, _phase_none_blocked("adversarial", partial, "member", []))

        two_clicks = complete[:4] + [row("click", "Submit"), row("click", "Submit")] + complete[5:]
        self.assertIn("double_click", _phase_none_blocked("adversarial", two_clicks, "member", []))
        into_button = complete[:5] + [row("type", 'button "0 items"', "-1")] + complete[6:]
        self.assertIn("invalid value", _phase_none_blocked("adversarial", into_button, "member", []))
        for value in ("", "x" * 300, "<b>bold</b>"):
            varied = complete[:5] + [row("type", "Name", value)] + complete[5:]
            self.assertEqual(_phase_none_blocked("adversarial", varied, "member", []), "")
        title = complete[:5] + [row("type", "Title", "-1")] + complete[6:]
        self.assertIn("negative number", _phase_none_blocked("adversarial", title, "member", []))
        other_page = complete[:6] + [
            row("navigate", "http://localhost:8080/orders/41", url="http://localhost:8080/orders/41"),
            row("navigate", "http://localhost:8080/settings", url="http://localhost:8080/settings",
                role="guest"),
        ] + complete[8:]
        self.assertIn("id changed", _phase_none_blocked("adversarial", other_page, "member", []))
        distant = complete[:6] + [
            row("navigate", "http://localhost:8080/orders/4", url="http://localhost:8080/orders/4"),
            row("navigate", "http://localhost:8080/orders/99", url="http://localhost:8080/orders/99",
                role="guest"),
        ] + complete[8:]
        self.assertIn("id changed", _phase_none_blocked("adversarial", distant, "member", []))
        same_role = complete[:6] + [
            row("navigate", "http://localhost:8080/orders/41", url="http://localhost:8080/orders/41"),
            row("navigate", "http://localhost:8080/orders/42", url="http://localhost:8080/orders/42"),
        ] + complete[8:]
        self.assertIn("id changed", _phase_none_blocked("adversarial", same_role, "member", []))

        member_only = [
            {
                "phase": "journey",
                "outcome": "ok",
                "role": "member",
                "action": {"type": "navigate", "target": "http://localhost:8080/", "value": ""},
                "observation": {"url": "http://localhost:8080/"},
            }
        ]
        blocked = _phase_none_blocked("journey", member_only, "member", ["Sign in"])
        self.assertIn("admin", blocked)
        self.assertIn("guest", blocked)
        self.assertEqual(
            _phase_none_blocked("journey", member_only, "member", ["Sign in"], ("member",)), ""
        )
        signed_in = [
            {
                "phase": "journey",
                "outcome": "ok",
                "role": name,
                "action": {"type": "navigate", "target": "http://localhost:8080/qa/", "value": ""},
                "observation": {"url": "http://localhost:8080/qa/"},
            }
            for name in ("admin", "member", "guest")
        ]
        journeys = ["Sign in", "Create a project", "Guest is denied a change"]
        with patch("agent.loop.runner.JOURNEY_COVERAGE_GATE", True):
            blocked = _phase_none_blocked(
                "journey", signed_in, "guest", journeys, covered=["Sign in"]
            )
            self.assertIn("Create a project", blocked)
            self.assertNotIn("denied", blocked.casefold())
            self.assertEqual(
                _phase_none_blocked(
                    "journey",
                    signed_in,
                    "guest",
                    journeys,
                    covered=["Sign in", "Create a project"],
                ),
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

    @patch("agent.loop.runner.ADVERSARIAL_STEP_CAP", 2)
    def test_resume_gets_a_fresh_adversarial_budget(self):
        preloaded = []
        for i in range(1, 6):
            preloaded.append({
                "run_id": "old",
                "step": i,
                "ts": f"2026-01-01T00:00:0{i}+00:00",
                "phase": "adversarial",
                "intent": "prior",
                "role": "guest",
                "action": {"type": "refresh", "target": "", "value": ""},
                "observation": {
                    "url": "http://localhost:8080/",
                    "status": 200,
                    "screenshot": "",
                    "console_errors": [],
                    "failed_requests": [],
                },
                "model_call": {
                    "model": "fake",
                    "input_tokens": 1,
                    "cached_input_tokens": 0,
                    "output_tokens": 1,
                    "cost_usd": 0.0,
                    "latency_ms": 1,
                },
                "budget_remaining_usd": 4.0,
                "outcome": "ok",
                "finding_ids": [],
            })
        model = FakeModel(
            [
                {"type": "refresh", "target": "", "value": "", "intent": "new slice"},
                {"type": "back", "target": "", "value": "", "intent": "new slice"},
                {"type": "none", "target": "", "value": "", "intent": "review", "findings": []},
            ]
        )
        result = run(
            BRIEF,
            [],
            browser=FakeBrowser(),
            model=model,
            trace_path=self.trace_path,
            summary_path=self.summary_path,
            phases=("adversarial", "review"),
            history=preloaded,
            phase_gates=False,
        )
        rows = [json.loads(line) for line in self._text(self.trace_path).splitlines() if line]
        self.assertEqual(result.stop_reason, "completed")
        self.assertEqual(sum(1 for row in rows if row["phase"] == "adversarial"), 7)
        self.assertEqual(sum(1 for row in rows if row["phase"] == "adversarial" and row["step"] > 5), 2)
        self.assertIn("review", [row["phase"] for row in rows])

    def test_double_click_with_two_posts_to_one_path_proposes_finding(self):
        from agent.loop.runner import _propose_double_submit

        post = {"url": "http://localhost:8080/api/orders/", "status": 201, "method": "POST"}
        other = {"url": "http://localhost:8080/api/audit/", "status": 201, "method": "POST"}
        history = [
            _save_history_row(1, [], action={"type": "type", "target": "Title", "value": "Dup item"}),
            _save_history_row(2, [post, other, post], action={"type": "double_click", "target": "Save order", "value": ""}),
        ]
        findings = _propose_double_submit(history)
        self.assertEqual(len(findings), 1)
        finding = findings[0]
        self.assertEqual(finding.id, "double-submit-save-order")
        self.assertEqual(finding.category, "idempotency")
        self.assertIn("2 create requests", finding.title)
        self.assertIn("/api/orders/", finding.actual)
        plan = json.loads(finding.replay_script)
        self.assertEqual(plan, {"steps": [2], "field": "network_posts", "contains": "/api/orders/", "min_count": 2})

    def test_phases_runs_only_the_selected_phases_in_contract_order(self):
        model = FakeModel([
            {"type": "refresh", "target": "", "value": "", "intent": "adversarial refresh"},
            {"type": "none", "target": "", "value": "", "intent": "too soon"},
            *ADVERSARIAL_GATES,
            {"type": "none", "target": "", "value": "", "intent": "adversarial done"},
            {"type": "none", "target": "", "value": "", "intent": "review", "findings": []},
        ])
        result = run(BRIEF, [], browser=FakeBrowser(), model=model, trace_path=self.trace_path,
                     summary_path=self.summary_path, phases=("review", "adversarial"))
        rows = [json.loads(line) for line in self._text(self.trace_path).splitlines() if line]
        self.assertEqual(result.phases_completed, ["adversarial", "review"])
        self.assertEqual({row["phase"] for row in rows}, {"adversarial", "review"})
        with self.assertRaises(ValueError):
            run(BRIEF, [], browser=FakeBrowser(), model=FakeModel([]), trace_path=self.trace_path,
                summary_path=self.summary_path, phases=("triage",))

    def test_explore_none_blocked_until_enough_distinct_pages(self):
        from agent.loop import runner

        def row(path, step):
            return {"phase": "explore", "outcome": "ok", "step": step,
                    "action": {"type": "click", "target": "Nav", "value": ""},
                    "observation": {"url": "http://localhost:8080" + path}}

        with patch("agent.loop.runner.EXPLORE_MIN_PAGES", 3):
            two = [row("/a", 1), row("/a/", 2), row("/b", 3)]
            self.assertIn("distinct pages", runner._phase_none_blocked("explore", two, "member", []))
            three = two + [row("/c", 4)]
            self.assertEqual(runner._phase_none_blocked("explore", three, "member", []), "")
            stuck = [row("/a", n) for n in range(1, runner.EXPLORE_GATE_STEPS + 1)]
            self.assertEqual(runner._phase_none_blocked("explore", stuck, "member", []), "")

    def test_required_unlabeled_field_is_proposed_once(self):
        from agent.loop.runner import _propose_unlabeled_required

        control = 'input[type=text] required placeholder="Name"'
        rows = [
            _save_history_row(1, [], action={"type": "type", "target": "Email", "value": "m@example.com"}),
            _save_history_row(2, [], action={"type": "click", "target": "New", "value": ""},
                              extra={"unlabeled_controls": [control, 'input[type=text] placeholder="Search"']}),
            _save_history_row(3, [], extra={"unlabeled_controls": [control]}),
        ]
        findings = _propose_unlabeled_required(rows)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].category, "accessibility")
        self.assertEqual(findings[0].account_email, "m@example.com")
        self.assertEqual(json.loads(findings[0].replay_script),
                         {"steps": [2], "field": "unlabeled_controls", "contains": control})

    def test_slow_security_and_layout_are_proposed_from_observations(self):
        from agent.loop.runner import (
            SLOW_PAGE_MS,
            _propose_layout_issues,
            _propose_security_gaps,
            _propose_slow_pages,
        )

        slow = _save_history_row(1, [], extra={"duration_ms": SLOW_PAGE_MS + 400})
        again = _save_history_row(2, [], extra={"duration_ms": SLOW_PAGE_MS + 800})
        fast = _save_history_row(3, [], extra={"duration_ms": 200})
        findings = _propose_slow_pages([slow, again, fast])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].category, "performance")
        plan = json.loads(findings[0].replay_script)
        self.assertEqual(plan["field"], "duration_ms")
        self.assertEqual(plan["min_ms"], SLOW_PAGE_MS)

        gaps = _propose_security_gaps([
            _save_history_row(4, [], extra={"security_gaps": ["content-security-policy", "x-frame-options"]}),
        ])
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0].category, "security")
        self.assertIn("content-security-policy", json.loads(gaps[0].replay_script)["contains"])

        layout = _propose_layout_issues([
            _save_history_row(5, [], extra={"layout_issues": ["empty document title"]}),
        ])
        self.assertEqual(len(layout), 1)
        self.assertEqual(layout[0].category, "ui")
        self.assertEqual(json.loads(layout[0].replay_script)["field"], "layout_issues")

    def test_naive_none_is_blocked_until_the_shared_budget_is_used(self):
        model = FakeModel([{"type": "none"}, {"type": "none"}, {"type": "none"}])
        with patch("agent.loop.runner.NAIVE_MIN_STEPS", 2):
            result = run(
                "test this app and report bugs",
                [],
                naive=True,
                browser=FakeBrowser(),
                model=model,
                trace_path=self.trace_path,
                summary_path=self.summary_path,
            )
        rows = [json.loads(line) for line in self._text(self.trace_path).splitlines() if line]
        self.assertEqual([row["outcome"] for row in rows], ["phase_blocked", "phase_blocked", "phase_done"])
        self.assertIn("Keep testing", rows[0]["observation"]["driver_error"])
        self.assertEqual(result.phases_completed, ["explore"])

    @patch("agent.loop.runner.replay_diagnostic", return_value=("reproduced", "exit_42"))
    def test_automatic_proposal_yields_to_a_review_finding_on_the_same_step(self, replay):
        class PostingBrowser(FakeBrowser):
            def do(self, action):
                obs = super().do(action)
                if action.get("type") == "double_click":
                    post = {"url": "http://localhost:8080/api/orders/", "status": 201, "method": "POST"}
                    obs = dict(obs, network_posts=[post, dict(post)])
                return obs

        script = _review_script([])
        double_step = 4 + next(i for i, item in enumerate(ADVERSARIAL_GATES) if item["type"] == "double_click")
        review = _finding("dup-rows", "Two rows from one save",
                          json.dumps({"steps": [double_step], "field": "network_posts", "contains": "/api/orders/"}),
                          category="data integrity")
        review["evidence"]["trace_step_ids"] = [double_step]
        script[-2]["findings"] = [review]
        run(BRIEF, [], browser=PostingBrowser(), model=FakeModel(script),
            trace_path=self.trace_path, summary_path=self.summary_path)
        proposed = json.loads(self._text(os.path.join(self.tmpdir.name, "proposed-findings.json")))
        self.assertEqual([item["id"] for item in proposed], ["dup-rows"])

    def test_double_submit_needs_one_double_click_gesture_with_duplicate_posts(self):
        from agent.loop.runner import _propose_double_submit

        post = {"url": "http://localhost:8080/api/orders/", "status": 201, "method": "POST"}
        double = {"type": "double_click", "target": "Save", "value": ""}
        self.assertEqual(_propose_double_submit([_save_history_row(1, [post], action=double)]), [])
        self.assertEqual(_propose_double_submit([_save_history_row(1, [post]), _save_history_row(2, [post])]), [])
        self.assertEqual(_propose_double_submit([_save_history_row(1, [post, post])]), [])
        put = dict(post, method="PUT")
        self.assertEqual(_propose_double_submit([_save_history_row(1, [put, put], action=double)]), [])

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
                if action.get("type") == "double_click":
                    post = {"url": "http://localhost:8080/api/orders/", "status": 201, "method": "POST"}
                    obs = dict(obs, network_posts=[post, dict(post)])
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
        self.assertIn("double-submit-save", [item["id"] for item in proposed])
        self.assertIn("double-submit-save", [item.id for item in result.findings])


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
