"""Flag for the shared runner: one prompt, no memory, no second browser.

Tests inject a fake runner. This module never reads a memory directory.
"""

from __future__ import annotations

from pathlib import Path

BUDGET_USD = 4.00
TIME_CAP_MINUTES = 40
PROMPT_PATH = Path(__file__).with_name("prompt.txt")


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


def run(runner=None, *, target=None, memory_dir=None, memory=None, memory_path=None):
    """Call an injected runner with the naive prompt and the shared caps.

    runner is the same runner the real agent uses. There is no browser here.
    memory_dir, memory, and memory_path are rejected: this baseline keeps
    no memory and does not load a memory directory.
    """
    if runner is None:
        raise TypeError(
            "a runner must be injected; the naive baseline does not implement a browser"
        )
    if memory_dir or memory or memory_path:
        raise ValueError(
            "naive baseline keeps no memory and will not load a memory directory"
        )
    payload = {
        "prompt": load_prompt(),
        "target": target,
        "budget_usd": BUDGET_USD,
        "time_cap_minutes": TIME_CAP_MINUTES,
        "use_memory": False,
        "memory_dir": None,
    }
    return _call_runner(runner, payload)
