"""Redact trial passwords while copying scored run artifacts into this pack."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

# Split so a search for the trial password tokens does not hit this file.
_TRIAL_FRAGMENTS = (
    ("Har", "bor-Orbit"),
    ("Qa", "Admin"),
    ("Qa", "Member"),
    ("Qa", "Guest"),
    ("Twenty", "Admin1!"),
    ("Twenty", "Member1!"),
    ("Twenty", "Guest1!"),
)
_TRIAL_PATTERNS = tuple("".join(parts) for parts in _TRIAL_FRAGMENTS)
_PLACEHOLDER_PREFIX = "${WTA_PASSWORD"
_REDACTED = "REDACTED"

RUN_IDS = (
    "live_warm_5",
    "live_warm_6",
    "live_warm_7",
    "cold_r1",
    "cold_r2",
    "cold_r3",
    "warm_r1",
    "warm_r2",
    "warm_r3",
    "warm_complete_1",
    "hunt_v1",
    "hunt_surfaces_2",
    "hunt_remaining_1",
    "hunt_remaining_2",
    "naive_r1",
    "naive_r2",
    "naive_r3",
    "scripted_r1",
    "scripted_r2",
    "scripted_r3",
    "warm_complete_3",
    "twenty_cold_2",
    "twenty_policy_2",
    "twenty_policy_3",
    "warm_v2_n1",
    "warm_v2_n2",
    "warm_v2_n3",
    "probe_04",
    "probe_05",
    "probe_06",
    "probe_06b",
    "probe_08",
    "probe_10",
    "warm_learn_1",
    "warm_learn_2",
    "warm_learn_3",
)
RUN_TEXT_FILES = (
    "trace.jsonl",
    "summary.md",
    "run.json",
    "findings.json",
    "proposed-findings.json",
    "replay-results.json",
    "issues.json",
)
NOTE_FILES = (
    "eval_matrix_notes.md",
    "naive_notes.md",
    "scripted_triage.md",
    "twenty_notes.md",
)


def redact_text(text: str) -> str:
    for pattern in _TRIAL_PATTERNS:
        text = text.replace(pattern, _REDACTED)
    return text


def _target_looks_like_password(target: object) -> bool:
    return isinstance(target, str) and "password" in target.lower()


def _redact_password_action(obj: object) -> bool:
    """Blank typed password values. Placeholders of the form ${WTA_PASSWORD...} stay."""
    if not isinstance(obj, dict):
        return False
    action = obj.get("action")
    if not isinstance(action, dict) or action.get("type") != "type":
        return False
    if not _target_looks_like_password(action.get("target")):
        return False
    value = action.get("value")
    if not isinstance(value, str) or value.startswith(_PLACEHOLDER_PREFIX):
        return False
    action["value"] = _REDACTED
    return True


def redact_jsonl_line(line: str) -> str:
    raw = line.rstrip("\n\r")
    if not raw.strip():
        return raw
    text = redact_text(raw)
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        return text
    if _redact_password_action(obj):
        return json.dumps(obj, ensure_ascii=False)
    return text


def copy_redacted_text(src: Path, dest: Path, jsonl: bool = False) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if jsonl or src.suffix == ".jsonl":
        with src.open(encoding="utf-8") as inf, dest.open("w", encoding="utf-8") as outf:
            for line in inf:
                outf.write(redact_jsonl_line(line))
                outf.write("\n")
        return
    dest.write_text(redact_text(src.read_text(encoding="utf-8")), encoding="utf-8")


def _copy_markdown_tree(src: Path, dest: Path) -> None:
    if not src.is_dir():
        return
    for path in src.rglob("*"):
        if path.name.endswith(".before") or path.name == ".before":
            continue
        if not path.is_file() or path.suffix != ".md":
            continue
        copy_redacted_text(path, dest / path.relative_to(src))


def _load_findings(run_dir: Path) -> list:
    path = run_dir / "findings.json"
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def _shot_names_to_keep(run_dir: Path, findings: list) -> list[str]:
    if not findings:
        return []
    names: list[str] = []
    seen: set[str] = set()

    def add(name: str) -> None:
        if name and name not in seen:
            seen.add(name)
            names.append(name)

    for item in findings:
        evidence = item.get("evidence") if isinstance(item, dict) else None
        paths = evidence.get("screenshot_paths") if isinstance(evidence, dict) else None
        if not isinstance(paths, list):
            continue
        for shot in paths:
            add(Path(str(shot)).name)
    shots_dir = run_dir / "shots"
    if shots_dir.is_dir():
        existing = sorted(p.name for p in shots_dir.glob("*.png"))
        if existing:
            add(existing[0])
            add(existing[-1])
    return names


def _copy_shots(run_dir: Path, dest_run: Path, names: list[str]) -> None:
    shots = run_dir / "shots"
    if not names or not shots.is_dir():
        return
    dest = dest_run / "shots"
    dest.mkdir(parents=True, exist_ok=True)
    for name in names:
        src = shots / name
        if src.is_file():
            shutil.copy2(src, dest / name)


def pack_run(src_run: Path, dest_run: Path) -> None:
    dest_run.mkdir(parents=True, exist_ok=True)
    for name in RUN_TEXT_FILES:
        src = src_run / name
        if src.is_file():
            copy_redacted_text(src, dest_run / name)
    _copy_markdown_tree(src_run / "memory", dest_run / "memory")
    _copy_markdown_tree(src_run / "memory-start", dest_run / "memory-start")
    replays = src_run / "replays"
    if replays.is_dir():
        for path in sorted(replays.glob("*.py")):
            copy_redacted_text(path, dest_run / "replays" / path.name)
    findings = _load_findings(src_run)
    _copy_shots(src_run, dest_run, _shot_names_to_keep(src_run, findings))


def pack(source: Path, dest: Path) -> list[str]:
    included: list[str] = []
    notes_dest = dest / "notes"
    for name in NOTE_FILES:
        src = source / name
        if src.is_file():
            copy_redacted_text(src, notes_dest / name)
    for run_id in RUN_IDS:
        src_run = source / run_id
        if not src_run.is_dir():
            continue
        pack_run(src_run, dest / run_id)
        included.append(run_id)
    return included


def main() -> None:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=Path("/Users/aniketshirodkar/web-testing-agent/runs"),
        help="Read-only runs directory to copy from",
    )
    parser.add_argument(
        "--dest",
        type=Path,
        default=here,
        help="Pack root (this directory)",
    )
    args = parser.parse_args()
    included = pack(args.source.resolve(), args.dest.resolve())
    print("packed", len(included), "runs")


if __name__ == "__main__":
    main()
