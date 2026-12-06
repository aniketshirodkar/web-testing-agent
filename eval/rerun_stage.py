"""Re-run the post-browser stages of a finished run from its saved trace.

    python -m eval.rerun_stage runs/clean_cold_2 --from review
    python -m eval.rerun_stage runs/clean_cold_2 --from replay
    python -m eval.rerun_stage runs/clean_cold_2 --from review --no-replay

review: one review model call on the saved trace, then the automatic checks,
then the replay gate. replay: reuse the run's proposed-findings.json and only
run the replay gate. --no-replay stops before the gate, so Plane need not be up.
Writes to <run>/stage-<timestamp>/ and never touches the run's own files.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from agent.credentials import passwords, redact
from agent.findings.model import Finding
from agent.loop import runner
from agent.memory import MemoryStore
from agent.run import BRIEF_PATH
from eval.seed_hints import suggest


def _history(run_dir: Path) -> list[dict]:
    rows = [json.loads(line) for line in (run_dir / "trace.jsonl").read_text().splitlines() if line.strip()]
    return [row for row in rows if row.get("phase") in runner.ACTION_PHASES]


def _memory_text(run_dir: Path, run: dict) -> str:
    start = run_dir / "memory-start"
    if run.get("mode") != "warm" or not start.is_dir():
        return ""
    loaded = MemoryStore(start).load("warm", "both")
    return loaded if isinstance(loaded, str) else ""


def review(run_dir: Path, history, brief, journeys, memory_text, model) -> tuple[list[Finding], dict]:
    messages = runner._messages("review", "review", brief, journeys, history, memory_text)
    response = model.complete(messages, purpose="review", timeout=300)
    try:
        payload = runner._parse_json(response.content)
    except (ValueError, json.JSONDecodeError):
        payload = {}
    findings, _, _ = runner._take_findings(payload)
    cost = {"model": response.model, "cost_usd": response.cost_usd, "latency_ms": response.latency_ms}
    return findings, cost


def add_automatic(findings: list[Finding], history) -> list[Finding]:
    cited = {step for item in findings for step in item.evidence.trace_step_ids}
    seen = {item.id for item in findings}
    for item in runner._propose_double_submit(history) + runner._propose_unlabeled_required(history):
        if item.id in seen or cited.intersection(item.evidence.trace_step_ids):
            continue
        findings.append(item)
        seen.add(item.id)
    return findings


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--from", dest="start", choices=("review", "replay"), default="review")
    parser.add_argument("--no-replay", action="store_true")
    parser.add_argument("--url", default="http://localhost:8080")
    parser.add_argument("--brief", type=Path, default=BRIEF_PATH)
    args = parser.parse_args(argv)

    run_dir = args.run_dir
    run = json.loads((run_dir / "run.json").read_text())
    raw_brief = args.brief.read_text().replace("http://localhost:8080", args.url.rstrip("/"))
    secrets = passwords(raw_brief)
    brief = redact(raw_brief, secrets)
    history = _history(run_dir)
    out = run_dir / f"stage-{datetime.now():%Y%m%d-%H%M%S}"
    out.mkdir()

    cost = None
    if args.start == "review":
        from agent.loop.model import ModelClient
        findings, cost = review(run_dir, history, brief, run.get("journeys_defined") or [],
                                _memory_text(run_dir, run), ModelClient())
        findings = add_automatic(findings, history)
    else:
        findings = [Finding.from_dict(item) for item in json.loads((run_dir / "proposed-findings.json").read_text())]
    (out / "proposed-findings.json").write_text(json.dumps([f.to_dict() for f in findings], indent=2) + "\n")

    verdicts = []
    kept = []
    if not args.no_replay:
        started = time.monotonic()
        kept, verdicts = runner._keep_findings(findings, out, history, args.url, started + 1800,
                                               time.monotonic, secrets)
        (out / "findings.json").write_text(json.dumps([f.to_dict() for f in kept], indent=2) + "\n")
        (out / "replay-results.json").write_text(json.dumps(verdicts, indent=2) + "\n")

    by_id = {row["id"]: row for row in verdicts}
    print(f"{run_dir.name} -> {out.name}" + (f"  review ${cost['cost_usd']:.4f}" if cost else ""))
    for finding in findings:
        verdict = by_id.get(finding.id, {}).get("verdict", "not replayed")
        reason = by_id.get(finding.id, {}).get("reason", "")
        hint = suggest(finding.to_dict()) or "-"
        print(f"  {verdict:<12} {hint:<8} {finding.id[:48]:<48} {reason[:40]}")
    if verdicts:
        seeds = sorted({suggest(f.to_dict()) for f in kept} - {""})
        print(f"  kept {len(kept)}/{len(findings)}; seed hints on kept: {', '.join(seeds) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
