"""Offline stage re-run on a saved trace. No browser, no network."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent.loop.model import ModelResponse
from eval import rerun_stage
from eval.seed_hints import suggest


class FakeModel:
    def __init__(self, content):
        self.content = content
        self.calls = []

    def complete(self, messages, *, purpose, timeout=120):
        self.calls.append({"purpose": purpose, "messages": messages})
        return ModelResponse(content=self.content, model="fake", input_tokens=1, cached_input_tokens=0,
                             output_tokens=1, cost_usd=0.01, latency_ms=1)


def _row(step, phase, action, **observation):
    base = {"url": "http://localhost:8080/x/", "status": 200, "screenshot": "", "console_errors": [],
            "failed_requests": [], "accessibility_summary": "ok"}
    base.update(observation)
    return {"run_id": "r", "step": step, "ts": "", "phase": phase, "intent": "", "role": "member",
            "action": action, "observation": base, "model_call": {}, "budget_remaining_usd": 1,
            "outcome": "ok", "finding_ids": []}


class RerunStageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name) / "run"
        self.run_dir.mkdir()
        control = 'input[type=text] required placeholder="Name"'
        rows = [
            _row(1, "explore", {"type": "click", "target": "Home", "value": ""}),
            _row(2, "adversarial", {"type": "click", "target": "New", "value": ""}, unlabeled_controls=[control]),
            _row(3, "review", {"type": "none", "target": "", "value": ""}),
        ]
        (self.run_dir / "trace.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
        (self.run_dir / "run.json").write_text(json.dumps({"mode": "cold", "journeys_defined": ["Sign in"]}))

    def test_review_reads_only_action_phases_and_adds_automatic_findings(self):
        model = FakeModel(json.dumps({"type": "none", "findings": []}))
        with patch("agent.loop.model.ModelClient", return_value=model):
            rerun_stage.main([str(self.run_dir), "--from", "review", "--no-replay"])
        body = json.loads(model.calls[0]["messages"][1]["content"])
        self.assertEqual([row["step"] for row in body["history"]], [1, 2])
        out = next(self.run_dir.glob("stage-*"))
        proposed = json.loads((out / "proposed-findings.json").read_text())
        self.assertEqual([item["category"] for item in proposed], ["accessibility"])
        self.assertFalse((out / "findings.json").exists())
        self.assertFalse((self.run_dir / "findings.json").exists())

    def test_review_proposes_slow_security_and_layout_from_a_seeded_trace(self):
        rows = [
            _row(1, "explore", {"type": "navigate", "target": "http://localhost:8080/slow", "value": ""},
                 url="http://localhost:8080/slow", duration_ms=4500),
            _row(2, "explore", {"type": "click", "target": "Home", "value": ""},
                 security_gaps=["content-security-policy"],
                 layout_issues=["empty document title"]),
        ]
        (self.run_dir / "trace.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
        model = FakeModel(json.dumps({"type": "none", "findings": []}))
        with patch("agent.loop.model.ModelClient", return_value=model):
            rerun_stage.main([str(self.run_dir), "--from", "review", "--no-replay"])
        proposed = json.loads(next(self.run_dir.glob("stage-*")).joinpath("proposed-findings.json").read_text())
        self.assertEqual({item["category"] for item in proposed}, {"performance", "security", "ui"})
        compact = json.loads(model.calls[0]["messages"][1]["content"])["history"]
        self.assertEqual(compact[0]["duration_ms"], 4500)
        self.assertEqual(compact[1]["security_gaps"], ["content-security-policy"])
        self.assertEqual(compact[1]["layout_issues"], ["empty document title"])

    def test_seed_hints_are_a_triage_aid(self):
        self.assertEqual(suggest({"title": "Your work link opens a not-found page"}), "seed-01")
        self.assertEqual(suggest({"title": "Guest can save a title change"}), "seed-09")
        self.assertEqual(suggest({"title": "Double-clicking Save sends 2 create requests"}), "seed-06")
        self.assertEqual(suggest({"title": "Header logo is blurry"}), "")


if __name__ == "__main__":
    unittest.main()
