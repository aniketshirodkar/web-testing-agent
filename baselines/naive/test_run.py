"""The naive baseline calls an injected runner and does not load memory."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from baselines.naive.run import BUDGET_USD, TIME_CAP_MINUTES, load_prompt, run

PROMPT_PATH = Path(__file__).with_name("prompt.txt")


class NaiveBaselineTest(unittest.TestCase):
    def test_prompt_file_is_only_the_instruction(self):
        self.assertEqual(PROMPT_PATH.read_bytes(), b"test this app and report bugs\n")
        self.assertEqual(load_prompt(), "test this app and report bugs")

    def test_fake_callable_runner_gets_shared_caps_and_no_memory(self):
        seen = {}

        def fake_runner(**kwargs):
            seen.update(kwargs)
            return {"findings": []}

        result = run(fake_runner, target="http://app.test")
        self.assertEqual(result, {"findings": []})
        self.assertEqual(seen["prompt"], "test this app and report bugs")
        self.assertEqual(seen["target"], "http://app.test")
        self.assertEqual(seen["budget_usd"], BUDGET_USD)
        self.assertEqual(seen["budget_usd"], 4.00)
        self.assertEqual(seen["time_cap_minutes"], TIME_CAP_MINUTES)
        self.assertEqual(seen["time_cap_minutes"], 40)
        self.assertFalse(seen["use_memory"])
        self.assertIsNone(seen["memory_dir"])

    def test_fake_runner_object(self):
        class FakeRunner:
            def __init__(self):
                self.kwargs = None

            def run(self, **kwargs):
                self.kwargs = kwargs
                return {"ok": True}

        fake = FakeRunner()
        self.assertEqual(run(runner=fake)["ok"], True)
        self.assertEqual(fake.kwargs["prompt"], "test this app and report bugs")
        self.assertIsNone(fake.kwargs["memory_dir"])
        self.assertFalse(fake.kwargs["use_memory"])

    def test_missing_runner_does_not_start_a_browser(self):
        with self.assertRaises(TypeError):
            run()

    def test_rejects_a_memory_directory_before_calling_the_runner(self):
        called = []

        def fake_runner(**kwargs):
            called.append(kwargs)

        with self.assertRaises(ValueError):
            run(fake_runner, memory_dir="/tmp/memory")
        with self.assertRaises(ValueError):
            run(fake_runner, memory="notes")
        with self.assertRaises(ValueError):
            run(fake_runner, memory_path="/tmp/memory")
        self.assertEqual(called, [])

    def test_does_not_read_a_memory_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            memory = root / "memory"
            memory.mkdir()
            secret = memory / "notes.json"
            secret.write_text('{"secret": true}', encoding="utf-8")
            opened = []
            real_open = Path.open

            def spy(self, *args, **kwargs):
                opened.append(Path(self))
                return real_open(self, *args, **kwargs)

            previous = os.getcwd()
            os.chdir(root)
            try:
                with mock.patch.object(Path, "open", spy):
                    run(lambda **kwargs: {"ok": True})
            finally:
                os.chdir(previous)
            self.assertTrue(opened)
            for path in opened:
                self.assertNotIn("memory", path.parts)
                self.assertNotEqual(path.resolve(), secret.resolve())


if __name__ == "__main__":
    unittest.main()
