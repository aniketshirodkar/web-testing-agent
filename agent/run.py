"""Unattended entrypoint: python -m agent.run.

Reads the product brief (or the one-line naive prompt), opens one browser
session, and calls the loop runner. Does not print the brief or memory notes.
"""

from __future__ import annotations

import argparse
import inspect
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

from agent.browser import BrowserSession
from agent.credentials import browser_action, passwords
from agent.loop.coverage import covered_journeys
from agent.loop.twenty import covered_crm_journeys
from agent.loop.model import MissingApiKeyError, ModelClient
from agent.loop.runner import load_action_history, run as loop_run
from agent.memory import MemoryStore

ROOT = Path(__file__).resolve().parents[1]
BRIEF_PATH = ROOT / "brief" / "product-brief.md"
NAIVE_PROMPT_PATH = ROOT / "baselines" / "naive" / "prompt.txt"

MODES = ("warm", "cold", "naive")

# Names from brief/product-brief.md. Coverage scoring matches these strings.
JOURNEYS = (
    "Sign in",
    "Create a project",
    "Create and update a work item",
    "Comment",
    "Add a work item to a cycle",
    "Guest is denied a change",
)

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_NO_KEY = 2


def source_commit() -> str:
    """Commit of the tester code. The image has no .git, so Docker passes WTA_GIT_COMMIT."""
    if os.environ.get("WTA_GIT_COMMIT"):
        return os.environ["WTA_GIT_COMMIT"]
    try:
        done = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def _resume_sign_in_role(history) -> str:
    """Prefer a writable role. Last-role guest leaves remaining adversarial checks stuck."""
    from agent.loop.runner import _KNOWN_ROLES

    seen = [row.get("role") for row in history if row.get("role") in _KNOWN_ROLES]
    for role in ("member", "admin"):
        if role in seen:
            return role
    return seen[-1] if seen else "member"


def bootstrap_resume(browser, history, secrets) -> str:
    """Open the login page and sign the resumed browser in as a writable role.

    ``start()`` leaves a blank tab. Typing Email there fails immediately, so
    resume always navigates first and waits for the login field.
    """
    from agent.findings.replay import _signin_actions

    role = _resume_sign_in_role(history)
    current = getattr(browser, "role", "") or "member"
    if current != role:
        browser.do({"type": "switch_role", "target": role, "value": ""})
    base_url = getattr(browser, "base_url", "") or "http://localhost:8080"
    browser.do({"type": "navigate", "target": base_url, "value": ""})
    browser.do({"type": "wait", "target": "Email", "value": ""})
    for action in _signin_actions(history, role):
        browser.do(browser_action(action, secrets))
    return role


def stamp_run(out_path: Path, **fields) -> None:
    path = Path(out_path) / "run.json"
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    data.update(fields)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def default_memory_dir(out: Path) -> Path:
    # runs/<run_id> -> ./memory, beside the runs directory, not runs/memory.
    # Docker mounts that path at /app/memory.
    return out.parent.parent / "memory"


def resolve_layout(
    run_id: str | None,
    out: str | Path | None,
    memory_dir: str | Path | None,
) -> tuple[str, Path, Path]:
    resolved_id = run_id or uuid.uuid4().hex
    out_path = Path(out) if out else Path("runs") / resolved_id
    if memory_dir:
        memory_path = Path(memory_dir)
    else:
        memory_path = default_memory_dir(out_path)
    return resolved_id, out_path, memory_path


def load_brief(mode: str, path=None) -> str:
    """Warm and cold read the product brief. Naive is one sentence and nothing else."""
    if mode == "naive":
        text = NAIVE_PROMPT_PATH.read_text(encoding="utf-8")
        if text.endswith("\n"):
            text = text[:-1]
        return text
    if mode in ("warm", "cold"):
        return Path(path or BRIEF_PATH).read_text(encoding="utf-8")
    raise ValueError(f"unknown mode {mode!r}")


def memory_policy(mode: str) -> tuple[bool, str]:
    """Return (use_memory, memory_mode) for warm, cold, or naive."""
    if mode == "warm":
        return True, "warm"
    if mode == "cold":
        return True, "cold"
    if mode == "naive":
        return False, "cold"
    raise ValueError(f"unknown mode {mode!r}")


def _build_model():
    # ModelClient reads XAI_API_KEY and raises before it opens a socket.
    return ModelClient()


def _call_runner(
    runner,
    *,
    brief: str,
    journeys: list[str],
    browser,
    model,
    trace_path: str,
    summary_path: str,
    run_id: str,
    live: bool,
    memory,
    memory_mode: str,
    use_memory: bool,
    coverage_rule=covered_journeys,
    account_brief=None,
    max_steps=None,
    focus=None,
    phases=None,
    history=None,
):
    signature = inspect.signature(runner)
    parameters = signature.parameters
    accepts_any_keyword = any(
        item.kind is inspect.Parameter.VAR_KEYWORD for item in parameters.values()
    )
    kwargs = {
        "browser": browser,
        "model": model,
        "trace_path": trace_path,
        "summary_path": summary_path,
        "run_id": run_id,
        "live": live,
    }
    optional = {
        "memory": memory,
        "memory_mode": memory_mode,
        "use_memory": use_memory,
        "naive": not use_memory,
        "coverage_rule": coverage_rule,
        "account_brief": account_brief,
        "max_steps": max_steps,
        "focus": focus,
    }
    if phases is not None:
        optional["phases"] = phases
    if history is not None:
        optional["history"] = history
    for name in optional:
        if accepts_any_keyword or name in parameters:
            kwargs[name] = optional[name]
    return runner(brief, journeys, **kwargs)


def execute(
    *,
    url: str = "http://localhost:8080",
    mode: str = "warm",
    run_id: str | None = None,
    memory_dir: str | Path | None = None,
    out: str | Path | None = None,
    live: bool = False,
    max_steps: int | None = None,
    focus: str | None = None,
    phases: tuple[str, ...] | None = None,
    target="plane",
    brief_path=None,
    journey=None,
    runner=None,
    model=None,
    browser=None,
    memory=None,
    resume=None,
):
    """Run one session. Inject runner, model, browser, or memory in tests.

    The model is built before the browser so a missing key never starts Chromium.
    """
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    resolved_id, out_path, memory_path = resolve_layout(run_id, out, memory_dir)
    if target not in ("plane", "twenty"):
        raise ValueError(f"unknown target {target}")
    default_brief = BRIEF_PATH if target == "plane" else ROOT / "targets/twenty/product-brief.md"
    brief = load_brief(mode, brief_path or default_brief).replace("http://localhost:8080", url.rstrip("/"))
    journeys = re.findall(r"^\d+\. \*\*(.+?)\.\*\*", brief.partition("## Journeys")[2], re.MULTILINE)
    if mode != "naive" and not journeys:
        raise ValueError("The brief needs numbered, bold journey names under ## Journeys")
    if journey:
        if journey not in journeys:
            raise ValueError(f"Journey missing from brief: {journey}")
        journeys = [journey]
    if target == "twenty" and mode != "naive" and not passwords(brief):
        raise ValueError("Supply the populated Twenty brief using --brief")
    account_brief = Path(brief_path or default_brief).read_text() if mode == "naive" else brief
    if target != "plane" and memory_dir is None:
        memory_path = memory_path / target
    client = model if model is not None else _build_model()
    use_memory, memory_mode = memory_policy(mode)
    out_path.mkdir(parents=True, exist_ok=True)
    if (out_path / "trace.jsonl").exists():
        raise ValueError(f"Run already exists at {out_path}; choose a fresh run directory")
    resume_history = None
    resume_path = Path(resume) if resume else None
    if resume_path is not None:
        resume_history = load_action_history(resume_path / "trace.jsonl")
        if not resume_history:
            raise ValueError(f"No action-phase steps in {resume_path / 'trace.jsonl'}")
        if phases is None:
            phases = ("adversarial", "review", "report")
    store = memory if memory is not None else MemoryStore(out_path / "cold-store" if mode == "cold" else memory_path)
    session = browser if browser is not None else BrowserSession(
        out_path,
        base_url=url,
        headless=True,
    )
    if browser is None:
        session.coverage_target = target
        session.screenshot_secrets = tuple(passwords(account_brief).values())
    trace_path = str(out_path / "trace.jsonl")
    summary_path = str(out_path / "summary.md")
    commit = source_commit()
    try:
        session.start("member")
        if resume_history:
            bootstrap_resume(session, resume_history, passwords(account_brief))
        result = _call_runner(
            loop_run if runner is None else runner,
            brief=brief,
            journeys=journeys,
            account_brief=account_brief,
            coverage_rule=covered_journeys if target == "plane" else covered_crm_journeys,
            browser=session,
            model=client,
            trace_path=trace_path,
            summary_path=summary_path,
            run_id=resolved_id,
            live=live,
            max_steps=max_steps,
            focus=focus,
            phases=phases,
            history=resume_history,
            memory=store,
            memory_mode=memory_mode,
            use_memory=use_memory,
        )
    finally:
        session.stop()
        extra = {}
        if resume_path is not None:
            extra["resumed_from"] = str(resume_path)
        stamp_run(out_path, mode=mode, target=target, git_commit=commit,
                  phases=list(phases) if phases else "all",
                  memory_dir=str(getattr(store, "root", "")) if use_memory else "",
                  **extra)
    return result


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the web testing agent unattended.")
    parser.add_argument("--url", default="http://localhost:8080")
    parser.add_argument("--mode", choices=MODES, default="warm")
    parser.add_argument("--target", choices=("plane", "twenty"), default="plane")
    parser.add_argument("--brief", type=Path)
    parser.add_argument("--journey", help="Limit a diagnostic pilot to one named journey")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--memory-dir", default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--max-steps", type=int, default=None)
    parser.add_argument("--focus", default=None)
    parser.add_argument("--phases", default=None,
                        help="Comma-separated subset of plan,explore,journey,adversarial,review,report for a quick pilot")
    parser.add_argument("--resume", type=Path,
                        help="Continue from a saved run's action trace. Default phases: adversarial,review,report")
    return parser.parse_args(argv)


def _report(result) -> None:
    print(f"run_id: {result.run_id}")
    print(f"stop_reason: {result.stop_reason}")
    print(f"steps: {result.steps}")
    print(f"trace: {result.trace_path}")
    print(f"summary: {result.summary_path}")


def main(argv: list[str] | None = None, **overrides) -> int:
    args = parse_args(argv)
    try:
        result = execute(
            url=args.url,
            mode=args.mode, target=args.target, brief_path=args.brief, journey=args.journey,
            run_id=args.run_id,
            memory_dir=args.memory_dir,
            out=args.out,
            live=args.live,
            max_steps=args.max_steps,
            focus=args.focus,
            phases=tuple(item.strip() for item in args.phases.split(",") if item.strip()) if args.phases else None,
            resume=args.resume,
            **overrides,
        )
    except MissingApiKeyError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_NO_KEY
    except Exception as exc:
        print(f"run failed: {exc}", file=sys.stderr)
        return EXIT_FAIL
    _report(result)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
