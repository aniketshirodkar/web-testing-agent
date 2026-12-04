"""Build portable Python replays from recorded browser actions and observed evidence."""

import json
from pathlib import Path
import re

from agent.browser import session


def make_replay(finding, history, base_url, directory):
    # The model selects evidence, never executable source or a filesystem path.
    try:
        plan = json.loads(finding.replay_script)
        ids = plan["steps"]
        field = plan["field"]
        match = plan["contains"]
    except (KeyError, ValueError, TypeError):
        return None
    if field not in ("accessibility_summary", "console_errors", "failed_requests"):
        return None
    if not isinstance(match, str) or not match.strip() or not isinstance(ids, list) or not ids:
        return None
    if any(type(i) is not int or not 1 <= i <= len(history) for i in ids) or ids != sorted(set(ids)):
        return None
    steps = [history[i - 1] for i in ids]
    if any(s["outcome"] != "ok" for s in steps):
        return None
    if ids[-1] not in finding.evidence.trace_step_ids:
        return None
    if match not in str(steps[-1]["observation"].get(field, "")):
        return None
    spec = dict(base_url=base_url, actions=[s["action"] for s in steps], field=field, match=match)
    # Embed the browser adapter so an exported script needs only Playwright.
    adapter = Path(session.__file__).read_text(encoding="utf-8")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-zA-Z0-9_-]", "-", finding.id)[:80] or "finding"
    path = directory / (slug + ".py")
    counter = 1
    while path.exists():
        counter += 1
        path = directory / f"{slug}-{counter}.py"
    path.write_text(adapter + "\nSPEC = " + repr(spec) + "\n" + _MAIN, encoding="utf-8")
    return path


_MAIN = """
if __name__ == "__main__":
    import sys
    import tempfile
    with tempfile.TemporaryDirectory() as temp:
        browser = BrowserSession(temp, base_url=SPEC["base_url"])
        try:
            browser.start("member")
            for action in SPEC["actions"]:
                observation = browser.do(action)
            reproduced = SPEC["match"] in str(observation[SPEC["field"]])
        except Exception as exc:
            print("Replay inconclusive:", exc, file=sys.stderr)
            sys.exit(2)
        finally:
            browser.stop()
        sys.exit(42 if reproduced else 0)
"""
