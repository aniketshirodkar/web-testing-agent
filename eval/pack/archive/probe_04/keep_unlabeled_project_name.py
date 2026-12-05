"""Build the unlabeled create-project name finding from the packed probe_04 trace.

Does not talk to Plane. Another agent owns live replay.

Live replay after restore:
  PYTHONPATH=. /Users/aniketshirodkar/web-testing-agent/.venv/bin/python -I \\
    eval/pack/probe_04/replays/unlabeled-required-project-name.py
Exit 42 keeps the symptom, 0 means it is gone, 2 is inconclusive.
Do not run agent.run --live from this worktree.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parent
ROOT = PACK.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.findings.a11y import propose_unlabeled_project_name  # noqa: E402
from agent.findings.replay import make_replay  # noqa: E402


def load_history(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def main() -> int:
    trace = PACK / "trace.jsonl"
    if not trace.is_file():
        print("missing packed trace", trace, file=sys.stderr)
        return 2
    history = load_history(trace)
    findings = propose_unlabeled_project_name(history)
    if not findings:
        print("packed probe_04 snapshot did not propose an unlabeled name finding", file=sys.stderr)
        return 1
    finding = findings[0]
    sidecar = PACK / "unlabeled-required-project-name.json"
    sidecar.write_text(json.dumps(finding.to_dict(), indent=2) + "\n", encoding="utf-8")
    replay_dir = PACK / "replays"
    path = make_replay(finding, history, "http://localhost:8080", replay_dir)
    print("wrote", sidecar)
    print("wrote", path)
    print("replay (live Plane, after restore): python -I", path)
    print("keep on exit 42; do not run agent.run --live here")
    return 0


if __name__ == "__main__":
    sys.exit(main())
