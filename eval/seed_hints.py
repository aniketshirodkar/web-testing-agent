"""Suggest which planted seed a finding describes. A triage aid, not ground truth.

Lives in eval/ and is never imported by the agent. Hand triage decides the
reported numbers; these patterns only pre-fill that triage.
"""

from __future__ import annotations

import re

V1_SEEDS = tuple(f"seed-{n:02d}" for n in range(1, 11))

_HINTS = (
    ("seed-01", r"your work|/profiles/"),
    ("seed-02", r"display propert|json\.parse|json parse"),
    ("seed-03", r"pages?\b.*\b500|500\b.*\bpages?"),
    ("seed-04", r"project name|required (form )?field has no (accessible )?label|unlabeled required"),
    ("seed-05", r"negative|auto-?archive|months"),
    ("seed-06", r"double-?click|double submit|two (work items|issues|create requests)|2 create requests"),
    ("seed-07", r"comment.*(duplicat|again|second|twice|another)"),
    ("seed-08", r"guest.*(open|view|see|read|access).*(another|other|neighbou?r|sequence|id)"),
    ("seed-09", r"guest.*(save|edit|change|persist|write)"),
    ("seed-10", r"cycle.*(count|completed|progress|total)"),
    ("seed-12", r"guest.*\bcreate\b"),
)


def suggest(finding: dict) -> str:
    """First matching seed id for a finding dict, or "" when nothing matches."""
    text = " ".join(str(finding.get(key) or "") for key in ("title", "actual")).casefold()
    for seed, pattern in _HINTS:
        if re.search(pattern, text):
            return seed
    return ""
