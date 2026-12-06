"""Entrypoint tests. Fake runner and fake model. No network and no Chromium."""

from __future__ import annotations

import inspect
import os
import tempfile
import unittest
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from agent.loop.runner import run as loop_run
from agent.run import (
    BRIEF_PATH,
    JOURNEYS,
    NAIVE_PROMPT_PATH,
    _resume_sign_in_role,
    bootstrap_resume,
    default_memory_dir,
    execute,
    load_brief,
    main,
    parse_args,
    resolve_layout,
)


class FakeModel:
    def complete(self, messages, *, purpose, timeout=120):
        raise AssertionError("model.complete should not be called")


class FakeBrowser:
    def __init__(self, start_error: Exception | None = None):
        self.started: list[str] = []
        self.stopped = 0
        self.start_error = start_error

    def start(self, role: str) -> None:
        self.started.append(role)
        if self.start_error is not None:
            raise self.start_error

    def stop(self) -> None:
        self.stopped += 1

    def do(self, action):
        raise AssertionError("browser.do should not be called")


def _result(run_id, trace_path, summary_path, steps=4, stop_reason="completed"):
    return SimpleNamespace(
        run_id=run_id,
        stop_reason=stop_reason,
        steps=steps,
        trace_path=trace_path,
        summary_path=summary_path,
    )


def _runner_with_memory():
    def runner(
        brief,
        journeys,
        *,
        browser,
        model,
        trace_path,
        summary_path,
        run_id,
        live,
        memory,
        memory_mode,
        use_memory,
    ):
        runner.captured = {
            "brief": brief,
            "journeys": journeys,
            "browser": browser,
            "model": model,
            "trace_path": trace_path,
            "summary_path": summary_path,
            "run_id": run_id,
            "live": live,
            "memory": memory,
            "memory_mode": memory_mode,
            "use_memory": use_memory,
        }
        return _result(run_id, trace_path, summary_path, steps=6)

    return runner


def _runner_without_memory():
    def runner(brief, journeys, *, browser, model, trace_path, summary_path, run_id, live):
        runner.captured = {
            "brief": brief,
            "journeys": journeys,
            "run_id": run_id,
            "live": live,
            "trace_path": trace_path,
            "summary_path": summary_path,
        }
        return _result(run_id, trace_path, summary_path)

    return runner


class RunEntrypointTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(
            urllib.request,
            "urlopen",
            side_effect=AssertionError("network"),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def _execute(self, runner, **kwargs):
        browser = kwargs.pop("browser", None) or FakeBrowser()
        model = kwargs.pop("model", None) or FakeModel()
        out = kwargs.pop("out", self.root / "runs" / "rid")
        memory = kwargs.pop("memory", object())
        result = execute(
            url=kwargs.pop("url", "http://localhost:8080"),
            mode=kwargs.pop("mode", "warm"),
            run_id=kwargs.pop("run_id", "rid"),
            memory_dir=kwargs.pop("memory_dir", self.root / "memory"),
            out=out,
            live=kwargs.pop("live", False),
            runner=runner,
            model=model,
            browser=browser,
            memory=memory,
            **kwargs,
        )
        return result, browser

    def test_warm_uses_the_product_brief_and_six_journeys(self):
        runner = _runner_with_memory()
        browser = FakeBrowser()
        model = FakeModel()
        _result_obj, _browser = self._execute(
            runner,
            mode="warm",
            browser=browser,
            model=model,
            live=False,
        )
        captured = runner.captured
        self.assertEqual(captured["brief"], BRIEF_PATH.read_text(encoding="utf-8"))
        self.assertEqual(captured["brief"], load_brief("warm"))
        self.assertIn("Apollo", captured["brief"])
        self.assertEqual(captured["journeys"], list(JOURNEYS))
        self.assertEqual(len(captured["journeys"]), 6)
        self.assertTrue(captured["use_memory"])
        self.assertEqual(captured["memory_mode"], "warm")
        self.assertFalse(captured["live"])
        self.assertIs(captured["model"], model)
        self.assertIs(captured["browser"], browser)
        self.assertEqual(browser.started, ["member"])
        self.assertEqual(browser.stopped, 1)
        self.assertEqual(captured["trace_path"], str(self.root / "runs" / "rid" / "trace.jsonl"))
        self.assertEqual(captured["summary_path"], str(self.root / "runs" / "rid" / "summary.md"))

    def test_cold_passes_memory_mode_cold_when_the_signature_accepts_it(self):
        runner = _runner_with_memory()
        self._execute(runner, mode="cold")
        self.assertEqual(runner.captured["brief"], load_brief("warm"))
        self.assertEqual(runner.captured["brief"], load_brief("cold"))
        self.assertTrue(runner.captured["use_memory"])
        self.assertEqual(runner.captured["memory_mode"], "cold")
        self.assertEqual(runner.captured["journeys"], list(JOURNEYS))

    def test_memory_mode_only_is_passed_when_that_is_the_only_memory_param(self):
        def runner(
            brief,
            journeys,
            *,
            browser,
            model,
            trace_path,
            summary_path,
            run_id,
            live,
            memory_mode,
        ):
            runner.kwargs = {
                "memory_mode": memory_mode,
                "brief": brief,
            }
            return _result(run_id, trace_path, summary_path)

        self._execute(runner, mode="cold")
        self.assertEqual(runner.kwargs, {"memory_mode": "cold", "brief": load_brief("cold")})

    def test_naive_prompt_is_one_sentence_and_omits_journeys(self):
        runner = _runner_with_memory()
        self._execute(runner, mode="naive")
        raw = NAIVE_PROMPT_PATH.read_text(encoding="utf-8")
        self.assertEqual(raw, "test this app and report bugs\n")
        self.assertEqual(runner.captured["brief"], "test this app and report bugs")
        self.assertNotIn("\n", runner.captured["brief"])
        self.assertNotIn("Apollo", runner.captured["brief"])
        self.assertNotIn("Sign in", runner.captured["brief"])
        self.assertNotEqual(runner.captured["brief"], load_brief("warm"))
        self.assertFalse(runner.captured["use_memory"])
        self.assertEqual(runner.captured["memory_mode"], "cold")
        self.assertEqual(runner.captured["journeys"], [])

    def test_memory_kwargs_are_omitted_when_the_signature_rejects_them(self):
        runner = _runner_without_memory()
        self._execute(runner, mode="cold", live=True)
        self.assertNotIn("memory", runner.captured)
        self.assertNotIn("memory_mode", runner.captured)
        self.assertNotIn("use_memory", runner.captured)
        self.assertTrue(runner.captured["live"])
        self.assertEqual(runner.captured["brief"], load_brief("cold"))

    def test_real_runner_required_params_are_ones_we_supply(self):
        required = set()
        for name, param in inspect.signature(loop_run).parameters.items():
            if param.kind in (
                inspect.Parameter.VAR_KEYWORD,
                inspect.Parameter.VAR_POSITIONAL,
            ):
                continue
            if param.default is inspect.Parameter.empty:
                required.add(name)
        supplied = {
            "brief",
            "journeys",
            "browser",
            "model",
            "trace_path",
            "summary_path",
            "run_id",
            "live",
            "memory",
            "memory_mode",
            "use_memory",
        }
        self.assertLessEqual(required, supplied)

    def test_default_layout_is_runs_id_and_repo_level_memory(self):
        self.assertEqual(default_memory_dir(Path("runs") / "abc"), Path("memory"))
        self.assertEqual(
            default_memory_dir(Path("/app/runs/abc")),
            Path("/app/memory"),
        )
        args = parse_args([])
        self.assertEqual(args.url, "http://localhost:8080")
        self.assertEqual(args.mode, "warm")
        self.assertFalse(args.live)
        self.assertIsNone(args.out)
        self.assertIsNone(args.memory_dir)
        run_id, out, memory_dir = resolve_layout(args.run_id, args.out, args.memory_dir)
        self.assertEqual(out, Path("runs") / run_id)
        self.assertEqual(memory_dir, Path("memory"))
        self.assertNotEqual(memory_dir, out.parent / "memory")

    def test_explicit_out_and_memory_dir_are_kept(self):
        run_id, out, memory_dir = resolve_layout("job", "custom/place", "/data/memory")
        self.assertEqual(run_id, "job")
        self.assertEqual(out, Path("custom/place"))
        self.assertEqual(memory_dir, Path("/data/memory"))
        flagged = parse_args(
            [
                "--live",
                "--mode",
                "naive",
                "--url",
                "http://example.test:9",
                "--run-id",
                "job",
                "--out",
                "custom/place",
                "--memory-dir",
                "/data/memory",
            ]
        )
        self.assertTrue(flagged.live)
        self.assertEqual(flagged.mode, "naive")
        self.assertEqual(flagged.url, "http://example.test:9")
        resumed = parse_args(["--resume", "runs/gate_cold_1", "--phases", "adversarial"])
        self.assertEqual(resumed.resume, Path("runs/gate_cold_1"))
        self.assertEqual(resumed.phases, "adversarial")

    def test_bootstrap_resume_opens_login_as_a_writable_role(self):
        class RecordingBrowser:
            def __init__(self):
                self.role = "member"
                self.base_url = "http://localhost:8080"
                self.calls = []

            def do(self, action):
                self.calls.append(dict(action))
                if action.get("type") == "switch_role":
                    self.role = action["target"]

        def signin(role, email, password_ref, start):
            actions = [
                {"type": "type", "target": "Email", "value": email},
                {"type": "click", "target": "Continue", "value": ""},
                {"type": "type", "target": "Password", "value": password_ref},
                {"type": "click", "target": "Go to workspace", "value": ""},
            ]
            return [
                {
                    "step": start + i,
                    "phase": "journey",
                    "role": role,
                    "outcome": "ok",
                    "ts": f"2026-01-01T00:00:{start + i:02d}+00:00",
                    "action": action,
                    "observation": {},
                }
                for i, action in enumerate(actions)
            ]

        history = signin(
            "member", "member@example.com", "${WTA_PASSWORD_WORKSPACE_MEMBER}", 1
        ) + signin(
            "guest", "guest@example.com", "${WTA_PASSWORD_WORKSPACE_GUEST}", 5
        )
        self.assertEqual(_resume_sign_in_role(history), "member")
        browser = RecordingBrowser()
        role = bootstrap_resume(
            browser,
            history,
            {
                "WTA_PASSWORD_WORKSPACE_MEMBER": "member-secret",
                "WTA_PASSWORD_WORKSPACE_GUEST": "guest-secret",
            },
        )
        self.assertEqual(role, "member")
        self.assertEqual(
            [call["type"] for call in browser.calls[:3]],
            ["navigate", "wait", "type"],
        )
        self.assertEqual(browser.calls[0]["target"], "http://localhost:8080")
        self.assertEqual(browser.calls[1]["target"], "Email")
        self.assertEqual(
            browser.calls[2],
            {"type": "type", "target": "Email", "value": "member@example.com"},
        )
        self.assertEqual(
            browser.calls[4],
            {"type": "type", "target": "Password", "value": "member-secret"},
        )

    def test_browser_is_headless_member_against_the_given_url(self):
        created = {}

        class CaptureSession:
            def __init__(self, out_dir, *, base_url, headless):
                created["out_dir"] = out_dir
                created["base_url"] = base_url
                created["headless"] = headless

            def start(self, role):
                created["role"] = role

            def stop(self):
                created["stopped"] = True

        runner = _runner_without_memory()
        out = self.root / "out"
        with mock.patch("agent.run.BrowserSession", CaptureSession):
            execute(
                url="http://app.test:8080",
                mode="warm",
                run_id="rid",
                memory_dir=self.root / "memory",
                out=out,
                live=True,
                runner=runner,
                model=FakeModel(),
                memory=object(),
            )
        self.assertEqual(created["out_dir"], out)
        self.assertEqual(created["base_url"], "http://app.test:8080")
        self.assertIs(created["headless"], True)
        self.assertEqual(created["role"], "member")
        self.assertTrue(created["stopped"])
        self.assertTrue(runner.captured["live"])

    def test_constructed_memory_store_is_passed_when_accepted(self):
        roots = {}

        class CaptureStore:
            def __init__(self, root):
                roots["root"] = Path(root)

        runner = _runner_with_memory()
        out = self.root / "runs" / "abc"
        with mock.patch("agent.run.MemoryStore", CaptureStore):
            execute(
                mode="warm",
                run_id="abc",
                out=out,
                runner=runner,
                model=FakeModel(),
                browser=FakeBrowser(),
            )
        self.assertEqual(roots["root"], out.parent.parent / "memory")
        self.assertIsInstance(runner.captured["memory"], CaptureStore)
        self.assertEqual(runner.captured["memory_mode"], "warm")
        self.assertTrue(runner.captured["use_memory"])

    def test_missing_key_exits_2_without_browser_directory_or_network(self):
        out = self.root / "runs" / "nope"
        previous = os.environ.pop("XAI_API_KEY", None)
        out_buf = StringIO()
        err_buf = StringIO()
        try:
            with mock.patch("agent.run.BrowserSession", side_effect=AssertionError("browser")):
                with mock.patch("agent.run.MemoryStore", side_effect=AssertionError("memory")):
                    with redirect_stdout(out_buf), redirect_stderr(err_buf):
                        code = main(["--out", str(out), "--run-id", "nope", "--mode", "warm"])
        finally:
            if previous is not None:
                os.environ["XAI_API_KEY"] = previous
        message = err_buf.getvalue()
        self.assertEqual(code, 2)
        self.assertFalse(out.exists())
        self.assertEqual(out_buf.getvalue(), "")
        self.assertIn("XAI_API_KEY", message)
        self.assertIn("https://api.x.ai/v1", message)
        self.assertNotIn("QaAdmin", message)
        self.assertNotIn("Apollo", message)

    def test_main_prints_paths_and_not_the_brief(self):
        runner = _runner_with_memory()
        out = self.root / "out"
        trace = str(out / "trace.jsonl")
        summary = str(out / "summary.md")
        out_buf = StringIO()
        err_buf = StringIO()
        with redirect_stdout(out_buf), redirect_stderr(err_buf):
            code = main(
                ["--mode", "warm", "--run-id", "abc", "--out", str(out), "--memory-dir", str(self.root / "mem")],
                runner=runner,
                model=FakeModel(),
                browser=FakeBrowser(),
                memory=object(),
            )
        printed = out_buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("run_id: abc", printed)
        self.assertIn("stop_reason: completed", printed)
        self.assertIn("steps: 6", printed)
        self.assertIn(f"trace: {trace}", printed)
        self.assertIn(f"summary: {summary}", printed)
        self.assertEqual(err_buf.getvalue(), "")
        brief = load_brief("warm")
        self.assertNotIn(brief, printed)
        self.assertNotIn("QaAdmin-Harbor-Orbit-47", printed)
        self.assertNotIn("QaMember-Harbor-Orbit-47", printed)
        self.assertNotIn("QaGuest-Harbor-Orbit-47", printed)
        self.assertNotIn("test this app and report bugs", printed)

    def test_naive_main_does_not_print_the_prompt(self):
        runner = _runner_with_memory()
        out_buf = StringIO()
        err_buf = StringIO()
        with redirect_stdout(out_buf), redirect_stderr(err_buf):
            code = main(
                ["--mode", "naive", "--run-id", "n", "--out", str(self.root / "out")],
                runner=runner,
                model=FakeModel(),
                browser=FakeBrowser(),
                memory=object(),
            )
        self.assertEqual(code, 0)
        self.assertNotIn("test this app and report bugs", out_buf.getvalue())
        self.assertNotIn("test this app and report bugs", err_buf.getvalue())
        self.assertEqual(runner.captured["brief"], "test this app and report bugs")

    def test_runner_failure_stops_the_browser_and_exits_1(self):
        browser = FakeBrowser()

        def runner(brief, journeys, *, browser, model, trace_path, summary_path, run_id, live):
            raise RuntimeError("browser blew up")

        out_buf = StringIO()
        err_buf = StringIO()
        with redirect_stdout(out_buf), redirect_stderr(err_buf):
            code = main(
                ["--out", str(self.root / "out"), "--run-id", "bad", "--mode", "cold"],
                runner=runner,
                model=FakeModel(),
                browser=browser,
                memory=object(),
            )
        self.assertEqual(code, 1)
        self.assertEqual(browser.started, ["member"])
        self.assertEqual(browser.stopped, 1)
        self.assertIn("browser blew up", err_buf.getvalue())
        self.assertNotIn("QaAdmin", err_buf.getvalue())
        self.assertNotIn("Apollo", err_buf.getvalue())
        self.assertEqual(out_buf.getvalue(), "")

    def test_start_failure_still_stops_and_exits_1(self):
        browser = FakeBrowser(start_error=RuntimeError("no display"))
        err_buf = StringIO()
        with redirect_stderr(err_buf):
            code = main(
                ["--out", str(self.root / "out"), "--run-id", "bad"],
                runner=_runner_without_memory(),
                model=FakeModel(),
                browser=browser,
                memory=object(),
            )
        self.assertEqual(code, 1)
        self.assertEqual(browser.stopped, 1)
        self.assertIn("no display", err_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
