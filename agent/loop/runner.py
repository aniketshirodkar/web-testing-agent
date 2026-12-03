"""Run the contract phases against a browser and a model.

Does not import agent.browser or agent.trace. Tests pass a fake browser
and a fake model. A live model is never called from here unless the
caller passes a ModelClient that has XAI_API_KEY.
"""

import json
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone

from agent.findings.model import Finding
from agent.loop.model import ModelResponse, conservative_worst_case_usd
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

ACTION_PHASES = ("plan", "explore", "journey", "adversarial")

_PHASE_NOTE = {
    "plan": "Choose the first move, or type none once the plan is in intent.",
    "explore": "Open the app and look around. type none when the main surfaces are seen.",
    "journey": (
        "Walk the journeys in order. Put the journey name in intent. "
        "type none when each journey has been attempted."
    ),
    "adversarial": (
        "Leave the happy path. back, refresh, new_tab, and switch_tab are "
        "allowed, and so is an action type outside the supported list. "
        "type none when finished."
    ),
    "review": "Write findings from the history. type must be none.",
    "report": "Name what to test next. type must be none.",
}

_ACTION_SYSTEM = (
    "You are a black-box QA agent. Reply with one JSON object only, no markdown. "
    'Shape: {"type","target","value","intent"}. '
    "type is one of: click, type, select, navigate, back, refresh, new_tab, "
    "switch_tab, wait, none. "
    "target is a selector or URL. value is text to type or an option to select. "
    "Use empty strings when a field is unused. "
    "intent is one short sentence. Use none when this phase is finished."
)

_REVIEW_SYSTEM = (
    "You are reviewing a QA run. Reply with one JSON object only. "
    '{"type":"none","target":"","value":"","intent":"...","findings":[...]} '
    "Each finding has id, title, severity (critical|major|minor|cosmetic), "
    "category, role, account_email, steps, expected, actual, evidence, "
    "replay_script, and confidence from 0 to 1. "
    "steps are numbered and start from a fresh session, not from the current page. "
    "evidence has screenshot_paths, console, network, and trace_step_ids."
)

_REPORT_SYSTEM = (
    "You are closing a QA run. Reply with one JSON object only. "
    '{"type":"none","target":"","value":"","intent":"...","what_to_test_next":["..."]} '
    "what_to_test_next is a short list of journeys or risks still worth running."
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
) -> RunResult:
    """Walk plan, explore, journey, adversarial, review, report.

    Stops before a model call whose worst-case cost would exceed the
    remaining budget. Always writes a QA summary, including on that stop.
    max_steps defaults to 40. live=True raises it, still inside the time cap.
    """
    if max_steps is None:
        max_steps = REAL_RUN_MAX_STEPS if live else DEFAULT_MAX_STEPS
    if max_steps < 0:
        raise ValueError("max_steps must be >= 0")
    budget = min(float(budget_usd), BUDGET_CAP_USD)
    if budget < 0:
        raise ValueError("budget_usd must be >= 0")
    time_cap = min(float(time_cap_s), TIME_CAP_S)
    if clock is None:
        clock = time.monotonic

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

    try:
        while phase_index < len(PHASES):
            phase = PHASES[phase_index]
            if step_count >= max_steps:
                stop_reason = "max_steps"
                break
            if clock() - started >= time_cap:
                stop_reason = "time_cap"
                break
            purpose = _purpose(phase)
            messages = _messages(purpose, phase, brief, journeys, history)
            prompt_characters = sum(len(item.get("content") or "") for item in messages)
            projected = _project(worst_case_cost, prompt_characters)
            last_projection = projected
            remaining = max(0.0, budget - spent)
            if projected > remaining:
                stop_reason = "budget"
                break
            if phase not in phases_started:
                phases_started.append(phase)
            timeout = max(1.0, min(120.0, time_cap - (clock() - started)))
            response = model.complete(messages, purpose=purpose, timeout=timeout)
            if not isinstance(response, ModelResponse):
                response = _coerce_response(response)
            cost = max(0.0, float(response.cost_usd))
            spent += cost
            remaining = max(0.0, budget - spent)
            step_count += 1
            record, advance, new_findings, reported_next = _apply_response(
                response=response,
                phase=phase,
                browser=browser,
                run_id=run_id,
                step=step_count,
                budget_remaining=remaining,
            )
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
        covered = _covered_journeys(journeys, history)
        upcoming = _next_tests(journeys, covered, next_tests, stop_reason)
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
        )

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


def _messages(purpose: str, phase: str, brief: str, journeys: list[str], history: list[dict]) -> list[dict]:
    if purpose == "review":
        system = _REVIEW_SYSTEM
        window = history[-80:]
    elif purpose == "report":
        system = _REPORT_SYSTEM
        window = history[-80:]
    else:
        system = _ACTION_SYSTEM
        window = history[-10:]
    payload = {
        "phase": phase,
        "phase_note": _PHASE_NOTE[phase],
        "brief": brief,
        "journeys": journeys,
        "history": [_compact(item) for item in window],
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=str)},
    ]


def _compact(record: dict) -> dict:
    observation = record["observation"]
    return {
        "step": record["step"],
        "phase": record["phase"],
        "intent": record["intent"],
        "action": record["action"],
        "url": observation.get("url"),
        "status": observation.get("status"),
        "screenshot": observation.get("screenshot"),
        "console_errors": list(observation.get("console_errors") or [])[:5],
        "failed_requests": list(observation.get("failed_requests") or [])[:5],
        "outcome": record["outcome"],
        "finding_ids": record["finding_ids"],
    }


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


def _apply_response(*, response: ModelResponse, phase: str, browser, run_id: str, step: int, budget_remaining: float):
    model_call = {
        "model": response.model,
        "input_tokens": response.input_tokens,
        "cached_input_tokens": response.cached_input_tokens,
        "output_tokens": response.output_tokens,
        "cost_usd": response.cost_usd,
        "latency_ms": response.latency_ms,
    }
    try:
        payload = _parse_json(response.content)
    except (ValueError, json.JSONDecodeError):
        payload = None
    if not isinstance(payload, dict) or "type" not in payload:
        snippet = (response.content or "").replace("\n", " ")[:180]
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
        )
        return record, False, [], None

    action = {
        "type": "" if payload.get("type") is None else str(payload.get("type")),
        "target": "" if payload.get("target") is None else str(payload.get("target")),
        "value": "" if payload.get("value") is None else str(payload.get("value")),
    }
    intent = "" if payload.get("intent") is None else str(payload.get("intent"))
    new_findings, finding_ids, finding_error = _take_findings(payload)
    reported_next = _take_next(payload)
    if action["type"] == "none":
        observation = blank_observation()
        outcome = "phase_done"
    else:
        try:
            observation = browser.do(dict(action))
            outcome = "ok" if action["type"] in ACTION_TYPES else "invalid_action"
        except Exception as exc:
            observation = blank_observation()
            observation["status"] = "error"
            observation["console_errors"] = [str(exc)]
            outcome = "browser_error"
    if finding_error and not finding_ids and outcome in ("ok", "phase_done"):
        outcome = "invalid_finding"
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
    )
    return record, action["type"] == "none", new_findings, reported_next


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


def _covered_journeys(journeys: list[str], history: list[dict]) -> list[str]:
    intents = "\n".join(str(item.get("intent") or "") for item in history).lower()
    return [journey for journey in journeys if journey.lower() in intents]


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


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
