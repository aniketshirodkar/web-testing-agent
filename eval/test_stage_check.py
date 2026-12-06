"""Instant phase-gate report from a seeded trace. No browser, no network."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agent.loop.runner import load_action_history, phase_report, run
from agent.loop.model import ModelRefusal, ModelResponse
from eval.stage_check import check, render


def _row(step, phase, action, *, role="member", outcome="ok", url="http://localhost:8080/qa/", **obs):
    observation = {
        "url": url,
        "status": 200,
        "screenshot": "",
        "console_errors": [],
        "failed_requests": [],
        "accessibility_summary": "",
    }
    observation.update(obs)
    return {
        "run_id": "r",
        "step": step,
        "ts": "2026-12-06T12:00:00Z",
        "phase": phase,
        "intent": "",
        "role": role,
        "action": action,
        "observation": observation,
        "model_call": {
            "model": "fake",
            "input_tokens": 1,
            "cached_input_tokens": 0,
            "output_tokens": 1,
            "cost_usd": 0.0,
            "latency_ms": 1,
        },
        "budget_remaining_usd": 1.0,
        "outcome": outcome,
        "finding_ids": [],
    }


class FakeBrowser:
    def __init__(self):
        self.role = "member"
        self.base_url = "http://localhost:8080"
        self.calls = []

    def do(self, action):
        self.calls.append(dict(action))
        if action.get("type") == "switch_role":
            self.role = action.get("target")
        return {
            "url": "http://localhost:8080/qa/",
            "status": 200,
            "screenshot": "shots/step.png",
            "console_errors": [],
            "failed_requests": [],
        }


class ScriptModel:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def complete(self, messages, *, purpose, timeout=120):
        self.calls.append({"purpose": purpose, "messages": messages})
        if not self.script:
            raise RuntimeError("script exhausted")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return ModelResponse(
            content=json.dumps(item),
            model="fake",
            input_tokens=1,
            cached_input_tokens=0,
            output_tokens=1,
            cost_usd=0.0,
            latency_ms=1,
        )


class StageCheckTests(unittest.TestCase):
    def test_report_marks_adversarial_open_until_the_new_behaviours(self):
        history = [
            _row(1, "explore", {"type": "navigate", "target": "http://localhost:8080/qa/", "value": ""}),
            _row(2, "explore", {"type": "click", "target": "Projects", "value": ""},
                 url="http://localhost:8080/qa/projects/",
                 accessibility_summary='link "Settings" /url: /qa/settings/'),
            _row(3, "journey", {"type": "navigate", "target": "http://localhost:8080/qa/", "value": ""}, role="admin"),
            _row(4, "journey", {"type": "navigate", "target": "http://localhost:8080/qa/", "value": ""}, role="guest"),
        ]
        report = phase_report(history, journeys=["Sign in", "Guest is denied a change"], origin="http://localhost:8080")
        self.assertFalse(report["gates"]["explore"]["ready"])
        self.assertIn("Sign in", report["gates"]["journey"]["missing"])
        self.assertFalse(report["gates"]["adversarial"]["ready"])
        self.assertIn("negative number", report["gates"]["adversarial"]["missing"])
        self.assertEqual(report["unopened"], ["/qa/settings"])

    def test_cli_reads_a_seeded_run_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            history = [
                _row(1, "explore", {"type": "click", "target": "Home", "value": ""}),
                _row(2, "review", {"type": "none", "target": "", "value": ""}),
            ]
            (run_dir / "trace.jsonl").write_text("".join(json.dumps(row) + "\n" for row in history))
            (run_dir / "run.json").write_text(json.dumps({
                "run_id": "seeded",
                "journeys_defined": ["Sign in"],
                "cost": 0.5,
                "stop_reason": "completed",
            }))
            report = check(run_dir)
            self.assertEqual(report["run_id"], "seeded")
            self.assertEqual(report["steps"], 1)
            self.assertFalse(report["gates"]["adversarial"]["ready"])
            text = render(report)
            self.assertIn("adversarial", text)
            self.assertIn("open", text)

    def test_resume_continues_from_saved_history_and_stays_after_a_refusal(self):
        history = [
            _row(1, "explore", {"type": "navigate", "target": "http://localhost:8080/qa/", "value": ""}),
            _row(2, "journey", {"type": "navigate", "target": "http://localhost:8080/qa/", "value": ""}, role="guest"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            trace = str(Path(tmp) / "trace.jsonl")
            summary = str(Path(tmp) / "summary.md")
            model = ScriptModel([
                ModelRefusal("declined"),
                {"type": "refresh", "target": "", "value": "", "intent": "retry after refusal"},
                {"type": "none", "target": "", "value": "", "intent": "still blocked"},
                {"type": "none", "target": "", "value": "", "intent": "review", "findings": []},
            ])
            result = run(
                "brief",
                [],
                browser=FakeBrowser(),
                model=model,
                trace_path=trace,
                summary_path=summary,
                phases=("adversarial", "review"),
                history=history,
                phase_gates=False,
            )
            rows = [json.loads(line) for line in Path(trace).read_text().splitlines() if line.strip()]
            self.assertEqual(rows[0]["step"], 1)
            self.assertEqual(rows[2]["outcome"], "model_refused")
            self.assertEqual(rows[2]["phase"], "adversarial")
            self.assertEqual(rows[3]["action"]["type"], "refresh")
            self.assertIn("Stay in adversarial", rows[2]["intent"])
            self.assertIn("adversarial", result.phases_started)
            self.assertNotIn("review", [row["phase"] for row in rows[:4]])


class LoadHistoryTests(unittest.TestCase):
    def test_drops_review_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.jsonl"
            rows = [
                _row(1, "explore", {"type": "click", "target": "Home", "value": ""}),
                _row(2, "review", {"type": "none", "target": "", "value": ""}),
                _row(3, "report", {"type": "none", "target": "", "value": ""}),
            ]
            path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            loaded = load_action_history(path)
            self.assertEqual([row["phase"] for row in loaded], ["explore"])


if __name__ == "__main__":
    unittest.main()
