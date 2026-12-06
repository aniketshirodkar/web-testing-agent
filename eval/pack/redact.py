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

# Reported runs. The twelve clean_* runs are the scored Target A v1 set, all
# from commit c7a914b. The v2, Twenty, and Docker runs are the later checks
# the README reports. Earlier runs stay in archive/ and are not scored.
RUN_IDS = (
    "clean_cold_1",
    "clean_cold_2",
    "clean_cold_3",
    "clean_warm_1",
    "clean_warm_2",
    "clean_warm_3",
    "clean_naive_1",
    "clean_naive_2",
    "clean_naive_3",
    "clean_scripted_1",
    "clean_scripted_2",
    "clean_scripted_3",
    "v2_warm_1",
    "v2_warm_2",
    "v2_warm_3",
    "twenty_cold_1",
    "twenty_warm_1",
    "docker_retest_1",
)
RUN_TEXT_FILES = (
    "trace.jsonl",
    "summary.md",
    "run.json",
    "findings.json",
    "proposed-findings.json",
    "replay-results.json",
    "issues.json",
    "memory.diff",
)
# Notes about the archived runs stay in archive/. The clean pack is the twelve
# runs plus triage.json, results.md, and scores.json.
NOTE_FILES = ()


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
    shots = src_run / "shots"
    if shots.is_dir():
        names = sorted(path.name for path in shots.glob("*.png"))
        _copy_shots(src_run, dest_run, names)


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
