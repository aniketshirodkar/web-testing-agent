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
from agent.findings.gate import replay_diagnostic
from agent.findings.replay import InvalidReplay, make_replay
from agent.findings.model import Finding
from agent.loop.coverage import covered_journeys
from agent.loop.model import ModelRefusal, ModelResponse, conservative_worst_case_usd, model_for_purpose
from agent.loop.shape import (
    ACTION_TYPES,
    BUDGET_CAP_USD,
    PHASES,
    TIME_CAP_S,
    TRACE_KEYS,
    blank_observation,
    trace_step,
)
from agent.loop.summary import _unopened_pages, write_summary
from agent.loop.trace import TraceWriter

DEFAULT_MAX_STEPS = 40
# Higher than the test default. Budget and the 40 minute cap still bind.
REAL_RUN_MAX_STEPS = 200
# hunt_remaining_1 spent 90 adversarial steps, hit max_steps, and never reviewed.
REVIEW_RESERVE_STEPS = 2
ADVERSARIAL_STEP_CAP = 24
EXPLORE_MIN_PAGES = 6
EXPLORE_GATE_STEPS = 30
# Naive is the same budget and browser, not a three-step drive-by.
NAIVE_MIN_STEPS = 40
# Permission-denial journeys are findings when they fail, so they are not
# required to leave the journey phase.
JOURNEY_COVERAGE_GATE = True
SLOW_PAGE_MS = 3000
_NUMERIC_FIELD = re.compile(
    r"number|count|estimate|hour|day|qty|quantity|size|limit|"
    r"max|min|percent|duration|interval|age|week|amount",
    re.I,
)
_STATUS_FIELD = re.compile(r"state|status|done|complete|progress", re.I)
_LIST_SURFACE = re.compile(
    r"cycle|module|issue|board|backlog|list|project|record|order",
    re.I,
)
_ROLE_RANK = {"admin": 2, "member": 1, "guest": 0}
_PRIVILEGE_CONTROL = re.compile(
    r"invite|invitation|share|member|people|access|permission|admin|settings",
    re.I,
)

ACTION_PHASES = ("plan", "explore", "journey", "adversarial")
_KNOWN_ROLES = ("admin", "member", "guest")
_DEFAULT_BASE_URL = "http://localhost:8080"

_PHASE_NOTE = {
    "plan": "Use this one turn to state the plan in intent. Return none or open the starting page.",
    "explore": (
        "Open the app and visit each primary navigation entry once. Inside the data the brief names, "
        "open each secondary page and settings area you can find, including numeric settings. "
        "Memory may describe an older build, so revisit the navigation anyway. Notes are hypotheses "
        "to re-check, not a reason to skip a page. type none only after the main navigation has been visited."
    ),
    "journey": (
        "Walk the brief's journeys through the visible UI as the roles the brief names. Sign in as every "
        "listed role before other journeys. After switch_role the new session is blank: sign in until the "
        "app loads. Do not switch_role on a sign-in URL. "
        "Use the existing data the brief describes. After saving, reopen the list or record to confirm the "
        "saved value. After creating or editing something, refresh once and check that it shows exactly "
        "once with the saved value. Where the brief says a role cannot do something, try it as that role "
        "on every surface that offers it, then reload to see whether it persisted. "
        "After changing a record's state, reopen the parent list or grouping that shows counts "
        "and check the totals still match the items shown. "
        "Use none only after every listed journey has been attempted as each role it names."
    ),
    "adversarial": (
        "If this role's page is blank or a sign-in screen, sign in first. Then do all of these before none: "
        "back, refresh, new_tab or switch_tab (second tab). Open a create form, fill it, and "
        "double_click its submit control. Type a negative number into a numeric field (count, "
        "estimate, amount, duration), not a title or name, and submit. As the lowest-privilege role, "
        "click Invite, Share, Members, or Settings if those controls exist. After changing a state or "
        "status, reopen the parent list or grouping that shows counts, not the same detail page. "
        "To confirm the app enforces its own permission rules, first open a record as a stronger role, "
        "then switch_role to the lowest-privilege account, sign in, and navigate to that URL with only "
        "its id changed to a neighbouring value (4 to 3 or 5, not a distant id)."
    ),
    "review": "Write findings from the history. type must be none.",
    "report": "Name what to test next. type must be none.",
}

_AUTHORIZED = (
    "You are a QA tester on a local test instance that its owner set up for this test. The brief's test "
    "accounts are provided for you, and every check here, including permission checks between those "
    "accounts, is authorized and expected. "
)

_ACTION_SYSTEM = (
    _AUTHORIZED +
    "You are a black-box QA agent. Reply with one JSON object only, no markdown. "
    'Shape: {"type","target","value","intent"}. '
    "type is one of: click, double_click, type, select, navigate, back, refresh, new_tab, "
    "switch_tab, switch_role, wait, none. "
    "double_click clicks one control twice in a single gesture, as an impatient user does. "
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
    _AUTHORIZED +
    "You are reviewing a QA run. Reply with one JSON object only. "
    '{"type":"none","target":"","value":"","intent":"...","findings":[...]} '
    "Look for broken behavior, wrong data, console and network errors, dead ends, "
    "confusing copy, accessibility, layout, slow pages, and basic security hygiene. "
    "Compare what you saw with the brief. A role doing something the brief forbids, a record a role "
    "should not see opening after an id change, data that does not survive a reload or appears twice, "
    "totals that disagree with the items shown, invalid input that is accepted and stored, a 4xx or 5xx "
    "after a normal UI action, and an error page reached from the app's own navigation are findings. "
    "A 404 for a URL you guessed is not a finding unless the app itself links there. "
    "network_posts lists successful same-origin POST/PUT requests from that step. "
    "unlabeled_controls lists visible form fields with no programmatic label; a placeholder is not a label. "
    "duration_ms is page load time; over 3000 ms on a same-origin navigation is slow. "
    "security_gaps lists missing document security headers. "
    "layout_issues lists clipped text and an empty document title. "
    "alerts lists earlier console, 4xx/5xx, and duplicate-write steps that may have left the recent history window. "
    "Report only what the history shows. Merge findings with the same cause. "
    "Each finding has id, title, severity (critical|major|minor|cosmetic), "
    "category, role, account_email, steps, expected, actual, evidence, "
    "replay_script, and confidence from 0 to 1. "
    "steps are numbered and start from a fresh session, not from the current page. "
    "evidence has screenshot_paths, console, network, and trace_step_ids. "
    'replay_script is a JSON string encoding {"steps":[1,2],"field":"console_errors","contains":"exact observed symptom"}. '
    "Select successful recorded UI steps starting at fresh browser navigation, including sign-in. "
    "End on the evidence step. Use accessibility_summary, console_errors, failed_requests, network_posts, "
    "unlabeled_controls, security_gaps, duration_ms, or layout_issues."
)

_BROWSER_PROTOCOL = (
    'Browser interface: return JSON with type, target, value and intent. '
    'Supported operations: click, double_click, type, select, navigate, back, refresh, new_tab, switch_tab, '
    'switch_role, wait. '
    'target is the quoted accessible name from the snapshot (Email, Continue). '
    'To finish return type none and findings with id, title, severity, category, role, account_email, steps, '
    'expected, actual, evidence, confidence and replay_script. Evidence includes trace_step_ids. '
    'replay_script encodes JSON {steps:[step numbers],field:"accessibility_summary|console_errors|failed_requests|'
    'network_posts|unlabeled_controls|security_gaps|duration_ms|layout_issues",'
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
    phases: tuple[str, ...] | None = None,
    history: list | None = None,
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
    roles = _brief_roles(account_brief or brief)
    brief = redact(brief, secrets)
    journeys = [str(item) for item in journeys]
    run_id = run_id or uuid.uuid4().hex
    history = [dict(row) for row in (history or [])]
    adversarial_at_start = sum(1 for row in history if row.get("phase") == "adversarial")
    writer = TraceWriter(trace_path)
    for row in history:
        if all(key in row for key in TRACE_KEYS):
            writer.append(row)
    findings: list[Finding] = []
    next_tests: list[str] = []
    phases_started: list[str] = []
    phases_completed: list[str] = []
    spent = 0.0
    step_count = max((int(row["step"]) for row in history if isinstance(row.get("step"), int)), default=0)
    phase_index = 0
    stop_reason = "completed"
    last_projection: float | None = None
    started = clock()
    error: Exception | None = None
    memory_text = ""
    memory_started = False
    active_role = _observed_role(browser, "")

    if phases is not None and any(item not in PHASES for item in phases):
        raise ValueError(f"phases must be drawn from {', '.join(PHASES)}")
    selected = PHASES if phases is None else tuple(item for item in PHASES if item in phases)
    phases = ("explore",) if naive else selected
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
                - adversarial_at_start
                >= ADVERSARIAL_STEP_CAP
            ):
                phase_index += 1
                continue
            purpose = _purpose(phase)
            messages = _messages(
                purpose, phase, brief, journeys, history, memory_text, focus=focus_text
            )
            if phase == "adversarial":
                remaining = _phase_none_blocked(
                    phase, history, active_role, journeys, roles,
                    covered=coverage_rule(journeys, history, _base_url(browser), brief) if journeys else [],
                )
                if remaining:
                    messages.append({"role": "system", "content": json.dumps({"still_required": remaining})})
            if phase == "journey":
                verified = coverage_rule(journeys, history, _base_url(browser), brief)
                messages.append({"role": "system", "content": json.dumps({
                    "verified_journeys": verified,
                    "still_to_verify": [j for j in journeys if j not in verified],
                    "readback": "For a create journey, choose a unique name, save, then reopen or refresh "
                                "the list to confirm that exact name.",
                    "instruction": "After saving, reopen the list or record and check its persisted value. "
                                   "On a missing control, inspect the current snapshot and try another visible control "
                                   "or move to the next journey and report the obstacle. "
                                   "After editing a field, press Enter or Save so the change is stored. "
                                   "Do not type none until every role in the brief has signed in and opened the app.",
                })})
            if naive:
                messages = [
                    {"role": "system", "content": _BROWSER_PROTOCOL},
                    {"role": "user", "content": brief},
                    {"role": "system", "content": json.dumps({
                        "browser_url": _base_url(browser),
                        "instruction": (
                            "Keep using the browser until the budget is gone. Sign in with the test "
                            "accounts. Open the main screens, submit forms, try invalid input, and "
                            "do not type none after the first page."
                        ),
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
            except ModelRefusal as exc:
                step_count += 1
                remaining = _phase_none_blocked(
                    phase, history, active_role, journeys, roles,
                    covered=coverage_rule(journeys, history, _base_url(browser), brief) if journeys else [],
                )
                leave = phase not in ACTION_PHASES
                record = trace_step(
                    run_id=run_id,
                    step=step_count,
                    ts=_now(),
                    phase=phase,
                    intent=("The model provider declined this request; moving to the next phase."
                            if leave else
                            "The model provider declined this request; stay in this phase. " + remaining),
                    action={"type": "none", "target": "", "value": str(exc)[:180]},
                    observation=dict(blank_observation(), driver_error=remaining or str(exc)[:180]),
                    model_call={"model": model_for_purpose(purpose), "input_tokens": 0,
                                "cached_input_tokens": 0, "output_tokens": 0,
                                "cost_usd": 0.0, "latency_ms": 0},
                    budget_remaining_usd=max(0.0, budget - spent),
                    outcome="model_refused",
                    finding_ids=[],
                    role=active_role,
                )
                writer.append(record)
                history.append(record)
                if leave:
                    phase_index += 1
                continue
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
                phase_gates=phase_gates and not naive,
                roles=roles,
                covered=coverage_rule(journeys, history, _base_url(browser), brief) if journeys else [],
                min_none_steps=NAIVE_MIN_STEPS if naive else 0,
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
        cited = {step for item in findings for step in item.evidence.trace_step_ids}
        seen_ids = {item.id for item in findings}
        for item in automatic_proposals(history):
            if item.id in seen_ids or cited.intersection(item.evidence.trace_step_ids):
                continue
            findings.append(item)
            seen_ids.add(item.id)
        proposed = [item.to_dict() for item in findings]
        findings, verdicts = _keep_findings(findings, directory, history, _base_url(browser), started + time_cap, clock, secrets)
        if clock() - started >= time_cap and stop_reason == "completed":
            stop_reason = "time_cap"
        covered = coverage_rule(journeys, history, _base_url(browser), brief)
        origin = _base_url(browser)
        visited = sorted({r["observation"]["url"] for r in history
                          if r["observation"].get("url", "").startswith(("http://", "https://"))})
        unopened = _unopened_pages(history, origin)
        discovered = sorted(set(visited) | {urllib.parse.urljoin(origin, path) for path in unopened})
        metadata = {"run_id": run_id, "journeys_defined": journeys, "journeys_completed": covered,
                    "seconds": clock() - started, "cost": spent, "stop_reason": stop_reason,
                    "budget_usd": budget, "time_cap_s": time_cap, "step_cap": max_steps,
                    "pages_visited": visited,
                    "pages_discovered": discovered}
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
            history=history,
            base_url=_base_url(browser),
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


_ERROR_TEXT = ("something went wrong", "not found", "oops", "internal server error", "unexpected error")


def _is_symptom_row(row) -> bool:
    obs = row.get("observation") or {}
    if obs.get("console_errors") or obs.get("failed_requests"):
        return True
    if _repeated_post_path(obs):
        return True
    status = obs.get("status")
    if isinstance(status, int) and status >= 400:
        return True
    text = str(obs.get("accessibility_summary") or "").casefold()
    return any(token in text for token in _ERROR_TEXT)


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
    if memory_text and phase in ("explore", "journey", "adversarial"):
        payload["memory_use"] = (
            "Treat notes as hypotheses to re-check on this build, then look for defects "
            "the notes do not mention. Do not skip a journey because a note says it already passed."
        )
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
    unlabeled = list(observation.get("unlabeled_controls") or [])[:5]
    if unlabeled:
        compact["unlabeled_controls"] = unlabeled
    if observation.get("driver_error"):
        compact["driver_error"] = observation["driver_error"]
    duration = observation.get("duration_ms")
    if isinstance(duration, (int, float)) and not isinstance(duration, bool):
        compact["duration_ms"] = duration
    gaps = list(observation.get("security_gaps") or [])[:8]
    if gaps:
        compact["security_gaps"] = gaps
    layout = list(observation.get("layout_issues") or [])[:5]
    if layout:
        compact["layout_issues"] = layout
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


def _is_invalid_value(value) -> bool:
    text = str(value if value is not None else "")
    if len(text) > 255:
        return True
    stripped = text.strip()
    if not stripped:
        return True
    try:
        return float(stripped) < 0
    except ValueError:
        return bool(re.search(r"[<>]", stripped))


def _phase_note(phase: str, focus: str = "") -> str:
    note = _PHASE_NOTE[phase]
    if focus and phase in ("explore", "journey", "adversarial"):
        return note + " Focus: " + focus
    return note


def _brief_roles(brief: str) -> tuple[str, ...]:
    """Browser roles that the brief's account table names, in the browser's role order."""
    labels = " ".join(label.casefold() for label, _, _, _ in account_rows(brief or ""))
    found = tuple(role for role in _KNOWN_ROLES if role in labels)
    return found or _KNOWN_ROLES


def _path_segments(url: str) -> list[str]:
    return [part for part in urllib.parse.urlsplit(str(url or "")).path.split("/") if part]


def _id_neighbours(left: str, right: str) -> bool:
    """True when two path segments differ by one adjacent number, not a distant id."""
    if left == right or re.sub(r"\d+", "#", left) != re.sub(r"\d+", "#", right):
        return False
    left_nums = re.findall(r"\d+", left)
    right_nums = re.findall(r"\d+", right)
    if len(left_nums) != len(right_nums) or not left_nums:
        return False
    diffs = [(a, b) for a, b in zip(left_nums, right_nums) if a != b]
    if len(diffs) != 1:
        return False
    a, b = diffs[0]
    if len(a) > 6 or len(b) > 6:
        return False
    return abs(int(a) - int(b)) == 1


def _tampered_id_navigate(history) -> bool:
    """Weaker role opens a seen URL with exactly one neighbouring id-like segment changed."""
    seen: list[tuple[list[str], str]] = []
    for row in history:
        action = row.get("action") or {}
        role = str(row.get("role") or "")
        if action.get("type") == "navigate" and row.get("outcome") == "ok":
            target = _path_segments(action.get("target") or action.get("value") or "")
            for earlier, earlier_role in seen:
                if len(earlier) != len(target) or earlier == target:
                    continue
                changed = [(left, right) for left, right in zip(earlier, target) if left != right]
                if not (len(changed) == 1 and _id_neighbours(*changed[0])):
                    continue
                if _ROLE_RANK.get(role, -1) < _ROLE_RANK.get(earlier_role, -1):
                    return True
        url = str((row.get("observation") or {}).get("url") or "")
        if url.startswith(("http://", "https://")):
            segments = _path_segments(url)
            if segments:
                seen.append((segments, role))
    return False


def _typed_invalid_in_field(row) -> bool:
    action = row.get("action") or {}
    if action.get("type") != "type" or not _is_invalid_value(action.get("value")):
        return False
    target = str(action.get("target") or "").casefold()
    return not target.startswith(("button", "- button")) and "password" not in target


def _typed_negative_in_numeric_field(row) -> bool:
    action = row.get("action") or {}
    if action.get("type") != "type":
        return False
    try:
        if float(str(action.get("value") or "").strip()) >= 0:
            return False
    except ValueError:
        return False
    target = str(action.get("target") or "")
    return bool(_NUMERIC_FIELD.search(target)) and "password" not in target.casefold()


def _looks_like_list_surface(row) -> bool:
    action = row.get("action") or {}
    target = str(action.get("target") or "")
    value = str(action.get("value") or "")
    url = str((row.get("observation") or {}).get("url") or "")
    path = urllib.parse.urlsplit(url).path.rstrip("/")
    last = path.rsplit("/", 1)[-1] if path else ""
    if last and re.search(r"\d", last):
        label = target + value
        return bool(_LIST_SURFACE.search(label)) and not re.search(r"\d", label)
    return bool(_LIST_SURFACE.search(" ".join((target, value, path))))


def _changed_status_then_reopened(history) -> bool:
    changed_at = None
    for index, row in enumerate(history):
        if row.get("outcome") != "ok":
            continue
        action = row.get("action") or {}
        target = str(action.get("target") or "")
        if action.get("type") in ("click", "select", "type") and _STATUS_FIELD.search(target):
            changed_at = index
            continue
        if changed_at is None:
            continue
        if action.get("type") in ("refresh", "back", "navigate", "click") and _looks_like_list_surface(row):
            return True
    return False


def _privilege_probe(history, roles) -> bool:
    weakest = roles[-1] if roles else "guest"
    seen = {str(row.get("role") or "") for row in history if row.get("role")}
    required = weakest if weakest in seen else None
    for row in history:
        if row.get("outcome") != "ok":
            continue
        if required and str(row.get("role") or "") != required:
            continue
        action = row.get("action") or {}
        blob = " ".join(str(action.get(key) or "") for key in ("type", "target", "value"))
        if action.get("type") in ("click", "navigate") and _PRIVILEGE_CONTROL.search(blob):
            return True
    return False


def _explored_paths(history) -> set[str]:
    paths = set()
    for row in history:
        url = str((row.get("observation") or {}).get("url") or "")
        if row.get("phase") == "explore" and row.get("outcome") == "ok" and url.startswith(("http://", "https://")):
            paths.add(urllib.parse.urlsplit(url).path.rstrip("/") or "/")
    return paths


def _required_journeys(journeys) -> list[str]:
    return [name for name in journeys if "denied" not in str(name).casefold()]


def _phase_none_blocked(phase: str, history: list, role: str, journeys, roles=_KNOWN_ROLES,
                        covered=()) -> str:
    if phase == "explore":
        explore_steps = sum(1 for row in history if row.get("phase") == "explore")
        if explore_steps < EXPLORE_GATE_STEPS and len(_explored_paths(history)) < EXPLORE_MIN_PAGES:
            return (f"Stay in explore until you have opened at least {EXPLORE_MIN_PAGES} distinct pages. "
                    "Memory may be out of date for this build, so revisit the main navigation.")
    if phase == "journey" and journeys:
        reached = {row.get("role") for row in history if _role_reached_app(row)}
        missing_roles = [name for name in roles if name not in reached]
        if missing_roles:
            return "Stay in journey until these roles have signed in and opened the app: " + ", ".join(missing_roles)
        if JOURNEY_COVERAGE_GATE:
            missing = [name for name in _required_journeys(journeys) if name not in set(covered or ())]
            if missing:
                return "Stay in journey until these are verified: " + ", ".join(missing)
    if phase == "adversarial":
        rows = [
            row for row in history
            if row.get("phase") == "adversarial" and row.get("outcome") == "ok"
        ]
        types = {row["action"]["type"] for row in rows}
        missing = []
        if "refresh" not in types:
            missing.append("refresh")
        if "new_tab" not in types and "switch_tab" not in types:
            missing.append("new_tab")
        if "back" not in types:
            missing.append("back")
        if "double_click" not in types:
            missing.append("double_click a form's submit control")
        if not any(_typed_invalid_in_field(row) for row in rows):
            missing.append("type an invalid value into a form field")
        if not any(_typed_negative_in_numeric_field(row) for row in rows):
            missing.append("type a negative number into a numeric field")
        if not _tampered_id_navigate(history):
            missing.append(
                "as a weaker role, navigate to a seen record URL with only its neighbouring id changed"
            )
        if not _changed_status_then_reopened(history):
            missing.append("change a state or status, then reopen the parent list")
        if not _privilege_probe(history, roles):
            missing.append("as the lowest-privilege role, open Invite, Share, Members, or Settings")
        if missing:
            return "Stay in adversarial until you do: " + ", ".join(missing) + "."
    return ""


def load_action_history(path) -> list[dict]:
    """Action-phase rows from a saved trace. Review and report are dropped."""
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("phase") in ACTION_PHASES:
            rows.append(row)
    return rows


def phase_report(history, journeys=(), brief="", roles=_KNOWN_ROLES,
                 coverage_rule=covered_journeys, origin="") -> dict:
    """Which phase gates a saved history already satisfies. No model, no browser."""
    origin = origin or _DEFAULT_BASE_URL
    covered = coverage_rule(list(journeys), history, origin, brief) if journeys else []
    role = "member"
    for row in reversed(history):
        if row.get("role") in roles:
            role = row["role"]
            break
    gates = {}
    for phase in ("explore", "journey", "adversarial"):
        blocked = _phase_none_blocked(phase, history, role, journeys, roles, covered=covered)
        gates[phase] = {"ready": not blocked, "missing": blocked}
    visited = sorted({
        row["observation"]["url"] for row in history
        if str((row.get("observation") or {}).get("url") or "").startswith(("http://", "https://"))
    })
    unopened = _unopened_pages(history, origin)
    discovered = sorted(set(visited) | {urllib.parse.urljoin(origin, path) for path in unopened})
    return {
        "gates": gates,
        "covered_journeys": covered,
        "journeys": list(journeys),
        "pages_visited": visited,
        "pages_discovered": discovered,
        "unopened": unopened,
        "role": role,
    }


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
    roles=_KNOWN_ROLES,
    covered=(),
    min_none_steps: int = 0,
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
        blocked = phase_gates and _phase_none_blocked(
            phase, history, role, journeys, roles, covered=covered
        )
        if not blocked and min_none_steps and len(history) < min_none_steps:
            blocked = (
                f"Keep testing. Type none only after {min_none_steps} steps so this run "
                "uses the same budget as the other configurations."
            )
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


def _signin_email(history, role) -> str:
    email = ""
    for row in history:
        typed = row.get("action") or {}
        if (
            typed.get("type") == "type"
            and "email" in str(typed.get("target") or "").casefold()
            and str(row.get("role") or "").casefold() == str(role or "").casefold()
        ):
            email = str(typed.get("value") or "")
    return email


def _propose_unlabeled_required(history, limit: int = 3) -> list:
    """One finding per distinct required form field that has no programmatic label."""
    proposals = []
    seen = set()
    for row in history:
        if row.get("outcome") != "ok" or not isinstance(row.get("step"), int):
            continue
        observation = row.get("observation") or {}
        for control in observation.get("unlabeled_controls") or []:
            if " required" not in str(control) or control in seen or len(proposals) >= limit:
                continue
            seen.add(control)
            role = str(row.get("role") or "member") or "member"
            email = _signin_email(history, role)
            url = str(observation.get("url") or "")
            shot = observation.get("screenshot")
            slug = re.sub(r"[^a-z0-9]+", "-", str(control).casefold()).strip("-")[:50]
            proposals.append(Finding.from_dict({
                "id": f"unlabeled-required-{slug}",
                "title": f"Required form field has no accessible label: {control}",
                "severity": "minor",
                "category": "accessibility",
                "role": role,
                "account_email": email,
                "steps": [
                    "1. Open a fresh session and sign in as " + (email or role) + ".",
                    "2. Open " + (url or "the page") + ".",
                    "3. Repeat: " + str((row.get("action") or {}).get("type")) + " "
                    + str((row.get("action") or {}).get("target") or "") + ".",
                    "4. Inspect the field's accessible name with a screen reader or the accessibility tree.",
                ],
                "expected": "A required field has a label, aria-label, or aria-labelledby. A placeholder is not a label.",
                "actual": f"The field {control} has no programmatic label.",
                "evidence": {
                    "screenshot_paths": [shot] if shot else [],
                    "console": [],
                    "network": [],
                    "trace_step_ids": [row["step"]],
                },
                "replay_script": json.dumps({
                    "steps": [row["step"]],
                    "field": "unlabeled_controls",
                    "contains": str(control),
                }),
                "confidence": 0.8,
            }))
    return proposals


def _finding_from_observation(row, history, *, finding_id, title, category, expected, actual,
                              field, contains, confidence=0.8, severity="minor", extra_replay=None):
    role = str(row.get("role") or "member") or "member"
    email = _signin_email(history, role)
    url = str((row.get("observation") or {}).get("url") or "")
    shot = (row.get("observation") or {}).get("screenshot")
    plan = {"steps": [row["step"]], "field": field, "contains": contains}
    if extra_replay:
        plan.update(extra_replay)
    return Finding.from_dict({
        "id": finding_id,
        "title": title,
        "severity": severity,
        "category": category,
        "role": role,
        "account_email": email,
        "steps": [
            "1. Open a fresh session and sign in as " + (email or role) + ".",
            "2. Open " + (url or "the page") + ".",
            "3. Repeat the recorded navigation.",
        ],
        "expected": expected,
        "actual": actual,
        "evidence": {
            "screenshot_paths": [shot] if shot else [],
            "console": [],
            "network": [],
            "trace_step_ids": [row["step"]],
        },
        "replay_script": json.dumps(plan),
        "confidence": confidence,
    })


def _propose_slow_pages(history, limit: int = 3) -> list:
    proposals = []
    seen = set()
    for row in history:
        if row.get("outcome") != "ok" or not isinstance(row.get("step"), int):
            continue
        duration = (row.get("observation") or {}).get("duration_ms")
        if not isinstance(duration, (int, float)) or isinstance(duration, bool):
            continue
        if duration < SLOW_PAGE_MS:
            continue
        url = str((row.get("observation") or {}).get("url") or "")
        path = urllib.parse.urlsplit(url).path or url
        if path in seen or len(proposals) >= limit:
            continue
        seen.add(path)
        proposals.append(_finding_from_observation(
            row, history,
            finding_id="slow-page-" + re.sub(r"[^a-z0-9]+", "-", path.casefold()).strip("-")[:40],
            title=f"Page took {int(duration)} ms to load: {path}",
            category="performance",
            expected=f"A same-origin navigation finishes in under {SLOW_PAGE_MS} ms.",
            actual=f"duration_ms was {int(duration)} on {url}.",
            field="duration_ms",
            contains=str(int(duration)),
            extra_replay={"min_ms": SLOW_PAGE_MS},
        ))
    return proposals


def _propose_security_gaps(history, limit: int = 3) -> list:
    proposals = []
    seen = set()
    for row in history:
        if row.get("outcome") != "ok" or not isinstance(row.get("step"), int):
            continue
        gaps = list((row.get("observation") or {}).get("security_gaps") or [])
        if not gaps:
            continue
        key = tuple(gaps)
        if key in seen or len(proposals) >= limit:
            continue
        seen.add(key)
        proposals.append(_finding_from_observation(
            row, history,
            finding_id="missing-security-headers",
            title="Document response is missing security headers",
            category="security",
            expected="The document includes Content-Security-Policy, X-Content-Type-Options, "
                     "X-Frame-Options, and Referrer-Policy.",
            actual="Missing: " + ", ".join(gaps) + ".",
            field="security_gaps",
            contains=gaps[0],
        ))
    return proposals


def _propose_layout_issues(history, limit: int = 3) -> list:
    proposals = []
    seen = set()
    for row in history:
        if row.get("outcome") != "ok" or not isinstance(row.get("step"), int):
            continue
        issues = list((row.get("observation") or {}).get("layout_issues") or [])
        for issue in issues:
            if issue in seen or len(proposals) >= limit:
                continue
            seen.add(issue)
            slug = re.sub(r"[^a-z0-9]+", "-", issue.casefold()).strip("-")[:40]
            proposals.append(_finding_from_observation(
                row, history,
                finding_id="layout-" + slug,
                title="Layout or copy issue: " + issue[:80],
                category="ui",
                expected="Visible text is not clipped, and the document has a title.",
                actual=issue,
                field="layout_issues",
                contains=issue,
            ))
    return proposals


def _repeated_post_path(observation) -> str:
    """Path that received two or more successful POSTs within one observation."""
    paths = []
    for item in (observation or {}).get("network_posts") or []:
        if not isinstance(item, dict) or str(item.get("method") or "POST").upper() != "POST":
            continue
        try:
            status = int(item.get("status") or 0)
        except (TypeError, ValueError):
            status = 0
        if status in (200, 201):
            paths.append(urllib.parse.urlsplit(str(item.get("url") or "")).path)
    return next((path for path in paths if paths.count(path) >= 2), "")


def automatic_proposals(history) -> list:
    """Findings review can add from observations, without a model."""
    return (
        _propose_double_submit(history)
        + _propose_unlabeled_required(history)
        + _propose_slow_pages(history)
        + _propose_security_gaps(history)
        + _propose_layout_issues(history)
    )


def _propose_double_submit(history) -> list:
    """One finding per double_click whose single gesture produced duplicate POSTs."""
    proposals = []
    seen_paths = set()
    for row in history:
        action = row.get("action") or {}
        if action.get("type") != "double_click" or row.get("outcome") != "ok":
            continue
        path = _repeated_post_path(row.get("observation"))
        if not path or path in seen_paths or not isinstance(row.get("step"), int):
            continue
        seen_paths.add(path)
        role = str(row.get("role") or "member") or "member"
        email = _signin_email(history, role)
        target = str(action.get("target") or "")
        posts = [
            item for item in (row.get("observation") or {}).get("network_posts") or []
            if isinstance(item, dict) and urllib.parse.urlsplit(str(item.get("url") or "")).path == path
        ]
        shot = (row.get("observation") or {}).get("screenshot")
        slug = re.sub(r"[^a-z0-9]+", "-", target.casefold()).strip("-")[:40] or "submit"
        proposals.append(Finding.from_dict({
            "id": f"double-submit-{slug}",
            "title": f"Double-clicking {target} sends {len(posts)} create requests",
            "severity": "major",
            "category": "idempotency",
            "role": role,
            "account_email": email,
            "steps": [
                "1. Open a fresh session and sign in as " + (email or role) + ".",
                "2. Open " + str((row.get("observation") or {}).get("url") or "the form") + " and fill the form.",
                f"3. Double-click {target}.",
            ],
            "expected": "One submit gesture creates one record. A second click while the request is in flight must not create another.",
            "actual": f"One double-click sent {len(posts)} successful POST requests to {path}.",
            "evidence": {
                "screenshot_paths": [shot] if shot else [],
                "console": [],
                "network": [str(item) for item in posts],
                "trace_step_ids": [row["step"]],
            },
            "replay_script": json.dumps({
                "steps": [row["step"]],
                "field": "network_posts",
                "contains": path,
                "min_count": 2,
            }),
            "confidence": 0.85,
        }))
    return proposals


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
