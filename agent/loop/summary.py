"""One-page QA summary. Written at the end of every run, including a budget stop."""

import os

SEVERITY_RANK = {"critical": 0, "major": 1, "minor": 2, "cosmetic": 3}

_STOP_DETAIL = {
    "completed": "The run finished every phase.",
    "budget": (
        "Stopped before a model call whose worst-case cost exceeded the "
        "remaining budget. No further model call was made."
    ),
    "max_steps": "Stopped because the step cap was reached.",
    "time_cap": "Stopped because the 40 minute time cap was reached.",
    "error": "Stopped because a step raised before the run could finish.",
}


def write_summary(
    path: str,
    *,
    run_id: str,
    brief: str,
    journeys: list[str],
    covered_journeys: list[str],
    phases_started: list[str],
    phases_completed: list[str],
    steps: int,
    findings: list[dict],
    cost_usd: float,
    budget_usd: float,
    budget_remaining_usd: float,
    stop_reason: str,
    next_tests: list[str],
    step_cap: int,
    worst_case_usd: float | None,
) -> str:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    partial = stop_reason != "completed"
    text = _render(
        run_id=run_id,
        brief=brief,
        journeys=journeys,
        covered_journeys=covered_journeys,
        phases_started=phases_started,
        phases_completed=phases_completed,
        steps=steps,
        findings=findings,
        cost_usd=cost_usd,
        budget_usd=budget_usd,
        budget_remaining_usd=budget_remaining_usd,
        stop_reason=stop_reason,
        next_tests=next_tests,
        step_cap=step_cap,
        worst_case_usd=worst_case_usd,
        partial=partial,
    )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def _render(
    *,
    run_id: str,
    brief: str,
    journeys: list[str],
    covered_journeys: list[str],
    phases_started: list[str],
    phases_completed: list[str],
    steps: int,
    findings: list[dict],
    cost_usd: float,
    budget_usd: float,
    budget_remaining_usd: float,
    stop_reason: str,
    next_tests: list[str],
    step_cap: int,
    worst_case_usd: float | None,
    partial: bool,
) -> str:
    covered = set(covered_journeys)
    missed = [journey for journey in journeys if journey not in covered]
    detail = _STOP_DETAIL.get(stop_reason, stop_reason)
    state = "partial" if partial else "complete"
    excerpt = " ".join((brief or "").split())
    if len(excerpt) > 240:
        excerpt = excerpt[:237] + "..."
    lines = [
        "# QA summary",
        "",
        f"- Run: `{run_id}`",
        f"- Stop: {stop_reason} ({state}). {detail}",
        f"- Steps: {steps} of cap {step_cap}",
        f"- Brief: {excerpt or '(none)'}",
        "",
        "## Coverage",
        "",
        f"- Phases started: {_csv(phases_started) or 'none'}",
        f"- Phases completed: {_csv(phases_completed) or 'none'}",
        f"- Journeys covered: {_csv(covered_journeys) or 'none'}",
        f"- Journeys not covered: {_csv(missed) or 'none'}",
        "",
        "## Top findings",
        "",
    ]
    top = sorted(
        findings,
        key=lambda item: (
            SEVERITY_RANK.get(item.get("severity"), 9),
            -float(item.get("confidence") or 0),
        ),
    )[:5]
    if not top:
        lines.append("None yet. Proposed findings are unconfirmed until replay exits non-zero.")
    else:
        lines.append(
            "Unconfirmed until each replay script exits non-zero on a restored app."
        )
        lines.append("")
        for index, finding in enumerate(top, start=1):
            title = _clip(finding.get("title") or finding.get("id") or "untitled", 120)
            severity = finding.get("severity") or "unknown"
            confidence = float(finding.get("confidence") or 0)
            lines.append(
                f"{index}. **{severity}** — {title} "
                f"(`{finding.get('id')}`, confidence {confidence:.2f}, "
                f"role {finding.get('role') or 'n/a'})"
            )
            lines.append(f"   - Expected: {_clip(finding.get('expected') or '', 180)}")
            lines.append(f"   - Actual: {_clip(finding.get('actual') or '', 180)}")
            script = finding.get("replay_script") or "(no replay script yet)"
            lines.append(f"   - Replay: `{script}`")
    estimate = "n/a" if worst_case_usd is None else f"${worst_case_usd:.6f}"
    lines.extend(
        [
            "",
            "## Cost",
            "",
            f"- Spent: ${cost_usd:.6f}",
            f"- Remaining: ${budget_remaining_usd:.6f}",
            f"- Cap: ${budget_usd:.2f}",
            f"- Worst-case estimate before the next call: {estimate}",
            "",
            "## What to test next",
            "",
        ]
    )
    shown = [item for item in next_tests if str(item).strip()][:8]
    if not shown:
        lines.append("- Nothing further was suggested.")
    else:
        for item in shown:
            lines.append(f"- {_clip(str(item), 200)}")
    lines.append("")
    return "\n".join(lines)


def _csv(items: list[str]) -> str:
    return ", ".join(items)


def _clip(text: str, limit: int) -> str:
    flat = " ".join(str(text).split())
    if len(flat) <= limit:
        return flat
    return flat[: limit - 3] + "..."
