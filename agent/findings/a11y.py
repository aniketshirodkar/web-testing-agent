"""Deterministic accessibility checks on recorded snapshots.

Review does not have to notice a placeholder-only required name field.
Playwright's aria snapshot uses placeholder as the accessible name, so a
Create project textbox often appears as textbox "Project name" with no
nested /placeholder child. That is not a persistent label.
"""

from __future__ import annotations

import json
import re

from agent.findings.model import Evidence, Finding

FINDING_ID = "unlabeled-required-project-name"
FINDING_TITLE = "Create project required name field is unlabeled"
FINDING_ACTUAL = (
    "The Create project name textbox has no accessible name beyond its placeholder."
)
FINDING_EXPECTED = (
    "The required project name control has a persistent accessible name "
    "(a label, aria-label, or labelledby), not only a placeholder."
)

_NAME_ALIASES = frozenset({
    "name",
    "project name",
    "enter name",
    "enter a name",
    "enter project name",
    "enter a project name",
})
_SKIP_NAME = ("id", "description", "search", "email", "password", "comment")
_DIALOG_CREATE = re.compile(r'^\s*-\s*dialog(?:\s+"(?P<title>[^"]*)")?', re.I)
_TEXTBOX = re.compile(
    r'^(?P<indent>\s*)-\s*textbox(?:\s+"(?P<name>[^"]*)")?(?:\s+\[(?P<states>[^\]]*)\])?'
    r'(?::\s*(?P<value>.*))?\s*$',
    re.I,
)
_PLACEHOLDER = re.compile(
    r'^(?P<indent>\s*)-\s*/placeholder:\s*(?P<text>.+?)\s*$',
    re.I,
)
_CREATE_OPENERS = frozenset({
    "create new project",
    "add project",
    "new project",
})


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _create_dialog_title(title: str) -> bool:
    folded = (title or "").casefold()
    return "create project" in folded or "new project" in folded


def unlabeled_project_name_hits(summary: str) -> list[str]:
    """Snapshot lines for a name/project-name textbox with no persistent name."""
    text = str(summary or "")
    if not text.strip():
        return []
    hits: list[str] = []
    lines = text.splitlines()
    in_dialog = False
    dialog_indent = -1
    for index, line in enumerate(lines):
        indent = _indent(line)
        if in_dialog and indent <= dialog_indent:
            in_dialog = False
        dialog = _DIALOG_CREATE.match(line)
        if dialog:
            title = dialog.group("title") or ""
            if _create_dialog_title(title):
                in_dialog = True
                dialog_indent = indent
                continue
        if not in_dialog:
            continue
        box = _TEXTBOX.match(line)
        if not box:
            continue
        name = (box.group("name") or "").strip()
        placeholder = ""
        if index + 1 < len(lines):
            child = _PLACEHOLDER.match(lines[index + 1])
            if child and _indent(lines[index + 1]) > indent:
                placeholder = (child.group("text") or "").strip()
        if _is_placeholder_only_name(name, placeholder):
            hits.append(line.strip())
    return hits


def _is_placeholder_only_name(name: str, placeholder: str) -> bool:
    folded_name = name.casefold()
    folded_placeholder = placeholder.casefold()
    if any(token in folded_name for token in _SKIP_NAME if token != "name"):
        return False
    if any(token in folded_placeholder for token in _SKIP_NAME if token != "name"):
        return False
    name_like = folded_name in _NAME_ALIASES or folded_placeholder in _NAME_ALIASES
    if not name and not placeholder:
        return True
    if not name and folded_placeholder in _NAME_ALIASES:
        return True
    if not name_like:
        return False
    if placeholder:
        # A nested /placeholder child means Playwright already had a distinct
        # accessible name; that is a labeled control.
        return False
    return True


def snapshot_has_unlabeled_project_name(summary: str) -> bool:
    return bool(unlabeled_project_name_hits(summary))


def _dedupe_key(title: str, actual: str) -> tuple[str, str]:
    return (
        " ".join(str(title or "").casefold().split()),
        " ".join(str(actual or "").casefold().split()),
    )


def _row_step(row: dict) -> int | None:
    step = row.get("step")
    return step if type(step) is int else None


def _is_create_opener(target: str) -> bool:
    return str(target or "").casefold() in _CREATE_OPENERS


def _signin_step_ids(history: list[dict], before: int | None = None) -> list[int]:
    """Last complete Email / Continue / Password / workspace sequence at or before `before`."""
    sequences: list[list[int]] = []
    admin_sequences: list[list[int]] = []
    collected: list[int] = []
    navigate: int | None = None
    email_value = ""
    for row in history:
        step = _row_step(row)
        if step is None or row.get("outcome") != "ok":
            continue
        if before is not None and step > before:
            break
        action = row.get("action") or {}
        kind = action.get("type")
        target = str(action.get("target") or "").casefold()
        if kind == "navigate":
            navigate = step
            continue
        if kind == "type" and "email" in target:
            collected = ([navigate] if navigate is not None else []) + [step]
            email_value = str(action.get("value") or "")
            continue
        if not collected:
            continue
        if kind == "click" and "continue" in target:
            collected.append(step)
        elif len(collected) >= 2 and kind == "type" and "password" in target:
            collected.append(step)
        elif len(collected) >= 3 and kind == "click" and "workspace" in target:
            collected.append(step)
            finished = [item for item in collected if type(item) is int]
            sequences.append(finished)
            if "admin@" in email_value.casefold() or str(row.get("role") or "").casefold() == "admin":
                admin_sequences.append(finished)
            collected = []
            email_value = ""
    if admin_sequences:
        return admin_sequences[-1]
    return sequences[-1] if sequences else []


def _opener_step(history: list[dict], evidence_step: int) -> int | None:
    found = None
    for row in history:
        step = _row_step(row)
        if step is None or step > evidence_step:
            break
        action = row.get("action") or {}
        if action.get("type") == "click" and _is_create_opener(str(action.get("target") or "")):
            found = step
    return found


def _account_email(history: list[dict], evidence_step: int) -> str:
    email = "admin@example.com"
    for row in history:
        step = _row_step(row)
        if step is None or step > evidence_step:
            break
        action = row.get("action") or {}
        if action.get("type") != "type":
            continue
        if "email" not in str(action.get("target") or "").casefold():
            continue
        value = str(action.get("value") or "").strip()
        if value:
            email = value
            if "admin@" in value.casefold():
                return value
    return email


def propose_unlabeled_project_name(history: list[dict]) -> list[Finding]:
    """One finding when a recorded snapshot shows the unlabeled create-project name."""
    evidence_row = None
    match = ""
    for row in history:
        if not isinstance(row, dict):
            continue
        obs = row.get("observation") or {}
        hits = unlabeled_project_name_hits(str(obs.get("accessibility_summary") or ""))
        if not hits:
            continue
        evidence_row = row
        match = hits[0]
        break
    if evidence_row is None or not match:
        return []
    step = _row_step(evidence_row)
    if step is None:
        return []
    opener = _opener_step(history, step)
    ids = list(_signin_step_ids(history, before=step))
    if opener is not None:
        ids.append(opener)
    ids.append(step)
    steps = sorted({i for i in ids if type(i) is int and i >= 1})
    if step not in steps:
        steps.append(step)
        steps.sort()
    email = _account_email(history, step)
    shot = str((evidence_row.get("observation") or {}).get("screenshot") or "")
    plan = {
        "steps": steps,
        "field": "accessibility_summary",
        "contains": match,
    }
    return [
        Finding(
            id=FINDING_ID,
            title=FINDING_TITLE,
            severity="major",
            category="accessibility",
            role="admin",
            account_email=email,
            steps=[
                "Open a fresh session at the app origin",
                f"Sign in as {email}",
                "Open Create project",
                "Inspect the required project name textbox accessible name",
            ],
            expected=FINDING_EXPECTED,
            actual=FINDING_ACTUAL,
            evidence=Evidence(
                screenshot_paths=[shot] if shot else [],
                console=[],
                network=[],
                trace_step_ids=[step],
            ),
            replay_script=json.dumps(plan),
            confidence=0.95,
        )
    ]


def merge_unlabeled_project_name_findings(findings: list, history: list[dict]) -> list:
    """Append scanner proposals unless review already filed the same title/actual."""
    existing = list(findings or [])
    seen = {_dedupe_key(item.title, item.actual) for item in existing}
    for proposal in propose_unlabeled_project_name(history):
        key = _dedupe_key(proposal.title, proposal.actual)
        if key in seen:
            continue
        existing.append(proposal)
        seen.add(key)
    return existing
