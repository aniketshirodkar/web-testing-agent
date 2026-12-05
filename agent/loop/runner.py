"""Run the contract phases against a browser and a model.

Does not import agent.browser or agent.trace. Tests pass a fake browser
and a fake model. A live model is never called from here unless the
caller passes a ModelClient that has XAI_API_KEY.
"""

import json
import os
import re
import time
import urllib.error
import urllib.parse
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from agent.credentials import account_rows, browser_action, passwords, redact
from agent.findings.a11y import merge_unlabeled_project_name_findings, snapshot_has_unlabeled_project_name
from agent.findings.gate import replay_diagnostic
from agent.findings.replay import InvalidReplay, make_replay
from agent.findings.model import Finding
from agent.loop.coverage import covered_journeys
from agent.loop.model import ModelResponse, conservative_worst_case_usd, model_for_purpose
from agent.loop.shape import (
    ACTION_TYPES,
    BUDGET_CAP_USD,
    PHASES,
    TIME_CAP_S,
    blank_observation,
    trace_step,
)
from agent.loop.summary import write_summary
from agent.loop.trace import TraceWriter

DEFAULT_MAX_STEPS = 40
# Higher than the test default. Budget and the 40 minute cap still bind.
REAL_RUN_MAX_STEPS = 200
# hunt_remaining_1 spent 90 adversarial steps, hit max_steps, and never reviewed.
REVIEW_RESERVE_STEPS = 2
ADVERSARIAL_STEP_CAP = 24

ACTION_PHASES = ("plan", "explore", "journey", "adversarial")
_KNOWN_ROLES = ("admin", "member", "guest")
_JOURNEY_ROLES = {
    "sign in": ("admin", "member", "guest"),
    "create a project": ("admin",),
    "create and update a work item": ("member",),
    "comment": ("member",),
    "add a work item to a cycle": ("member",),
    "guest is denied a change": ("guest",),
}
_DEFAULT_BASE_URL = "http://localhost:8080"

_PHASE_NOTE = {
    "plan": "Use this one turn to state the plan in intent. Return none or open the starting page.",
    "explore": (
        "Open the app and click the primary sidebar once each, including Your work. "
        "In Apollo open Pages and project Settings or Automations. "
        "type none only after those surfaces have been opened."
    ),
    "journey": (
        "Walk the brief's journeys through the visible UI. Sign in as admin, member, and guest before "
        "other journeys. After switch_role the new session is blank: sign in until the workspace loads. "
        "Do not switch_role on /welcome or a sign-in URL. "
        "Use the Apollo project from the brief for cycles and guest checks; a newly "
        "created project may have cycles off. After editing a title, press Enter or click Save so the "
        "change is stored. Reopen the list or item to confirm saved changes. "
        "After adding a comment, refresh the work item once and check whether the comment duplicated. "
        "As guest, navigate to /browse/{IDENTIFIER}-{seq} (for example /qa/browse/APOLLO-2/) by changing "
        "only the sequence on a browse URL, and see whether another record opens. "
        "/issues/APOLLO-2/ is the wrong path for that check. "
        "On Cycle 1, complete one work item and read completed vs total counts. "
        "Use none only after every listed journey has been attempted, including guest."
    ),
    "adversarial": (
        "If this role's page is blank or a sign-in screen, sign in first. Then do all of these before none: "
        "back, refresh, new_tab or switch_tab (second tab). On the work-item list, open New work item, "
        "fill a title, and click the same Save control twice (not Create project). Open project "
        "Automations and type a clearly invalid numeric value (for example months = -1) into the months "
        "textbox or spinbutton, not the button that reads 0 months."
    ),
    "review": "Write findings from the history. type must be none.",
    "report": "Name what to test next. type must be none.",
}

_ACTION_SYSTEM = (
    "You are a black-box QA agent. Reply with one JSON object only, no markdown. "
    'Shape: {"type","target","value","intent"}. '
    "type is one of: click, type, select, navigate, back, refresh, new_tab, "
    "switch_tab, switch_role, wait, none. "
    "target is the accessible name, the quoted text in the snapshot (Email, Continue). "
    'A snapshot line such as button "Continue" or textbox "Email" is also accepted. '
    "css=<selector> is allowed. switch_role target is admin, member, or guest. "
    "For a password field copy the password reference from the account row verbatim. "
    "value is text to type or an option to select. "
    "Use empty strings when a field is unused. "
    "intent is one short sentence. "
    "Use none when this phase is finished."
)

_REVIEW_SYSTEM = (
    "You are reviewing a QA run. Reply with one JSON object only. "
    '{"type":"none","target":"","value":"","intent":"...","findings":[...]} '
    "Look for broken behavior, wrong data, console and network errors, dead ends, "
    "confusing copy, accessibility, layout, slow pages, and basic security hygiene. "
    "If any step has console_errors, failed_requests with status 500, a 404 after a click, "
    "an unlabeled required field, a guest write that persisted, a guest "
    "/browse/{IDENTIFIER}-{seq} URL that opened another record, a duplicated comment after "
    "refresh, two rows created from one Save, or a cycle completed count higher than the "
    "number of done items, file a finding. "
    "A guest /browse/{IDENTIFIER}-{seq} URL (for example /qa/browse/APOLLO-2/) that shows "
    "another work item's title is an authorization finding. A 404 or Work item does not "
    "exist on /issues/APOLLO-2/ is a bad path, not that leak; do not file it as the guest "
    "sequence check. "
    "network_posts lists successful same-origin POST/PUT creates on /issues or /work-items. "
    "Two such creates from consecutive Save clicks, or two creates with the same title in a "
    "short window, means double-click Save created two work items; file that too. "
    "alerts lists earlier console, 5xx, 404, and duplicate-create steps that may have left the recent history window; file those too. "
    "Each finding has id, title, severity (critical|major|minor|cosmetic), "
    "category, role, account_email, steps, expected, actual, evidence, "
    "replay_script, and confidence from 0 to 1. "
    "steps are numbered and start from a fresh session, not from the current page. "
    "evidence has screenshot_paths, console, network, and trace_step_ids. "
    'replay_script is a JSON string encoding {"steps":[1,2],"field":"console_errors","contains":"exact observed symptom"}. '
    "Select successful recorded UI steps starting at fresh browser navigation, including sign-in. "
    "End on the evidence step. Use accessibility_summary, console_errors, failed_requests, or network_posts."
)

_BROWSER_PROTOCOL = (
    'Browser interface: return JSON with type, target, value and intent. '
    'Supported operations: click, type, select, navigate, back, refresh, new_tab, switch_tab, switch_role, wait. '
    'target is the quoted accessible name from the snapshot (Email, Continue). '
    'To finish return type none and findings with id, title, severity, category, role, account_email, steps, '
    'expected, actual, evidence, confidence and replay_script. Evidence includes trace_step_ids. '
    'replay_script encodes JSON {steps:[step numbers],field:"accessibility_summary|console_errors|failed_requests|network_posts",'
    'contains:"observed symptom"}.'
)

_REPORT_SYSTEM = (
    "You are closing a QA run. Reply with one JSON object only. "
    '{"type":"none","target":"","value":"","intent":"...","what_to_test_next":["..."]} '
    "what_to_test_next is a short list of journeys or risks still worth running. "
    "Optionally include memory_notes, each with layer (app or policy), title, body, and trace_step_ids. "
    "Describe a UI lesson supported by the cited steps. Keep policy transferable. Omit credentials and personal data."
)


@dataclass
class RunResult:
    run_id: str
    trace_path: str
    summary_path: str
    steps: int
    findings: list
    cost_usd: float
    budget_remaining_usd: float
    budget_usd: float
    stop_reason: str
    phases_started: list[str] = field(default_factory=list)
    phases_completed: list[str] = field(default_factory=list)


def run(
    brief: str,
    journeys: list[str],
    *,
    browser,
    model,
    trace_path: str,
    summary_path: str,
    max_steps: int | None = None,
    budget_usd: float = BUDGET_CAP_USD,
    time_cap_s: float = TIME_CAP_S,
    worst_case_cost: float | Callable[[], float] | None = None,
    run_id: str | None = None,
    live: bool = False,
    clock: Callable[[], float] | None = None,
    memory=None,
    memory_mode: str = "warm",
    use_memory: bool = True,
    coverage_rule=covered_journeys,
    account_brief=None,
    naive: bool = False,
    phase_gates: bool = True,
    focus: str | None = None,
) -> RunResult:
    """Walk plan, explore, journey, adversarial, review, report.

    Stops before a model call whose worst-case cost would exceed the
    remaining budget. Always writes a QA summary, including on that stop.
    max_steps defaults to 40. live=True raises it, still inside the time cap.
    memory, when set, is snapshotted with begin_run. Warm memory is placed
    in the prompt unless use_memory is false or memory_mode is cold.
    """
    if max_steps is None:
        max_steps = REAL_RUN_MAX_STEPS if live else DEFAULT_MAX_STEPS
    if max_steps < 0:
        raise ValueError("max_steps must be >= 0")
    focus_text = " ".join((focus or "").split())
    budget = min(float(budget_usd), BUDGET_CAP_USD)
    if budget < 0:
        raise ValueError("budget_usd must be >= 0")
    time_cap = min(float(time_cap_s), TIME_CAP_S)
    if clock is None:
        clock = time.monotonic

    secrets = passwords(account_brief or brief)
    brief = redact(brief, secrets)
    journeys = [str(item) for item in journeys]
    run_id = run_id or uuid.uuid4().hex
    writer = TraceWriter(trace_path)
    findings: list[Finding] = []
    history: list[dict] = []
    next_tests: list[str] = []
    phases_started: list[str] = []
    phases_completed: list[str] = []
    spent = 0.0
    step_count = 0
    phase_index = 0
    stop_reason = "completed"
    last_projection: float | None = None
    started = clock()
    error: Exception | None = None
    memory_text = ""
    memory_started = False
    active_role = _observed_role(browser, "")

    phases = ("explore",) if naive else PHASES
    directory = Path(trace_path).parent
    if naive:
        for snapshot in ("memory", "memory-start"):
            (directory / snapshot).mkdir(exist_ok=True)
    if memory is not None and use_memory:
        if memory_mode == "warm":
            memory.snapshot(directory / "memory-start")
        else:
            (directory / "memory-start").mkdir(exist_ok=True)
        memory.begin_run()
        memory_started = True
        if use_memory and memory_mode == "warm":
            loaded = memory.load("warm", "both")
            memory_text = loaded if isinstance(loaded, str) else ""

    try:
        while phase_index < len(phases):
            phase = phases[phase_index]
            if step_count >= max_steps:
                stop_reason = "max_steps"
                break
            if clock() - started >= time_cap:
                stop_reason = "time_cap"
                break
            if (
                phase in ("journey", "adversarial")
                and (max_steps - step_count) <= REVIEW_RESERVE_STEPS
                and any(item not in ACTION_PHASES for item in phases[phase_index:])
            ):
                while phase_index < len(phases) and phases[phase_index] in ACTION_PHASES:
                    phase_index += 1
                continue
            if (
                phase == "adversarial"
                and sum(1 for row in history if row.get("phase") == "adversarial")
                >= ADVERSARIAL_STEP_CAP
            ):
                phase_index += 1
                continue
            purpose = _purpose(phase)
            messages = _messages(
                purpose, phase, brief, journeys, history, memory_text, focus=focus_text
            )
            if phase == "journey":
                verified = coverage_rule(journeys, history, _base_url(browser), brief)
                messages.append({"role": "system", "content": json.dumps({
                    "verified_journeys": verified,
                    "still_to_verify": [j for j in journeys if j not in verified],
                    "readback": "For project creation, choose a unique name, save, then reopen or refresh "
                                "the project list to confirm that exact name." if "Create a project" in journeys else "",
                    "instruction": "After saving, reopen the list or record and check its persisted value. "
                                   "On a missing control, inspect the current snapshot and try another visible control "
                                   "or move to the next journey and report the obstacle. "
                                   "Use Apollo for cycles and guest checks. After a title edit, press Enter or Save. "
                                   "Do not type none until admin, member, and guest have each signed in and opened the app.",
                })})
            if naive:
                messages = [
                    {"role": "system", "content": _BROWSER_PROTOCOL},
                    {"role": "user", "content": brief},
                    {"role": "system", "content": json.dumps({
                        "browser_url": _base_url(browser),
                        "test_accounts": [{"role": role, "email": email, "password": "${" + key + "}"}
                                          for role, email, key, _ in account_rows(account_brief or brief)],
                        "observations": [_compact(row) for row in history[-10:]],
                    })},
                ]
            prompt_characters = sum(len(item["content"].encode("utf-8")) + 64 for item in messages) + 256
            projected = _project(worst_case_cost, prompt_characters)
            last_projection = projected
            remaining = max(0.0, budget - spent)
            if projected > remaining:
                stop_reason = "budget"
                break
            if phase not in phases_started:
                phases_started.append(phase)
            cap = 300.0 if purpose in ("review", "report") else 120.0
            timeout = max(1.0, min(cap, time_cap - (clock() - started)))
            try:
                response = model.complete(messages, purpose=purpose, timeout=timeout)
            except (TimeoutError, urllib.error.URLError):
                if purpose not in ("review", "report"):
                    raise
                response = ModelResponse(
                    content='{"type":"none","target":"","value":"","intent":"model call timed out"}',
                    model=model_for_purpose(purpose),
                    input_tokens=0,
                    cached_input_tokens=0,
                    output_tokens=0,
                    cost_usd=0.0,
                    latency_ms=int(timeout * 1000),
                )
            if not isinstance(response, ModelResponse):
                response = _coerce_response(response)
            cost = max(0.0, float(response.cost_usd))
            spent += cost
            remaining = max(0.0, budget - spent)
            step_count += 1
            record, advance, new_findings, reported_next, active_role = _apply_response(
                response=response,
                phase=phase,
                browser=browser,
                run_id=run_id,
                step=step_count,
                budget_remaining=remaining,
                role=active_role, history=history, secrets=secrets,
                journeys=journeys,
                phase_gates=phase_gates,
            )
            record = redact(record, secrets)
            if phase == "plan":
                advance = True
            findings.extend(new_findings)
            if reported_next:
                next_tests = reported_next
            writer.append(record)
            history.append(record)
            if advance:
                phases_completed.append(phase)
                phase_index += 1
    except Exception as exc:
        error = exc
        if stop_reason == "completed":
            stop_reason = "error"
        raise
    finally:
        if error is not None and stop_reason == "completed":
            stop_reason = "error"
        findings = merge_unlabeled_project_name_findings(findings, history)
        extra = _propose_double_submit(history)
        seen_ids = {item.id for item in findings}
        findings.extend(item for item in extra if item.id not in seen_ids)
        proposed = [item.to_dict() for item in findings]
        findings, verdicts = _keep_findings(findings, directory, history, _base_url(browser), started + time_cap, clock, secrets)
        if clock() - started >= time_cap and stop_reason == "completed":
            stop_reason = "time_cap"
        covered = coverage_rule(journeys, history, _base_url(browser), brief)
        metadata = {"run_id": run_id, "journeys_defined": journeys, "journeys_completed": covered,
                    "seconds": clock() - started, "cost": spent, "stop_reason": stop_reason,
                    "budget_usd": budget, "time_cap_s": time_cap, "step_cap": max_steps,
                    "pages_visited": sorted({r["observation"]["url"] for r in history
                                             if r["observation"].get("url", "").startswith(("http://", "https://"))})}
        for filename, data in (
            ("run.json", metadata),
            ("proposed-findings.json", proposed),
            ("findings.json", [f.to_dict() for f in findings]),
            ("replay-results.json", verdicts),
        ):
            (directory / filename).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        upcoming = _next_tests(journeys, covered, next_tests, stop_reason)
        phase_costs, model_costs = _cost_rollups(history)
        write_summary(
            summary_path,
            run_id=run_id,
            brief=brief,
            journeys=journeys,
            covered_journeys=covered,
            phases_started=list(phases_started),
            phases_completed=list(phases_completed),
            steps=step_count,
            findings=[item.to_dict() for item in findings],
            cost_usd=spent,
            budget_usd=budget,
            budget_remaining_usd=max(0.0, budget - spent),
            stop_reason=stop_reason,
            next_tests=upcoming,
            step_cap=max_steps,
            worst_case_usd=last_projection,
            cost_by_phase=phase_costs,
            cost_by_model=model_costs,
        )
        if memory_started:
            _retain(memory, history, covered, _base_url(browser), brief)
            if (directory / "memory").resolve() != Path(memory.root).resolve():
                memory.snapshot(directory / "memory")
            _write_memory_diff(memory, trace_path)

    return RunResult(
        run_id=run_id,
        trace_path=trace_path,
        summary_path=summary_path,
        steps=step_count,
        findings=findings,
        cost_usd=spent,
        budget_remaining_usd=max(0.0, budget - spent),
        budget_usd=budget,
        stop_reason=stop_reason,
        phases_started=phases_started,
        phases_completed=phases_completed,
    )


def _purpose(phase: str) -> str:
    if phase in ACTION_PHASES:
        return "action"
    if phase == "review":
        return "review"
    return "report"


def _project(worst_case_cost: float | Callable[[], float] | None, prompt_characters: int) -> float:
    if worst_case_cost is None:
        return conservative_worst_case_usd(prompt_characters)
    if callable(worst_case_cost):
        return float(worst_case_cost())
    return float(worst_case_cost)


def _is_symptom_row(row) -> bool:
    obs = row.get("observation") or {}
    if obs.get("console_errors") or obs.get("failed_requests"):
        return True
    if len(_create_posts(obs)) >= 1:
        return True
    text = str(obs.get("accessibility_summary") or "")
    if snapshot_has_unlabeled_project_name(text):
        return True
    if any(token in text for token in ("Oops!", "cannot be found", "Saving...")):
        return True
    return _guest_browse_idor([row])


def _review_window(history: list[dict]) -> list[dict]:
    """Keep recent steps plus earlier 404/console/5xx evidence that scrolled out."""
    tail = history[-80:]
    seen = {id(row) for row in tail}
    pinned = [row for row in history if id(row) not in seen and _is_symptom_row(row)]
    merged = pinned[-40:] + tail
    by_step = {}
    for row in merged:
        number = row.get("step")
        if number is not None:
            by_step[number] = row
    return [by_step[key] for key in sorted(by_step)]


def _symptom_alerts(history: list[dict]) -> list[dict]:
    alerts = []
    for row in history:
        if not _is_symptom_row(row):
            continue
        obs = row.get("observation") or {}
        alerts.append({
            "step": row.get("step"),
            "role": row.get("role") or "",
            "url": obs.get("url"),
            "console_errors": list(obs.get("console_errors") or [])[:2],
            "failed_requests": list(obs.get("failed_requests") or [])[:2],
            **({"network_posts": list(obs.get("network_posts") or [])[:4]} if obs.get("network_posts") else {}),
        })
    return alerts[:40]


def _messages(
    purpose: str,
    phase: str,
    brief: str,
    journeys: list[str],
    history: list[dict],
    memory_text: str,
    focus: str = "",
) -> list[dict]:
    if purpose == "review":
        system = _REVIEW_SYSTEM
        window = _review_window(history)
    elif purpose == "report":
        system = _REPORT_SYSTEM
        window = history[-80:]
    else:
        system = _ACTION_SYSTEM
        window = history[-10:]
    payload = {
        "phase": phase,
        "phase_note": _phase_note(phase, focus),
        "brief": brief,
        "journeys": journeys,
        "memory": memory_text,
        "history": [_compact(item) for item in window],
    }
    if purpose == "review":
        payload["alerts"] = _symptom_alerts(history)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=str)},
    ]


def _compact(record: dict) -> dict:
    observation = record["observation"]
    compact = {
        "step": record["step"],
        "phase": record["phase"],
        "role": record.get("role") or "",
        "intent": record["intent"],
        "action": record["action"],
        "url": observation.get("url"),
        "status": observation.get("status"),
        "screenshot": observation.get("screenshot"),
        "accessibility_summary": observation.get("accessibility_summary", ""),
        "console_errors": list(observation.get("console_errors") or [])[:5],
        "failed_requests": list(observation.get("failed_requests") or [])[:5],
        "outcome": record["outcome"],
        "finding_ids": record["finding_ids"],
    }
    posts = list(observation.get("network_posts") or [])[:5]
    if posts:
        compact["network_posts"] = posts
    if observation.get("driver_error"):
        compact["driver_error"] = observation["driver_error"]
    duration = observation.get("duration_ms")
    if isinstance(duration, (int, float)) and not isinstance(duration, bool):
        compact["duration_ms"] = duration
    return compact


def _coerce_response(response) -> ModelResponse:
    return ModelResponse(
        content=str(getattr(response, "content", "")),
        model=str(getattr(response, "model", "")),
        input_tokens=int(getattr(response, "input_tokens", 0) or 0),
        cached_input_tokens=int(getattr(response, "cached_input_tokens", 0) or 0),
        output_tokens=int(getattr(response, "output_tokens", 0) or 0),
        cost_usd=float(getattr(response, "cost_usd", 0) or 0),
        latency_ms=int(getattr(response, "latency_ms", 0) or 0),
    )


def _url_still_on_sign_in(history) -> bool:
    if not history:
        return False
    url = ((history[-1].get("observation") or {}).get("url") or "").lower()
    return any(part in url for part in ("sign-in", "signin", "/welcome", "/accounts"))


def _role_reached_app(row) -> bool:
    if row.get("outcome") != "ok":
        return False
    url = str((row.get("observation") or {}).get("url") or "").casefold()
    if not url.startswith(("http://", "https://")):
        return False
    return not any(part in url for part in ("sign-in", "signin", "/welcome", "/accounts"))


def _is_invalid_numeric(value) -> bool:
    text = str(value or "").strip()
    try:
        number = float(text)
    except (TypeError, ValueError):
        return False
    return number < 0


def _phase_note(phase: str, focus: str = "") -> str:
    note = _PHASE_NOTE[phase]
    if focus and phase in ("explore", "journey", "adversarial"):
        return note + " Focus: " + focus
    return note


def _journey_key(name: str) -> str:
    return str(name or "").casefold().rstrip(".")


def _roles_for_journeys(journeys) -> tuple[str, ...]:
    needed: list[str] = []
    seen = set()
    for name in journeys or ():
        for role in _JOURNEY_ROLES.get(_journey_key(name), ()):
            if role not in seen:
                seen.add(role)
                needed.append(role)
    return tuple(needed) or _KNOWN_ROLES


def _observation_url(row) -> str:
    return str((row.get("observation") or {}).get("url") or "").casefold()


def _work_item_surface(row) -> bool:
    url = _observation_url(row)
    return any(part in url for part in ("/issues", "work-item", "/browse/"))


_BROWSE_OTHER_SEQ = re.compile(r"/browse/[A-Za-z0-9]+-(?!1(?:\D|$))\d+", re.I)
_MISSING_ITEM = ("does not exist", "not authorized", "cannot be found", "oops!")


def _guest_browse_navigate_url(row) -> str:
    """Observation URL when a guest navigated to /browse/{IDENTIFIER}-{seq} other than -1."""
    if row.get("role") != "guest" or row.get("outcome") != "ok":
        return ""
    action = row.get("action") or {}
    if action.get("type") != "navigate":
        return ""
    blob = str(action.get("target") or "") + " " + str((row.get("observation") or {}).get("url") or "")
    if not _BROWSE_OTHER_SEQ.search(blob):
        return ""
    return str((row.get("observation") or {}).get("url") or "")


def _guest_rewrote_item_id(history) -> bool:
    """Guest attempted the browse sequence check (not /issues/{IDENTIFIER}-{seq}/)."""
    return any(_guest_browse_navigate_url(row) for row in history)


def _guest_browse_idor(history) -> bool:
    """Guest /browse/{IDENTIFIER}-{seq} opened another record, not a missing-item page."""
    for row in history:
        url = _guest_browse_navigate_url(row)
        if "/browse/" not in url.casefold():
            continue
        text = str((row.get("observation") or {}).get("accessibility_summary") or "").casefold()
        if any(token in text for token in _MISSING_ITEM):
            continue
        if "work item title" in text:
            return True
    return False


def _completed_cycle_item(history) -> bool:
    for row in history:
        if row.get("outcome") != "ok":
            continue
        if "cycle" not in _observation_url(row):
            continue
        action = row.get("action") or {}
        if action.get("type") not in ("click", "select", "type"):
            continue
        blob = str(action.get("target") or "") + " " + str(action.get("value") or "")
        if re.search(r"\b(done|complet)", blob, re.I):
            return True
    return False


def _typed_invalid_in_field(row) -> bool:
    action = row.get("action") or {}
    if action.get("type") != "type" or not _is_invalid_numeric(action.get("value")):
        return False
    target = str(action.get("target") or "").casefold()
    if "button" in target or "0 months" in target:
        return False
    return True


def _doubled_work_item_save(rows) -> bool:
    clicks = [row for row in rows if row["action"]["type"] == "click"]
    for left, right in zip(clicks, clicks[1:]):
        target = str(left["action"].get("target") or "")
        if (
            target
            and target == right["action"].get("target")
            and "save" in target.casefold()
            and _work_item_surface(left)
            and _work_item_surface(right)
        ):
            return True
    return False


def _doubled_any_save(rows) -> bool:
    clicks = [row["action"].get("target") for row in rows if row["action"]["type"] == "click"]
    return any(
        left and left == right and "save" in str(left).casefold()
        for left, right in zip(clicks, clicks[1:])
    )


def _phase_none_blocked(phase: str, history: list, role: str, journeys) -> str:
    names = {_journey_key(item) for item in (journeys or ())}
    if phase == "journey" and journeys:
        needed = _roles_for_journeys(journeys)
        reached = {row.get("role") for row in history if _role_reached_app(row)}
        missing_roles = [name for name in needed if name not in reached]
        if missing_roles:
            return "Stay in journey until these roles have signed in and opened the app: " + ", ".join(missing_roles)
        extra = []
        if any("guest" in name for name in names) and not _guest_rewrote_item_id(history):
            extra.append("guest navigate to /browse/{IDENTIFIER}-{seq} (for example /qa/browse/APOLLO-2/)")
        if any("cycle" in name for name in names) and not _completed_cycle_item(history):
            extra.append("complete a cycle work item and read completed vs total")
        if extra:
            return "Stay in journey until you do: " + ", ".join(extra) + "."
    if phase == "adversarial":
        rows = [
            row for row in history
            if row.get("phase") == "adversarial" and row.get("outcome") == "ok"
        ]
        types = {row["action"]["type"] for row in rows}
        work_item_listed = any("work item" in name for name in names)
        doubled_save = (
            _doubled_work_item_save(rows) if work_item_listed else _doubled_any_save(rows)
        )
        typed_invalid = any(_typed_invalid_in_field(row) for row in rows)
        missing = []
        if "refresh" not in types:
            missing.append("refresh")
        if "new_tab" not in types and "switch_tab" not in types:
            missing.append("new_tab")
        if not doubled_save:
            missing.append(
                "double-click Save on a new work item" if work_item_listed else "double-click Save"
            )
        if "back" not in types:
            missing.append("back")
        if not typed_invalid:
            missing.append("type an invalid numeric value into a textbox")
        if missing:
            return "Stay in adversarial until you do: " + ", ".join(missing) + "."
    return ""


def _repeat_failure(action, history, role):
    if action["type"] not in ("click", "select", "type") or len(history) < 2:
        return False
    recent = history[-2:]
    def name(target):
        match = re.fullmatch(r'-?\s*\w+\s+"([^"]+)"', target.strip())
        return (match.group(1) if match else target).strip().casefold()
    return (recent[0]["observation"].get("url") == recent[1]["observation"].get("url")
            and all(row["role"] == role and row["outcome"] in ("browser_error", "control_blocked")
                    and name(row["action"]["target"]) == name(action["target"]) for row in recent))


def _apply_response(
    *,
    response: ModelResponse,
    phase: str,
    browser,
    run_id: str,
    step: int,
    budget_remaining: float,
    role: str,
    history, secrets,
    journeys=(),
    phase_gates: bool = True,
):
    model_call = {
        "model": response.model,
        "input_tokens": response.input_tokens,
        "cached_input_tokens": response.cached_input_tokens,
        "output_tokens": response.output_tokens,
        "cost_usd": response.cost_usd,
        "latency_ms": response.latency_ms,
    }
    try:
        payload = redact(_parse_json(response.content), secrets)
    except (ValueError, json.JSONDecodeError):
        payload = None
    if not isinstance(payload, dict) or "type" not in payload:
        snippet = (response.content or "").replace("\n", " ")[:180]
        current = _observed_role(browser, role)
        record = trace_step(
            run_id=run_id,
            step=step,
            ts=_now(),
            phase=phase,
            intent="model response was not action JSON",
            action={"type": "none", "target": "", "value": snippet},
            observation=blank_observation(),
            model_call=model_call,
            budget_remaining_usd=budget_remaining,
            outcome="parse_error",
            finding_ids=[],
            role=current,
        )
        return record, False, [], None, current

    action = {
        "type": "" if payload.get("type") is None else str(payload.get("type")),
        "target": "" if payload.get("target") is None else str(payload.get("target")),
        "value": "" if payload.get("value") is None else str(payload.get("value")),
    }
    intent = "" if payload.get("intent") is None else str(payload.get("intent"))
    new_findings, finding_ids, finding_error = _take_findings(payload)
    reported_next = _take_next(payload)
    if action["type"] == "none":
        blocked = phase_gates and _phase_none_blocked(phase, history, role, journeys)
        if blocked:
            observation = dict((history[-1]["observation"] if history else blank_observation()),
                               journey_events=[],
                               driver_error=blocked)
            outcome = "phase_blocked"
        else:
            observation = blank_observation()
            outcome = "phase_done"
    elif _repeat_failure(action, history, role):
        # Use the most recent state and record explicitly that no input was sent.
        observation = dict(history[-1]["observation"], journey_events=[],
                           driver_error="Control blocked after two failed attempts. Choose another control or journey.")
        outcome = "control_blocked"
    elif action["type"] == "switch_role" and _url_still_on_sign_in(history):
        observation = dict((history[-1]["observation"] if history else blank_observation()),
                           journey_events=[],
                           driver_error="Finish sign-in before switch_role.")
        outcome = "control_blocked"
    else:
        try:
            observation = browser.do(browser_action(action, secrets))
            # switch_role is a real action. Other unknown types still go to
            # the browser and stay invalid_action, as the adversarial step does.
            outcome = "ok" if action["type"] in ACTION_TYPES else "invalid_action"
        except Exception as exc:
            try:
                observation = browser.observe()
            except Exception:
                observation = blank_observation()
            observation["driver_error"] = str(exc)
            outcome = "browser_error"
    if finding_error and not finding_ids and outcome in ("ok", "phase_done"):
        outcome = "invalid_finding"
    fallback = role
    if outcome == "ok" and action["type"] == "switch_role" and action["target"] in _KNOWN_ROLES:
        fallback = action["target"]
    current = _observed_role(browser, fallback)
    record = trace_step(
        run_id=run_id,
        step=step,
        ts=_now(),
        phase=phase,
        intent=intent,
        action=action,
        observation=observation,
        model_call=model_call,
        budget_remaining_usd=budget_remaining,
        outcome=outcome,
        finding_ids=finding_ids,
        role=current,
    )
    if phase == "report" and isinstance(payload.get("memory_notes"), list):
        record["memory_notes"] = payload["memory_notes"][:4]
    completed = payload.get("journey_completed")
    if isinstance(completed, str) and completed:
        record["journey_completed"] = completed
    advance = (action["type"] == "none" and outcome == "phase_done") or (
        outcome == "control_blocked" and history and history[-1]["outcome"] == "control_blocked"
    )
    return record, advance, new_findings, reported_next, current


def _parse_json(content: str) -> dict:
    text = (content or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise
        data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("model JSON must be an object")
    return data


def _take_findings(payload: dict):
    if "findings" not in payload or payload["findings"] is None:
        return [], [], False
    raw_findings = payload["findings"]
    if not isinstance(raw_findings, list):
        return [], [], True
    kept = []
    ids = []
    error = False
    for raw in raw_findings:
        try:
            finding = Finding.from_dict(raw)
        except (TypeError, ValueError):
            error = True
            continue
        kept.append(finding)
        ids.append(finding.id)
    return kept, ids, error


def _take_next(payload: dict) -> list[str] | None:
    raw = payload.get("what_to_test_next")
    if raw is None:
        return None
    if isinstance(raw, str):
        return [raw] if raw.strip() else []
    if isinstance(raw, list):
        return [str(item) for item in raw if str(item).strip()]
    return None


def _observed_role(browser, fallback: str) -> str:
    reported = getattr(browser, "role", None)
    if isinstance(reported, str) and reported in _KNOWN_ROLES:
        return reported
    if isinstance(fallback, str) and fallback in _KNOWN_ROLES:
        return fallback
    return ""


def _base_url(browser) -> str:
    reported = getattr(browser, "base_url", None)
    if isinstance(reported, str) and reported.strip():
        return reported.strip()
    return _DEFAULT_BASE_URL


def _next_tests(journeys, covered, model_next, stop_reason) -> list[str]:
    covered_set = set(covered)
    missed = [journey for journey in journeys if journey not in covered_set]
    if stop_reason == "completed" and model_next:
        return model_next[:8]
    items = list(missed)
    for item in model_next or []:
        if item not in items:
            items.append(item)
    if not items:
        items.append("No further journeys were left open by this run.")
    return items[:8]


def _cost_rollups(history: list[dict]) -> tuple[list[tuple[str, float]], list[tuple[str, float]]]:
    phase_totals: dict[str, float] = {}
    phase_order: list[str] = []
    model_totals: dict[str, float] = {}
    model_order: list[str] = []
    for record in history:
        call = record.get("model_call") or {}
        cost = float(call.get("cost_usd") or 0)
        phase = str(record.get("phase") or "")
        model_name = str(call.get("model") or "")
        if phase not in phase_totals:
            phase_totals[phase] = 0.0
            phase_order.append(phase)
        phase_totals[phase] += cost
        if model_name not in model_totals:
            model_totals[model_name] = 0.0
            model_order.append(model_name)
        model_totals[model_name] += cost
    return (
        [(name, phase_totals[name]) for name in phase_order],
        [(name, model_totals[name]) for name in model_order],
    )


_CREATE_POST_RE = re.compile(r"/issues|/work-items", re.I)
_DOUBLE_SUBMIT_WINDOW = 8
_DOUBLE_SUBMIT_ID = "double-click-save-creates-two-work-items"


def _is_save_click(row) -> bool:
    action = row.get("action") or {}
    return (
        row.get("outcome") == "ok"
        and action.get("type") == "click"
        and "save" in str(action.get("target") or "").casefold()
    )


def _create_posts(observation) -> list[dict]:
    posts = []
    for item in (observation or {}).get("network_posts") or []:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "")
        method = str(item.get("method") or "POST").upper()
        try:
            status = int(item.get("status") or 0)
        except (TypeError, ValueError):
            status = 0
        if method in {"POST", "PUT"} and _CREATE_POST_RE.search(url) and status in (200, 201):
            posts.append({"url": url, "status": status, "method": method})
    return posts


def _posted_names(observation) -> list[str]:
    names = []
    for event in (observation or {}).get("journey_events") or []:
        if not isinstance(event, dict):
            continue
        if str(event.get("method") or "").upper() not in {"POST", "PUT"}:
            continue
        name = (event.get("changes") or {}).get("name")
        if isinstance(name, str) and name.strip():
            names.append(name.strip())
    return names


def _typed_title(history, end_index: int) -> str:
    start = max(0, end_index - _DOUBLE_SUBMIT_WINDOW)
    for row in reversed(history[start:end_index + 1]):
        action = row.get("action") or {}
        if action.get("type") != "type":
            continue
        target = str(action.get("target") or "").casefold()
        if "title" not in target and "name" not in target:
            continue
        value = str(action.get("value") or "").strip()
        if value:
            return value
    return ""


def _title_repeats(observation, title: str) -> bool:
    if not title:
        return False
    text = str((observation or {}).get("accessibility_summary") or "")
    return text.count(title) >= 2


def _double_submit_hit(history):
    """Rows, create POSTs, and title when double-click Save created two work items."""
    if not history:
        return None
    saves = [
        (index, row)
        for index, row in enumerate(history)
        if _is_save_click(row) and _work_item_surface(row)
    ]
    for (index, row), (next_index, other) in zip(saves, saves[1:]):
        if next_index - index > 3:
            continue
        posts = _create_posts(row.get("observation")) + _create_posts(other.get("observation"))
        title = _typed_title(history, next_index)
        if len(posts) >= 2 or _title_repeats(other.get("observation"), title):
            return [row, other] if row is not other else [row], posts, title
    for index, row in enumerate(history):
        posts = _create_posts(row.get("observation"))
        title = _typed_title(history, index)
        if len(posts) >= 2 and (_is_save_click(row) or _work_item_surface(row)):
            return [row], posts, title
    for start in range(len(history)):
        window = history[start:start + _DOUBLE_SUBMIT_WINDOW]
        posts = []
        names = []
        for row in window:
            posts.extend(_create_posts(row.get("observation")))
            names.extend(_posted_names(row.get("observation")))
        same_name = next((name for name in names if names.count(name) >= 2), "")
        if len(posts) >= 2 and same_name:
            rows = [
                row for row in window
                if _create_posts(row.get("observation")) or _posted_names(row.get("observation"))
            ]
            if rows:
                return rows[:4], posts, same_name
    return None


def _step_ids(rows) -> list[int]:
    ids = []
    for row in rows:
        number = row.get("step")
        if isinstance(number, int) and number not in ids:
            ids.append(number)
    return ids


def _propose_double_submit(history) -> list:
    hit = _double_submit_hit(history)
    if hit is None:
        return []
    rows, posts, title = hit
    ids = _step_ids(rows)
    if not ids:
        return []
    last = rows[-1]
    role = str(last.get("role") or "member") or "member"
    email = ""
    for row in history:
        action = row.get("action") or {}
        if action.get("type") != "type":
            continue
        if "email" not in str(action.get("target") or "").casefold():
            continue
        if str(row.get("role") or "").casefold() == role.casefold():
            email = str(action.get("value") or "")
    match = "/issues/"
    for post in posts:
        url = str(post.get("url") or "")
        if "/work-items" in url.casefold():
            match = "/work-items"
            break
        if "/issues" in url.casefold():
            match = "/issues/"
            break
    field = "network_posts" if posts else "accessibility_summary"
    contains = match if posts else (title or "Save")
    shots = []
    for row in rows:
        shot = (row.get("observation") or {}).get("screenshot")
        if shot and shot not in shots:
            shots.append(shot)
    actual = (
        "Consecutive Save clicks on New work item sent %s successful create requests%s."
        % (len(posts), (" for %r" % title) if title else "")
    )
    if not posts and title:
        actual = "Two work items named %r appeared after clicking Save twice." % title
    plan = {
        "steps": ids,
        "field": field,
        "contains": contains,
        "unique_title": True,
    }
    if title:
        plan["duplicate_title"] = title
    return [
        Finding.from_dict(
            {
                "id": _DOUBLE_SUBMIT_ID,
                "title": "Double-click Save created two work items",
                "severity": "major",
                "category": "idempotency",
                "role": role,
                "account_email": email,
                "steps": [
                    "Open a fresh session",
                    "Sign in",
                    "Open New work item",
                    "Fill a title",
                    "Click the same Save control twice",
                ],
                "expected": "One Save click creates one work item. A second click while the request is in flight must not create another row.",
                "actual": actual,
                "evidence": {
                    "screenshot_paths": shots,
                    "console": [],
                    "network": [str(item) for item in posts],
                    "trace_step_ids": ids,
                },
                "replay_script": json.dumps(plan),
                "confidence": 0.9,
            }
        )
    ]


def _keep_findings(findings, directory, history, base_url, deadline, clock, secrets=None):
    kept = []
    verdicts = []
    seen = set()
    for finding in findings:
        verdict = "inconclusive"
        key = tuple(" ".join(value.casefold().split()) for value in
                    (finding.title, finding.category, finding.actual))
        reason = "run_deadline"
        if key in seen:
            verdict, reason = "duplicate", "matches_confirmed_finding"
        elif clock() < deadline:
            try:
                _fill_replay_plan(finding, history)
                path = make_replay(finding, history, base_url, directory / "replays")
            except InvalidReplay as exc:
                reason = str(exc)
            else:
                verdict, reason = replay_diagnostic(path, timeout=min(60, deadline - clock()),
                                                    credentials=secrets)
                if verdict == "reproduced":
                    seen.add(key)
                    finding.replay_script = str(path.relative_to(directory))
                    kept.append(finding)
        verdicts.append({"id": finding.id, "verdict": verdict, "reason": reason})
    return kept, verdicts


def _fill_replay_plan(finding, history) -> None:
    try:
        plan = json.loads(finding.replay_script)
    except (TypeError, ValueError, json.JSONDecodeError):
        plan = None
    if isinstance(plan, dict) and plan.get("steps") and plan.get("field") and plan.get("contains"):
        evid = [i for i in finding.evidence.trace_step_ids if type(i) is int]
        steps = [i for i in plan["steps"] if type(i) is int]
        if evid and (not steps or steps[-1] not in evid):
            last = evid[-1]
            steps = [i for i in steps if i < last]
            steps.append(last)
            plan["steps"] = steps
            finding.replay_script = json.dumps(plan)
        return
    ids = [item for item in finding.evidence.trace_step_ids if isinstance(item, int)]
    if not ids or ids[-1] < 1 or ids[-1] > len(history):
        return
    observation = history[ids[-1] - 1]["observation"]
    field, match = None, None
    if finding.evidence.console:
        field = "console_errors"
        errors = observation.get("console_errors") or []
        haystack = str(errors)
        match = next((item for item in finding.evidence.console if item in haystack), None)
        if match is None and errors:
            match = errors[0]
    elif finding.evidence.network:
        posts = observation.get("network_posts") or []
        if posts:
            field = "network_posts"
            haystack = str(posts)
        else:
            field = "failed_requests"
            haystack = str(observation.get("failed_requests") or "")
        match = next((item for item in finding.evidence.network if item in haystack), None)
    else:
        field = "accessibility_summary"
        text = str(observation.get("accessibility_summary") or "")
        actual = (finding.actual or "").strip()
        match = actual if actual and actual in text else (text[:48] if text else None)
    if field and match:
        finding.replay_script = json.dumps({"steps": ids, "field": field, "contains": match})


def _retain(memory, history, covered, base_url, brief):
    routes = set()
    origin = urllib.parse.urlsplit(base_url)
    for row in history:
        obs = row["observation"]
        url = urllib.parse.urlsplit(obs.get("url") or "")
        if (row["outcome"] == "ok" and (url.scheme, url.netloc) == (origin.scheme, origin.netloc)
                and obs.get("accessibility_summary") and obs.get("status") in (None, 200)):
            routes.add(url.path or "/")
    if routes:
        body = "Observed UI paths:\n" + "\n".join("- " + route for route in sorted(routes)[:30])
        if covered:
            body += "\nVerified journeys: " + ", ".join(covered)
        if body not in memory.load("warm", "app"):
            try:
                memory.save_note("app", "Observed pages and completed journeys", body)
            except ValueError:
                pass
    evidence = {row["step"] for row in history if row["outcome"] == "ok"}
    sensitive = {cell.strip() for line in brief.splitlines() if "@" in line
                 for cell in line.strip("|").split("|")[1:3] if cell.strip()}
    for note in history[-1].get("memory_notes", []) if history else []:
        if not isinstance(note, dict) or note.get("layer") not in ("app", "policy"):
            continue
        ids = note.get("trace_step_ids")
        if not isinstance(ids, list) or not ids or any(type(i) is not int or i not in evidence for i in ids):
            continue
        title, body = note.get("title"), note.get("body")
        if not isinstance(title, str) or not isinstance(body, str):
            continue
        if len(title) > 90 or len(body) > 800 or any(secret in title + body for secret in sensitive):
            continue
        layer = note["layer"]
        if body not in memory.load("warm", layer):
            try:
                memory.save_note(layer, title, body)
            except ValueError:
                continue


def _write_memory_diff(memory, trace_path: str) -> None:
    diff = memory.diff_since_start()
    if not isinstance(diff, str) or diff.strip() == "":
        return
    directory = os.path.dirname(trace_path) or "."
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, "memory.diff")
    text = diff if diff.endswith("\n") else diff + "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
