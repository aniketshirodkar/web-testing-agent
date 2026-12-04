"""Build portable Python replays from recorded browser actions and observed evidence."""

import json
from pathlib import Path
import re

from agent.browser import session


class InvalidReplay(ValueError):
    """The candidate does not identify a reproducible trace observation."""


def _bootstrap_actions(history, steps, base_url):
    """Start on the app, then sign in, then the selected actions."""
    actions = [dict(step["action"]) for step in steps]
    role = steps[0].get("role") or "member"
    prefix = [{"type": "navigate", "target": base_url, "value": ""}]
    collected = []
    for row in history:
        if row.get("role") != role or row.get("outcome") != "ok":
            continue
        action = row.get("action") or {}
        kind = action.get("type")
        target = str(action.get("target") or "").casefold()
        if kind == "type" and "email" in target:
            collected = [dict(action)]
        elif collected and kind == "click" and "continue" in target:
            collected.append(dict(action))
        elif len(collected) >= 2 and kind == "type" and "password" in target:
            collected.append(dict(action))
        elif len(collected) >= 3 and kind == "click" and "workspace" in target:
            collected.append(dict(action))
            break
    prefix.extend(collected)
    if actions and actions[0].get("type") == "navigate":
        return prefix[1:] + actions if prefix[1:] else actions
    return prefix + actions


def make_replay(finding, history, base_url, directory):
    # The model selects evidence, never executable source or a filesystem path.
    try:
        plan = json.loads(finding.replay_script)
        ids = plan["steps"]
        field = plan["field"]
        match = plan["contains"]
    except (KeyError, ValueError, TypeError):
        raise InvalidReplay("invalid_plan_json_or_missing_fields")
    if field not in ("accessibility_summary", "console_errors", "failed_requests"):
        raise InvalidReplay("unsupported_observation_field")
    if not isinstance(match, str) or not match.strip() or not isinstance(ids, list) or not ids:
        raise InvalidReplay("empty_steps_or_symptom")
    if any(type(i) is not int or not 1 <= i <= len(history) for i in ids) or ids != sorted(set(ids)):
        raise InvalidReplay("invalid_step_numbers_or_order")
    steps = [history[i - 1] for i in ids]
    if any(s["outcome"] != "ok" for s in steps):
        raise InvalidReplay("selected_step_did_not_succeed")
    if ids[-1] not in finding.evidence.trace_step_ids:
        raise InvalidReplay("final_step_missing_from_evidence")
    if match not in str(steps[-1]["observation"].get(field, "")):
        raise InvalidReplay("symptom_missing_from_final_observation")
    spec = dict(
        base_url=base_url,
        actions=_bootstrap_actions(history, steps, base_url),
        field=field,
        match=match,
    )
    # Embed the browser adapter so an exported script needs only Playwright.
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-zA-Z0-9_-]", "-", finding.id)[:80] or "finding"
    path = directory / (slug + ".py")
    counter = 1
    while path.exists():
        counter += 1
        path = directory / f"{slug}-{counter}.py"
    path.write_text(render_script(spec), encoding="utf-8")
    return path


def render_script(spec):
    adapter = Path(session.__file__).read_text(encoding="utf-8")
    return adapter + "\nSPEC = " + repr(spec) + "\n" + _MAIN


_MAIN = """
if __name__ == "__main__":
    import os
    import sys
    import tempfile
    with tempfile.TemporaryDirectory() as temp:
        browser = BrowserSession(temp, base_url=SPEC["base_url"])
        try:
            stage = "browser_start"
            browser.start("member")
            for index, action in enumerate(SPEC["actions"], 1):
                stage = f"browser_action_{index}"
                value = action.get("value")
                if action["type"] == "type" and isinstance(value, str) and value.startswith("${WTA_PASSWORD_") and value.endswith("}"):
                    stage = f"credential_for_action_{index}"
                    action = dict(action, value=os.environ[value[2:-1]])
                    stage = f"browser_action_{index}"
                observation = browser.do(action)
            reproduced = SPEC["match"] in str(observation[SPEC["field"]])
        except Exception as exc:
            print(f"WTA_INCONCLUSIVE {stage} {type(exc).__name__}", file=sys.stderr)
            sys.exit(2)
        finally:
            browser.stop()
        sys.exit(42 if reproduced else 0)
"""
