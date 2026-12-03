"""The naive baseline calls an injected runner and does not load memory."""

from __future__ import annotations

import inspect
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agent.loop.model import MissingApiKeyError, ModelClient

from baselines.naive.run import (
    BUDGET_USD,
    JOURNEYS,
    TIME_CAP_MINUTES,
    _accepts,
    _runner_extras,
    load_prompt,
    run,
)

PROMPT_PATH = Path(__file__).with_name("prompt.txt")


class RecordingSession:
    """Stand-in for BrowserSession. Does not launch Chromium."""

    def __init__(self, screenshot_dir, *, base_url="http://localhost:8080", headless=True):
        self.screenshot_dir = Path(screenshot_dir)
        self.base_url = base_url
        self.headless = headless
        self.started = None
        self.stopped = False

    def start(self, role):
        self.started = role

    def stop(self):
        self.stopped = True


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
        self.assertEqual(fake.kwargs["target"], "http://localhost:8080")
        self.assertIsNone(fake.kwargs["memory_dir"])
        self.assertFalse(fake.kwargs["use_memory"])

    def test_missing_runner_does_not_start_a_browser(self):
        previous = os.environ.pop("XAI_API_KEY", None)
        launched = []

        def launched_browser(*args, **kwargs):
            launched.append(True)
            raise AssertionError("browser started")

        try:
            with tempfile.TemporaryDirectory() as tmp:
                runs_dir = Path(tmp) / "runs"
                with mock.patch("agent.browser.BrowserSession", side_effect=launched_browser), \
                     mock.patch("agent.browser.session.BrowserSession", side_effect=launched_browser), \
                     mock.patch("playwright.sync_api.sync_playwright", side_effect=launched_browser):
                    with self.assertRaises(MissingApiKeyError) as raised:
                        run(runs_dir=runs_dir)
                self.assertIn("XAI_API_KEY", str(raised.exception))
                self.assertEqual(launched, [])
                self.assertFalse(runs_dir.exists())
        finally:
            if previous is not None:
                os.environ["XAI_API_KEY"] = previous

    def test_injected_runner_does_not_take_the_default_path(self):
        def fail(*args, **kwargs):
            raise AssertionError("default path")

        with mock.patch("baselines.naive.run._run_live", side_effect=fail) as live, \
             mock.patch("agent.loop.model.ModelClient", side_effect=fail), \
             mock.patch("agent.browser.BrowserSession", side_effect=fail), \
             mock.patch("agent.loop.runner.run", side_effect=fail):
            result = run(lambda **kwargs: {"ok": True}, target="http://app.test")
        self.assertEqual(result, {"ok": True})
        live.assert_not_called()

    def test_real_client_reports_a_missing_key(self):
        previous = os.environ.pop("XAI_API_KEY", None)
        try:
            with self.assertRaises(MissingApiKeyError) as raised:
                client = ModelClient()
                client.complete(
                    [{"role": "user", "content": "{}"}],
                    purpose="action",
                    timeout=1,
                )
            self.assertIn("XAI_API_KEY", str(raised.exception))
            with self.assertRaises(MissingApiKeyError):
                ModelClient(api_key="")
            with self.assertRaises(MissingApiKeyError):
                ModelClient(api_key="   ")
        finally:
            if previous is not None:
                os.environ["XAI_API_KEY"] = previous

    def test_default_path_calls_the_shared_runner(self):
        seen = {}

        def fake_run(
            brief,
            journeys,
            *,
            browser,
            model,
            trace_path,
            summary_path,
            budget_usd,
            time_cap_s,
        ):
            seen["brief"] = brief
            seen["journeys"] = journeys
            seen["browser"] = browser
            seen["model"] = model
            seen["trace_path"] = trace_path
            seen["summary_path"] = summary_path
            seen["budget_usd"] = budget_usd
            seen["time_cap_s"] = time_cap_s
            return {"ok": True}

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("agent.loop.model.ModelClient", return_value="model") as client, \
                 mock.patch("agent.browser.BrowserSession", RecordingSession), \
                 mock.patch("agent.loop.runner.run", fake_run):
                result = run(runs_dir=tmp)
        self.assertEqual(result, {"ok": True})
        client.assert_called_once_with()
        self.assertEqual(seen["brief"], "test this app and report bugs")
        self.assertEqual(seen["journeys"], list(JOURNEYS))
        self.assertEqual(
            seen["journeys"],
            [
                "Sign in",
                "Create a project",
                "Create and update a work item",
                "Comment",
                "Add a work item to a cycle",
                "Guest is denied a change",
            ],
        )
        self.assertEqual(seen["model"], "model")
        self.assertEqual(seen["budget_usd"], 4.00)
        self.assertEqual(seen["time_cap_s"], 40 * 60)
        self.assertEqual(seen["trace_path"], str(Path(tmp) / "trace.jsonl"))
        self.assertEqual(seen["summary_path"], str(Path(tmp) / "summary.md"))
        browser = seen["browser"]
        self.assertIsInstance(browser, RecordingSession)
        self.assertTrue(browser.headless)
        self.assertEqual(browser.base_url, "http://localhost:8080")
        self.assertEqual(browser.screenshot_dir, Path(tmp))
        self.assertEqual(browser.started, "member")
        self.assertTrue(browser.stopped)

    def test_default_path_passes_cold_memory_only_when_accepted(self):
        seen = {}

        def fake_run(
            brief,
            journeys,
            *,
            browser,
            model,
            trace_path,
            summary_path,
            budget_usd,
            time_cap_s,
            use_memory=True,
            memory_mode="warm",
            live=False,
            target="unset",
        ):
            seen["use_memory"] = use_memory
            seen["memory_mode"] = memory_mode
            seen["live"] = live
            seen["target"] = target
            seen["brief"] = brief
            return {"ok": True}

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("agent.loop.model.ModelClient", return_value="model"), \
                 mock.patch("agent.browser.BrowserSession", RecordingSession), \
                 mock.patch("agent.loop.runner.run", fake_run):
                result = run(runs_dir=tmp, target="http://app.test")
        self.assertEqual(result, {"ok": True})
        self.assertIs(seen["use_memory"], False)
        self.assertEqual(seen["memory_mode"], "cold")
        self.assertIs(seen["live"], True)
        self.assertEqual(seen["target"], "http://app.test")
        self.assertEqual(seen["brief"], "test this app and report bugs")

    def test_runner_extras_follow_the_signature(self):
        def plain(brief, journeys, *, browser):
            return None

        def remembering(
            brief,
            journeys,
            *,
            browser,
            use_memory=True,
            memory_mode="warm",
            live=False,
            target=None,
        ):
            return None

        def star(brief, **kwargs):
            return None

        self.assertEqual(_runner_extras(plain, target="http://app.test"), {})
        self.assertEqual(
            _runner_extras(remembering, target="http://app.test"),
            {
                "use_memory": False,
                "memory_mode": "cold",
                "live": True,
                "target": "http://app.test",
            },
        )
        self.assertFalse(_accepts(star, "use_memory"))
        self.assertNotIn("use_memory", _runner_extras(star, target="http://app.test"))

        from agent.loop.runner import run as loop_run

        params = inspect.signature(loop_run).parameters
        extra = _runner_extras(loop_run, target="http://localhost:8080")
        if "use_memory" in params:
            self.assertIs(extra["use_memory"], False)
        else:
            self.assertNotIn("use_memory", extra)
        if "memory_mode" in params:
            self.assertEqual(extra["memory_mode"], "cold")
        else:
            self.assertNotIn("memory_mode", extra)
        if "live" in params:
            self.assertIs(extra["live"], True)
        else:
            self.assertNotIn("live", extra)
        for name in extra:
            self.assertIn(name, params)

    def test_live_browser_is_stopped_when_the_runner_raises(self):
        holder = {}

        def fake_run(brief, journeys, *, browser, model, trace_path, summary_path, budget_usd, time_cap_s):
            holder["browser"] = browser
            raise RuntimeError("model failed")

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("agent.loop.model.ModelClient", return_value="model"), \
                 mock.patch("agent.browser.BrowserSession", RecordingSession), \
                 mock.patch("agent.loop.runner.run", fake_run):
                with self.assertRaises(RuntimeError):
                    run(runs_dir=tmp)
        self.assertTrue(holder["browser"].stopped)

    def test_rejects_a_memory_directory_before_calling_the_runner(self):
        called = []

        def fake_runner(**kwargs):
            called.append(kwargs)

        with mock.patch("baselines.naive.run._run_live", side_effect=AssertionError("live")) as live:
            with self.assertRaises(ValueError):
                run(fake_runner, memory_dir="/tmp/memory")
            with self.assertRaises(ValueError):
                run(fake_runner, memory="notes")
            with self.assertRaises(ValueError):
                run(fake_runner, memory_path="/tmp/memory")
            with self.assertRaises(ValueError):
                run(memory_dir="/tmp/memory")
            live.assert_not_called()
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
