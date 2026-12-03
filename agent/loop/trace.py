"""Append-only JSONL trace.

Each line is checked by this package and then by agent.trace.validate_step,
so a run file is the same shape the viewer and the budget tools expect.
"""

import json
import os

from agent.loop.shape import (
    ACTION_KEYS,
    MODEL_CALL_KEYS,
    OBSERVATION_KEYS,
    PHASES,
    TRACE_KEYS,
)
from agent.trace.model import validate_step


class TraceWriter:
    """path in, append dict out. One JSON object per line."""

    def __init__(self, path: str):
        self.path = path
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(self.path, "a", encoding="utf-8"):
            pass

    def append(self, record: dict) -> None:
        missing = [key for key in TRACE_KEYS if key not in record]
        if missing:
            raise ValueError(f"trace step missing {missing}")
        if record["phase"] not in PHASES:
            raise ValueError(f"unknown phase {record['phase']!r}")
        for name, keys in (
            ("action", ACTION_KEYS),
            ("observation", OBSERVATION_KEYS),
            ("model_call", MODEL_CALL_KEYS),
        ):
            value = record[name]
            if not isinstance(value, dict) or any(key not in value for key in keys):
                raise ValueError(f"trace {name} missing {keys}")
        if not isinstance(record["finding_ids"], list):
            raise ValueError("finding_ids must be a list")
        validate_step(record)
        line = json.dumps(record, ensure_ascii=False, allow_nan=False, default=str)
        if "\n" in line:
            raise ValueError("trace record must be a single line")
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
