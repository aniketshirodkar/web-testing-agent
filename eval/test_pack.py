"""Pack artifacts stay redacted. No network."""

from __future__ import annotations

import unittest
from pathlib import Path

PACK = Path(__file__).resolve().parent / "pack"
# Split so this test file does not itself contain the trial password tokens.
_TRIAL = (
    "".join(("Har", "bor-Orbit")),
    "".join(("Qa", "Admin")),
    "".join(("Qa", "Member")),
    "".join(("Qa", "Guest")),
    "".join(("Twenty", "Admin1!")),
    "".join(("Twenty", "Member1!")),
    "".join(("Twenty", "Guest1!")),
)
_TEXT_SUFFIXES = {".json", ".jsonl", ".md", ".py", ".txt"}


class PackTest(unittest.TestCase):
    def test_archived_runs_stay_packed(self):
        ARCHIVE = PACK / "archive"
        self.assertTrue((ARCHIVE / "hunt_v1" / "findings.json").is_file())
        self.assertTrue((ARCHIVE / "hunt_v1" / "shots" / "006.png").is_file())
        self.assertTrue((ARCHIVE / "hunt_surfaces_2" / "findings.json").is_file())
        self.assertTrue((ARCHIVE / "hunt_surfaces_2" / "run.json").is_file())
        self.assertTrue((ARCHIVE / "hunt_surfaces_2" / "shots" / "106.png").is_file())
        self.assertTrue((ARCHIVE / "hunt_remaining_1" / "findings.json").is_file())
        self.assertTrue((ARCHIVE / "hunt_remaining_1" / "run.json").is_file())
        self.assertTrue((ARCHIVE / "hunt_remaining_2" / "findings.json").is_file())
        self.assertTrue((ARCHIVE / "hunt_remaining_2" / "run.json").is_file())
        self.assertTrue((ARCHIVE / "hunt_remaining_2" / "shots" / "006.png").is_file())
        self.assertTrue((ARCHIVE / "probe_04" / "run.json").is_file())
        self.assertTrue((ARCHIVE / "probe_04" / "replays" / "unlabeled-required-project-name.py").is_file())
        self.assertTrue((ARCHIVE / "probe_05" / "findings.json").is_file())
        self.assertTrue((ARCHIVE / "probe_06b" / "run.json").is_file())
        self.assertTrue((ARCHIVE / "probe_06b" / "replays" / "double-click-save-creates-two-work-items.py").is_file())
        self.assertTrue((ARCHIVE / "probe_08" / "findings.json").is_file())
        self.assertTrue((ARCHIVE / "probe_08" / "replays" / "guest-browse-sequence-opens-other-item.py").is_file())
        self.assertTrue((ARCHIVE / "probe_08" / "shots" / "018.png").is_file())
        self.assertTrue((ARCHIVE / "probe_10" / "findings.json").is_file())
        self.assertTrue((ARCHIVE / "warm_learn_1" / "findings.json").is_file())
        self.assertTrue((ARCHIVE / "warm_learn_2" / "findings.json").is_file())
        self.assertTrue((ARCHIVE / "warm_learn_3" / "findings.json").is_file())
        self.assertTrue((ARCHIVE / "warm_learn_2" / "replays" / "guest-title-write-persists.py").is_file())
        self.assertTrue((ARCHIVE / "warm_learn_3" / "replays" / "guest-browse-work-item-editable.py").is_file())
        self.assertTrue((ARCHIVE / "twenty_policy_3" / "run.json").is_file())
        self.assertTrue((ARCHIVE / "twenty_policy_3" / "summary.md").is_file())

    def test_packed_text_does_not_contain_trial_passwords(self):
        hits = []
        for path in PACK.rglob("*"):
            if not path.is_file() or path.suffix not in _TEXT_SUFFIXES:
                continue
            if path.name == "redact.py":
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for token in _TRIAL:
                if token in text:
                    hits.append(f"{path.relative_to(PACK)}:{token}")
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
