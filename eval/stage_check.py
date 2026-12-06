"""Print which phase gates a saved run already satisfies.

    python -m eval.stage_check runs/gate_cold_1

No model and no browser. Use this before a live slice so you only resume
the phase that is still open.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from agent.loop import runner
from agent.loop.coverage import covered_journeys
from agent.loop.twenty import covered_crm_journeys
from agent.run import BRIEF_PATH, ROOT
from eval.metrics import page_coverage
from eval.seed_hints import suggest


def check(run_dir: Path) -> dict:
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8")) if (run_dir / "run.json").is_file() else {}
    history = runner.load_action_history(run_dir / "trace.jsonl")
    origin = "http://localhost:8080"
    for row in history:
        url = str((row.get("observation") or {}).get("url") or "")
        if url.startswith(("http://", "https://")):
            origin = _origin(url)
            break
    journeys = run.get("journeys_defined") or []
    coverage = covered_crm_journeys if run.get("target") == "twenty" else covered_journeys
    brief_path = ROOT / "targets/twenty/product-brief.md" if run.get("target") == "twenty" else BRIEF_PATH
    brief = brief_path.read_text(encoding="utf-8") if brief_path.is_file() else ""
    report = runner.phase_report(
        history,
        journeys=journeys,
        brief=brief,
        coverage_rule=coverage,
        origin=origin,
    )
    report["run_id"] = run.get("run_id", run_dir.name)
    report["stop_reason"] = run.get("stop_reason", "")
    report["cost"] = run.get("cost")
    report["steps"] = len(history)
    report["seconds"] = run.get("seconds")
    report["page_coverage"] = page_coverage(report["pages_visited"], report["pages_discovered"])
    proposed = _read_json(run_dir / "proposed-findings.json") or []
    kept = _read_json(run_dir / "findings.json") or []
    replays = {item["id"]: item for item in (_read_json(run_dir / "replay-results.json") or [])}
    report["proposed"] = [
        {
            "id": item.get("id"),
            "title": item.get("title"),
            "verdict": (replays.get(item.get("id")) or {}).get("verdict", "not replayed"),
            "seed": suggest(item) or "",
        }
        for item in proposed
    ]
    report["kept"] = [item.get("id") for item in kept]
    return report


def render(report: dict) -> str:
    lines = [
        f"{report['run_id']}  steps={report['steps']}  cost={_money(report.get('cost'))}  "
        f"stop={report.get('stop_reason') or '-'}",
        "",
    ]
    for name, gate in report["gates"].items():
        if gate["ready"]:
            lines.append(f"{name:<12} ready")
        else:
            lines.append(f"{name:<12} open  {gate['missing']}")
    covered = report.get("covered_journeys") or []
    defined = report.get("journeys") or []
    lines.append(f"journeys     {len(covered)}/{len(defined) or 0}  {', '.join(covered) or '-'}")
    cov = report.get("page_coverage")
    lines.append(
        f"pages        {len(report['pages_visited'])}/{len(report['pages_discovered'])} "
        f"= {cov if cov is None else round(cov, 3)}"
    )
    if report.get("unopened"):
        lines.append("unopened     " + ", ".join(report["unopened"][:8]))
    lines.append("")
    if report.get("proposed"):
        lines.append("proposed")
        for item in report["proposed"]:
            seed = item["seed"] or "-"
            lines.append(f"  {item['verdict']:<13} {seed:<8} {item['id']}")
    else:
        lines.append("proposed     none")
    return "\n".join(lines) + "\n"


def _origin(url: str) -> str:
    from urllib.parse import urlsplit
    parsed = urlsplit(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _money(value) -> str:
    if value is None:
        return "-"
    return f"${float(value):.2f}"


def _read_json(path: Path):
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = check(args.run_dir)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(render(report), end="")
    ready = all(gate["ready"] for gate in report["gates"].values())
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
