"""JSONL trace steps: shape, validation, append, and read.

One file per run, one JSON object per line. Extra keys are kept. A missing
required key raises ValueError naming that field.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

REQUIRED_FIELDS = (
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

PHASES = (
    "plan",
    "explore",
    "journey",
    "adversarial",
    "review",
    "report",
)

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
    "wait",
    "none",
)

_ACTION_FIELDS = ("type", "target", "value")
_OBSERVATION_FIELDS = (
    "url",
    "status",
    "screenshot",
    "console_errors",
    "failed_requests",
)
_MODEL_CALL_FIELDS = (
    "model",
    "input_tokens",
    "cached_input_tokens",
    "output_tokens",
    "cost_usd",
    "latency_ms",
)


@dataclass
class Action:
    type: str
    target: str | None
    value: str | None


@dataclass
class Observation:
    url: str
    status: int | str | None
    screenshot: str | None
    console_errors: list[str]
    failed_requests: list


@dataclass
class ModelCall:
    model: str
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_ms: float


@dataclass
class Step:
    run_id: str
    step: int
    ts: str
    phase: str
    intent: str
    action: Action
    observation: Observation
    model_call: ModelCall
    budget_remaining_usd: float
    outcome: str
    finding_ids: list[str]


def _missing(name: str) -> ValueError:
    return ValueError(f"missing field: {name}")


def _invalid(name: str) -> ValueError:
    return ValueError(f"invalid field: {name}")


def _require(obj: dict, key: str, prefix: str) -> None:
    if key not in obj:
        raise _missing(f"{prefix}{key}")


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _string_list(value: object, name: str) -> None:
    if not isinstance(value, list):
        raise _invalid(name)
    for item in value:
        if not isinstance(item, str):
            raise _invalid(name)


def validate_step(obj: object) -> None:
    """Raise ValueError if obj is not one trace step.

    The message names the missing field, for example "missing field: intent"
    or "missing field: observation.url".
    """
    if not isinstance(obj, dict):
        raise _invalid("step")
    for key in REQUIRED_FIELDS:
        _require(obj, key, "")

    run_id = obj["run_id"]
    if not isinstance(run_id, str) or not run_id:
        raise _invalid("run_id")
    if not _is_int(obj["step"]) or obj["step"] < 0:
        raise _invalid("step")
    if not isinstance(obj["ts"], str) or not obj["ts"]:
        raise _invalid("ts")
    if obj["phase"] not in PHASES:
        raise _invalid("phase")
    if not isinstance(obj["intent"], str):
        raise _invalid("intent")
    if not isinstance(obj["outcome"], str):
        raise _invalid("outcome")
    if not _is_number(obj["budget_remaining_usd"]):
        raise _invalid("budget_remaining_usd")
    _string_list(obj["finding_ids"], "finding_ids")

    _validate_action(obj["action"])
    _validate_observation(obj["observation"])
    _validate_model_call(obj["model_call"])


def _validate_action(action: object) -> None:
    if not isinstance(action, dict):
        raise _invalid("action")
    for key in _ACTION_FIELDS:
        _require(action, key, "action.")
    if not isinstance(action["type"], str) or not action["type"]:
        raise _invalid("action.type")
    if action["target"] is not None and not isinstance(action["target"], str):
        raise _invalid("action.target")
    if action["value"] is not None and not isinstance(action["value"], str):
        raise _invalid("action.value")


def _validate_observation(observation: object) -> None:
    if not isinstance(observation, dict):
        raise _invalid("observation")
    for key in _OBSERVATION_FIELDS:
        _require(observation, key, "observation.")
    if not isinstance(observation["url"], str):
        raise _invalid("observation.url")
    status = observation["status"]
    if status is not None and not isinstance(status, (int, str)):
        raise _invalid("observation.status")
    if isinstance(status, bool):
        raise _invalid("observation.status")
    shot = observation["screenshot"]
    if shot is not None and not isinstance(shot, str):
        raise _invalid("observation.screenshot")
    _string_list(observation["console_errors"], "observation.console_errors")
    failed = observation["failed_requests"]
    if not isinstance(failed, list):
        raise _invalid("observation.failed_requests")
    for item in failed:
        if isinstance(item, str):
            continue
        if not isinstance(item, dict):
            raise _invalid("observation.failed_requests")


def _validate_model_call(model_call: object) -> None:
    if not isinstance(model_call, dict):
        raise _invalid("model_call")
    for key in _MODEL_CALL_FIELDS:
        _require(model_call, key, "model_call.")
    if not isinstance(model_call["model"], str) or not model_call["model"]:
        raise _invalid("model_call.model")
    for key in ("input_tokens", "cached_input_tokens", "output_tokens"):
        value = model_call[key]
        if not _is_int(value) or value < 0:
            raise _invalid(f"model_call.{key}")
    if model_call["cached_input_tokens"] > model_call["input_tokens"]:
        raise _invalid("model_call.cached_input_tokens")
    if not _is_number(model_call["cost_usd"]) or model_call["cost_usd"] < 0:
        raise _invalid("model_call.cost_usd")
    if not _is_number(model_call["latency_ms"]) or model_call["latency_ms"] < 0:
        raise _invalid("model_call.latency_ms")


def _as_obj(step: Step | dict) -> dict:
    if isinstance(step, Step):
        return asdict(step)
    if isinstance(step, dict):
        return step
    raise _invalid("step")


def append_step(path: str | Path, step: Step | dict) -> None:
    """Validate step and append it as one JSONL line. Creates parent dirs."""
    obj = _as_obj(step)
    validate_step(obj)
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    with dest.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")


def read_steps(path: str | Path) -> list[dict]:
    """Read a JSONL run file. Blank lines are skipped. Each step is validated."""
    steps: list[dict] = []
    with Path(path).open(encoding="utf-8") as handle:
        for lineno, raw in enumerate(handle, 1):
            text = raw.strip()
            if lineno == 1:
                text = text.lstrip("\ufeff")
            if not text:
                continue
            try:
                obj = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"line {lineno}: invalid JSON") from exc
            try:
                validate_step(obj)
            except ValueError as exc:
                raise ValueError(f"line {lineno}: {exc}") from exc
            steps.append(obj)
    return steps
