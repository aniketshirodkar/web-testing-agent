"""Trace-step shape copied from CONTRACT.md.

This package does not import agent.trace. The keys here are the contract
fields a later merge must keep aligned with the trace package.
"""

PHASES = ("plan", "explore", "journey", "adversarial", "review", "report")

ACTION_TYPES = (
    "click",
    "double_click",
    "type",
    "select",
    "navigate",
    "back",
    "refresh",
    "new_tab",
    "switch_tab",
    "switch_role",
    "wait",
    "none",
)

TRACE_KEYS = (
    "run_id",
    "step",
    "ts",
    "phase",
    "intent",
    "action",
    "observation",
    "model_call",
    "budget_remaining_usd",
    "outcome",
    "finding_ids",
)

ACTION_KEYS = ("type", "target", "value")
OBSERVATION_KEYS = ("url", "status", "screenshot", "console_errors", "failed_requests")
MODEL_CALL_KEYS = (
    "model",
    "input_tokens",
    "cached_input_tokens",
    "output_tokens",
    "cost_usd",
    "latency_ms",
)

# Contract caps. A run cannot be given a higher budget or a longer clock.
BUDGET_CAP_USD = 4.0
TIME_CAP_S = 40 * 60


def blank_observation() -> dict:
    return {
        "url": "",
        "status": None,
        "screenshot": "",
        "console_errors": [],
        "failed_requests": [],
    }


def blank_model_call(model: str = "") -> dict:
    return {
        "model": model,
        "input_tokens": 0,
        "cached_input_tokens": 0,
        "output_tokens": 0,
        "cost_usd": 0.0,
        "latency_ms": 0,
    }


def normalize_action(action: dict) -> dict:
    return {
        "type": "" if action.get("type") is None else str(action.get("type")),
        "target": "" if action.get("target") is None else str(action.get("target")),
        "value": "" if action.get("value") is None else str(action.get("value")),
    }


def normalize_observation(raw) -> dict:
    raw = raw or {}
    status = raw.get("status")
    observation = {
        "url": "" if raw.get("url") is None else str(raw.get("url")),
        "status": status,
        "screenshot": "" if raw.get("screenshot") is None else str(raw.get("screenshot")),
        "console_errors": list(raw.get("console_errors") or []),
        "failed_requests": list(raw.get("failed_requests") or []),
    }
    # duration_ms and other browser fields are allowed. Required keys stay.
    for key, value in raw.items():
        if key not in observation:
            observation[key] = value
    return observation


def normalize_model_call(raw: dict) -> dict:
    return {
        "model": "" if raw.get("model") is None else str(raw.get("model")),
        "input_tokens": int(raw.get("input_tokens") or 0),
        "cached_input_tokens": int(raw.get("cached_input_tokens") or 0),
        "output_tokens": int(raw.get("output_tokens") or 0),
        "cost_usd": float(raw.get("cost_usd") or 0.0),
        "latency_ms": int(raw.get("latency_ms") or 0),
    }


def trace_step(
    *,
    run_id: str,
    step: int,
    ts: str,
    phase: str,
    intent: str,
    action: dict,
    observation: dict,
    model_call: dict,
    budget_remaining_usd: float,
    outcome: str,
    finding_ids: list,
    role: str = "",
) -> dict:
    """One JSONL object. Every contract key is present. role is extra."""
    return {
        "run_id": run_id,
        "step": step,
        "ts": ts,
        "phase": phase,
        "intent": intent,
        "action": normalize_action(action),
        "observation": normalize_observation(observation),
        "model_call": normalize_model_call(model_call),
        "budget_remaining_usd": float(budget_remaining_usd),
        "outcome": outcome,
        "finding_ids": [str(item) for item in finding_ids],
        "role": "" if role is None else str(role),
    }
