"""Flag for the shared runner: one prompt, no memory, no second browser.

Tests inject a fake runner. With no runner, this builds the shared browser,
model client, and loop. It never reads a memory directory.
"""

from __future__ import annotations

import inspect
from pathlib import Path

BUDGET_USD = 4.00
TIME_CAP_MINUTES = 40
PROMPT_PATH = Path(__file__).with_name("prompt.txt")
DEFAULT_TARGET = "http://localhost:8080"
DEFAULT_RUNS_DIR = Path(__file__).resolve().parents[2] / "runs" / "naive"

JOURNEYS = ()


def load_prompt() -> str:
    """Return the single naive instruction, without a trailing newline."""
    text = PROMPT_PATH.read_text(encoding="utf-8")
    if text.endswith("\n"):
        text = text[:-1]
    return text


def _call_runner(runner, payload):
    if callable(runner):
        return runner(**payload)
    run_method = getattr(runner, "run", None)
    if callable(run_method):
        return run_method(**payload)
    raise TypeError("injected runner must be callable or provide run()")


def _accepts(run_fn, name: str) -> bool:
    param = inspect.signature(run_fn).parameters.get(name)
    if param is None:
        return False
    return param.kind in (
        inspect.Parameter.POSITIONAL_OR_KEYWORD,
        inspect.Parameter.KEYWORD_ONLY,
    )


def _runner_extras(run_fn, *, target: str) -> dict:
    """Flags the shared runner understands. Omitted when the signature lacks them."""
    extra = {}
    if _accepts(run_fn, "naive"):
        extra["naive"] = True
    if _accepts(run_fn, "use_memory"):
        extra["use_memory"] = False
    if _accepts(run_fn, "memory_mode"):
        extra["memory_mode"] = "cold"
    if _accepts(run_fn, "live"):
        extra["live"] = True
    if _accepts(run_fn, "target"):
        extra["target"] = target
    return extra


def _run_live(*, target: str, runs_dir: str | Path):
    """Build BrowserSession, ModelClient, and the shared loop.

    ModelClient raises MissingApiKeyError before Chromium is launched.
    """
    from agent.loop.model import ModelClient

    model = ModelClient()

    from agent.browser import BrowserSession
    from agent.loop.runner import run as loop_run

    out = Path(runs_dir)
    out.mkdir(parents=True, exist_ok=True)
    session = BrowserSession(out, base_url=target, headless=True)
    try:
        session.start("member")
        kwargs = {
            "browser": session,
            "model": model,
            "trace_path": str(out / "trace.jsonl"),
            "summary_path": str(out / "summary.md"),
            "budget_usd": BUDGET_USD,
            "time_cap_s": TIME_CAP_MINUTES * 60,
        }
        kwargs.update(_runner_extras(loop_run, target=target))
        if _accepts(loop_run, "account_brief"):
            from agent.run import BRIEF_PATH
            kwargs["account_brief"] = BRIEF_PATH.read_text()
        return loop_run(load_prompt(), list(JOURNEYS), **kwargs)
    finally:
        session.stop()


def run(
    runner=None,
    *,
    target: str = DEFAULT_TARGET,
    runs_dir: str | Path | None = None,
    memory_dir=None,
    memory=None,
    memory_path=None,
):
    """Run the naive baseline.

    An injected runner is for tests and receives the prompt and the shared
    caps. With no runner, this calls the shared loop on a headless browser.
    memory_dir, memory, and memory_path are rejected: this baseline keeps
    no memory and does not load a memory directory.
    """
    if memory_dir or memory or memory_path:
        raise ValueError(
            "naive baseline keeps no memory and will not load a memory directory"
        )
    if runner is not None:
        payload = {
            "prompt": load_prompt(),
            "target": target,
            "budget_usd": BUDGET_USD,
            "time_cap_minutes": TIME_CAP_MINUTES,
            "use_memory": False,
            "memory_dir": None,
        }
        return _call_runner(runner, payload)
    out = DEFAULT_RUNS_DIR if runs_dir is None else runs_dir
    return _run_live(target=target, runs_dir=out)
