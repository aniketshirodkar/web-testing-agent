"""Sign in to the running Plane once and write a real trace.

This is a plumbing run. A fixed script plays the member sign-in. It does
not call a model, does not look for bugs, and does not restore the database.
It does not create or edit work items.

From the repo root, with Playwright installed:

    python -m agent.smoke
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from agent.browser import BrowserSession
from agent.loop.model import ModelResponse
from agent.loop.runner import run
from agent.memory import MemoryStore
from agent.trace import read_steps

ROOT = Path(__file__).resolve().parents[1]
BRIEF_PATH = ROOT / "brief" / "product-brief.md"
OUT = ROOT / "runs" / "smoke"
BASE_URL = "http://localhost:8080"

JOURNEYS = [
    "Sign in",
    "Create a project",
    "Create and update a work item",
    "Comment",
    "Add a work item to a cycle",
    "Guest is denied a change",
]


class Script:
    """Returns the next action as a model response. Cost stays zero."""

    def __init__(self, steps: list[dict]):
        self.steps = steps
        self.index = 0

    def complete(self, messages, *, purpose, timeout):
        del messages, purpose, timeout
        if self.index >= len(self.steps):
            payload = {"type": "none", "target": "", "value": "", "intent": "script finished"}
        else:
            payload = self.steps[self.index]
            self.index += 1
        return ModelResponse(
            content=json.dumps(payload),
            model="scripted-smoke",
            input_tokens=0,
            cached_input_tokens=0,
            output_tokens=0,
            cost_usd=0.0,
            latency_ms=0,
        )


def _member(brief: str) -> tuple[str, str]:
    for line in brief.splitlines():
        cells = [part.strip() for part in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and cells[0] == "Workspace member":
            return cells[1], cells[2]
    raise SystemExit("brief has no Workspace member row")


def _script(email: str, password: str) -> list[dict]:
    def step(kind, target="", value="", intent="Sign in"):
        return {"type": kind, "target": target, "value": value, "intent": intent}

    return [
        step("none", intent="Sign in"),
        step("navigate", BASE_URL, intent="Open the Plane sign-in page"),
        step("none", intent="The sign-in page is up"),
        step("type", "Email", email, "Sign in"),
        step("click", "Continue", intent="Sign in"),
        step("type", "Password", password, "Sign in"),
        step("click", "Go to workspace", intent="Sign in"),
        step("wait", value="8000", intent="Sign in"),
        step("none", intent="Sign in"),
        step("refresh", intent="Refresh after sign-in"),
        step("none", intent="Refresh checked"),
        step("none", intent="No findings on a plumbing run"),
        {
            "type": "none",
            "target": "",
            "value": "",
            "intent": "Stop after sign-in",
            "what_to_test_next": [
                "Create a project",
                "Create and update a work item",
                "Comment",
                "Add a work item to a cycle",
                "Guest is denied a change",
            ],
        },
    ]


def _last_url(steps: list[dict]) -> str:
    for step in reversed(steps):
        url = (step.get("observation") or {}).get("url") or ""
        if url:
            return url
    return ""


def main() -> int:
    brief = BRIEF_PATH.read_text(encoding="utf-8")
    email, password = _member(brief)
    OUT.mkdir(parents=True, exist_ok=True)
    session = BrowserSession(OUT, base_url=BASE_URL, headless=True)
    try:
        session.start("member")
        result = run(
            brief,
            JOURNEYS,
            browser=session,
            model=Script(_script(email, password)),
            trace_path=str(OUT / "trace.jsonl"),
            summary_path=str(OUT / "summary.md"),
            max_steps=20,
            worst_case_cost=0,
            run_id="smoke_sign_in",
        )
    finally:
        session.stop()

    steps = read_steps(OUT / "trace.jsonl")
    url = _last_url(steps)
    errors = [
        step["step"]
        for step in steps
        if step["outcome"] in {"browser_error", "parse_error", "invalid_action"}
    ]
    signed_in = bool(url) and "sign-in" not in url and "/accounts" not in url and url.rstrip("/") != BASE_URL.rstrip("/")
    store = MemoryStore(OUT / "memory")
    store.begin_run()
    if signed_in:
        note = f"The smoke run signed in as {email} and finished at {url}."
    else:
        note = f"The smoke run did not leave the sign-in flow. Last url: {url or 'empty'}."
    store.save_note("app", "member sign-in", note)
    print(f"steps: {result.steps}")
    print(f"stop: {result.stop_reason}")
    print(f"url: {url}")
    print(f"trace: {OUT / 'trace.jsonl'}")
    print(f"summary: {OUT / 'summary.md'}")
    print(f"browser_errors: {errors or 'none'}")
    print(f"signed_in: {signed_in}")
    return 0 if signed_in and not errors else 1


if __name__ == "__main__":
    sys.exit(main())
