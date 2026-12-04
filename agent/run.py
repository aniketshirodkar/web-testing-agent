"""Unattended entrypoint: python -m agent.run.

Reads the product brief (or the one-line naive prompt), opens one browser
session, and calls the loop runner. Does not print the brief or memory notes.
"""

from __future__ import annotations

import argparse
import inspect
import sys
import uuid
from pathlib import Path

from agent.browser import BrowserSession
from agent.loop.model import MissingApiKeyError, ModelClient
from agent.loop.runner import run as loop_run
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


def load_brief(mode: str) -> str:
    """Warm and cold read the product brief. Naive is one sentence and nothing else."""
    if mode == "naive":
        text = NAIVE_PROMPT_PATH.read_text(encoding="utf-8")
        if text.endswith("\n"):
            text = text[:-1]
        return text
    if mode in ("warm", "cold"):
        return BRIEF_PATH.read_text(encoding="utf-8")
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
    }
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
    runner=None,
    model=None,
    browser=None,
    memory=None,
):
    """Run one session. Inject runner, model, browser, or memory in tests.

    The model is built before the browser so a missing key never starts Chromium.
    """
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    resolved_id, out_path, memory_path = resolve_layout(run_id, out, memory_dir)
    client = model if model is not None else _build_model()
    brief = load_brief(mode).replace("http://localhost:8080", url.rstrip("/"))
    use_memory, memory_mode = memory_policy(mode)
    out_path.mkdir(parents=True, exist_ok=True)
    if (out_path / "trace.jsonl").exists():
        raise ValueError(f"Run already exists at {out_path}; choose a fresh run directory")
    store = memory if memory is not None else MemoryStore(out_path / "cold-store" if mode == "cold" else memory_path)
    session = browser if browser is not None else BrowserSession(
        out_path,
        base_url=url,
        headless=True,
    )
    trace_path = str(out_path / "trace.jsonl")
    summary_path = str(out_path / "summary.md")
    try:
        session.start("member")
        return _call_runner(
            loop_run if runner is None else runner,
            brief=brief,
            journeys=[] if mode == "naive" else list(JOURNEYS),
            browser=session,
            model=client,
            trace_path=trace_path,
            summary_path=summary_path,
            run_id=resolved_id,
            live=live,
            memory=store,
            memory_mode=memory_mode,
            use_memory=use_memory,
        )
    finally:
        session.stop()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the web testing agent unattended.")
    parser.add_argument("--url", default="http://localhost:8080")
    parser.add_argument("--mode", choices=MODES, default="warm")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--memory-dir", default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument("--live", action="store_true")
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
            mode=args.mode,
            run_id=args.run_id,
            memory_dir=args.memory_dir,
            out=args.out,
            live=args.live,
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
