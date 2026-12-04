"""Finding shape. A finding is not confirmed until the replay gate keeps it."""

import json
import re
from dataclasses import dataclass, field

SEVERITIES = ("critical", "major", "minor", "cosmetic")


@dataclass
class Evidence:
    screenshot_paths: list[str] = field(default_factory=list)
    console: list[str] = field(default_factory=list)
    network: list[str] = field(default_factory=list)
    trace_step_ids: list[int] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "screenshot_paths": list(self.screenshot_paths),
            "console": list(self.console),
            "network": list(self.network),
            "trace_step_ids": list(self.trace_step_ids),
        }


@dataclass
class Finding:
    """One defect.

    steps are numbered and start from a fresh session (a new browser, not
    the middle of the agent's run). They are stored as "1. ...", "2. ...".
    """

    id: str
    title: str
    severity: str
    category: str
    role: str
    account_email: str
    steps: list[str]
    expected: str
    actual: str
    evidence: Evidence
    replay_script: str
    confidence: float

    def __post_init__(self) -> None:
        self.steps = number_steps(self.steps)
        if isinstance(self.confidence, bool):
            raise ValueError("confidence must be a number from 0 to 1")
        self.confidence = float(self.confidence)
        self.validate()

    def validate(self) -> None:
        if not str(self.id).strip():
            raise ValueError("finding id is required")
        if not str(self.title).strip():
            raise ValueError("finding title is required")
        if self.severity not in SEVERITIES:
            raise ValueError(
                f"severity must be one of {SEVERITIES}, got {self.severity!r}"
            )
        if not str(self.category).strip():
            raise ValueError("finding category is required")
        if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)):
            raise ValueError("confidence must be a number from 0 to 1")
        if not 0.0 <= float(self.confidence) <= 1.0:
            raise ValueError("confidence must be from 0 to 1")
        if not self.steps:
            raise ValueError("steps must be a non-empty list from a fresh session")
        for index, step in enumerate(self.steps, start=1):
            prefix = f"{index}. "
            if not str(step).startswith(prefix):
                raise ValueError("steps must be numbered from 1")
        if not isinstance(self.evidence, Evidence):
            raise ValueError("evidence must be an Evidence object")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "severity": self.severity,
            "category": self.category,
            "role": self.role,
            "account_email": self.account_email,
            "steps": list(self.steps),
            "expected": self.expected,
            "actual": self.actual,
            "evidence": self.evidence.to_dict(),
            "replay_script": self.replay_script,
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, raw: dict) -> "Finding":
        if not isinstance(raw, dict):
            raise ValueError("finding must be an object")
        evidence_raw = raw.get("evidence") or {}
        if not isinstance(evidence_raw, dict):
            raise ValueError("evidence must be an object")
        evidence = Evidence(
            screenshot_paths=[str(item) for item in evidence_raw.get("screenshot_paths") or []],
            console=[str(item) for item in evidence_raw.get("console") or []],
            network=[str(item) for item in evidence_raw.get("network") or []],
            trace_step_ids=[int(item) for item in evidence_raw.get("trace_step_ids") or []],
        )
        confidence = raw.get("confidence", 0)
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            raise ValueError("confidence must be a number from 0 to 1")
        return cls(
            id="" if raw.get("id") is None else str(raw.get("id")),
            title="" if raw.get("title") is None else str(raw.get("title")),
            severity="" if raw.get("severity") is None else str(raw.get("severity")),
            category="" if raw.get("category") is None else str(raw.get("category")),
            role="" if raw.get("role") is None else str(raw.get("role")),
            account_email="" if raw.get("account_email") is None else str(raw.get("account_email")),
            steps=list(raw.get("steps") or []),
            expected="" if raw.get("expected") is None else str(raw.get("expected")),
            actual="" if raw.get("actual") is None else str(raw.get("actual")),
            evidence=evidence,
            replay_script=(json.dumps(raw["replay_script"]) if isinstance(raw.get("replay_script"), dict)
                           else str(raw.get("replay_script") or "")),
            confidence=float(confidence),
        )


def number_steps(steps: list) -> list[str]:
    """Number steps from 1. Strips a leading 'N.' if the caller already added one."""
    if not isinstance(steps, list):
        raise ValueError("steps must be a list")
    numbered = []
    for index, step in enumerate(steps, start=1):
        text = str(step).strip()
        text = re.sub(r"^\d+[\.\)]\s*", "", text)
        if not text:
            raise ValueError("a step cannot be empty")
        numbered.append(f"{index}. {text}")
    return numbered
