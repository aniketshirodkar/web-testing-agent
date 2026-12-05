"""Build portable Python replays from recorded browser actions and observed evidence."""

import json
from pathlib import Path
import re
from urllib.parse import urlparse

from agent.browser import session


class InvalidReplay(ValueError):
    """The candidate does not identify a reproducible trace observation."""


def _action_url(action):
    if not action:
        return ""
    return str(action.get("target") or action.get("value") or "").strip()


def _origin(url):
    parsed = urlparse(str(url or "").strip())
    if not parsed.scheme or not parsed.netloc:
        return ()
    return (parsed.scheme.casefold(), parsed.netloc.casefold())


def _urls_match(left, right):
    def norm(url):
        parsed = urlparse(str(url or "").strip())
        return (parsed.scheme.casefold(), parsed.netloc.casefold(), parsed.path.rstrip("/"))

    return bool(str(left or "").strip()) and norm(left) == norm(right)


def _is_navigate_to(action, url):
    return bool(action) and action.get("type") == "navigate" and _urls_match(_action_url(action), url)


def _same_origin(url, base_url):
    origin = _origin(url)
    return bool(origin) and origin == _origin(base_url)


def _is_signin_at(actions, index):
    if index + 4 > len(actions):
        return False
    email, continue_, password, workspace = actions[index:index + 4]

    def target(action):
        return str(action.get("target") or "").casefold()

    return (
        email.get("type") == "type" and "email" in target(email)
        and continue_.get("type") == "click" and "continue" in target(continue_)
        and password.get("type") == "type" and "password" in target(password)
        and workspace.get("type") == "click" and "workspace" in target(workspace)
    )


def _strip_signin_sequences(actions):
    result = []
    index = 0
    while index < len(actions):
        if _is_signin_at(actions, index):
            index += 4
            continue
        result.append(actions[index])
        index += 1
    return result


def _last_signin(history, role):
    """Last complete Email / Continue / Password / Go to workspace for role."""
    wanted = str(role or "member").casefold()
    last = []
    collected = []
    for row in history:
        if str(row.get("role") or "").casefold() != wanted or row.get("outcome") != "ok":
            continue
        action = dict(row.get("action") or {})
        kind = action.get("type")
        target = str(action.get("target") or "").casefold()
        if kind == "type" and "email" in target:
            collected = [action]
        elif collected and kind == "click" and "continue" in target:
            collected.append(action)
        elif len(collected) >= 2 and kind == "type" and "password" in target:
            collected.append(action)
        elif len(collected) >= 3 and kind == "click" and "workspace" in target:
            collected.append(action)
            last = list(collected)
            collected = []
    return last


def _step_index(history, step):
    for index, row in enumerate(history):
        if row is step:
            return index
    number = step.get("step")
    if isinstance(number, int) and 1 <= number <= len(history):
        return number - 1
    return None


def _last_signin_start(history, role):
    """0-based index of the Email step of the last complete sign-in, or None."""
    wanted = str(role or "member").casefold()
    last = None
    collected = None
    stage = 0
    for index, row in enumerate(history):
        if str(row.get("role") or "").casefold() != wanted or row.get("outcome") != "ok":
            continue
        action = row.get("action") or {}
        kind = action.get("type")
        target = str(action.get("target") or "").casefold()
        if kind == "type" and "email" in target:
            collected = index
            stage = 1
        elif collected is not None and stage == 1 and kind == "click" and "continue" in target:
            stage = 2
        elif collected is not None and stage == 2 and kind == "type" and "password" in target:
            stage = 3
        elif collected is not None and stage == 3 and kind == "click" and "workspace" in target:
            last = collected
            collected = None
            stage = 0
    return last


def _ok_role_actions(history, role, start, end):
    wanted = str(role or "member").casefold()
    actions = []
    for row in history[start:end + 1]:
        if str(row.get("role") or "").casefold() != wanted or row.get("outcome") != "ok":
            continue
        actions.append(dict(row.get("action") or {}))
    return actions


def _contiguous_ok_actions(history, steps, role):
    """Ok actions for role from last sign-in through the last selected step."""
    listed = [step for step in steps if step.get("outcome") == "ok"]
    selected = [dict(step.get("action") or {}) for step in listed]
    if not listed:
        return selected
    end = _step_index(history, listed[-1])
    if end is None:
        return selected
    window = history[: end + 1]
    start = _last_signin_start(window, role)
    if start is None:
        return selected
    return _ok_role_actions(history, role, start, end)


def _bootstrap_actions(history, steps, base_url, role="member", field=None):
    """Open the app, sign in as role, then contiguous ok setup through the last selected step."""
    ok_steps = [step for step in steps if step.get("outcome") == "ok"]
    selected = _contiguous_ok_actions(history, steps, role)
    if selected and _is_navigate_to(selected[0], base_url):
        prefix = [selected[0]]
        rest = selected[1:]
    else:
        prefix = [{"type": "navigate", "target": base_url, "value": ""}]
        rest = list(selected)
    end = _step_index(history, ok_steps[-1]) if ok_steps else None
    window = history[: end + 1] if end is not None else history
    signin = _last_signin(window, role)
    prefix.extend(signin)
    if signin:
        rest = _strip_signin_sequences(rest)
    if field == "accessibility_summary" and ok_steps:
        evidence_url = str((ok_steps[-1].get("observation") or {}).get("url") or "").strip()
        if _same_origin(evidence_url, base_url) and not (rest and _is_navigate_to(rest[0], evidence_url)):
            prefix.append({"type": "navigate", "target": evidence_url, "value": ""})
    return prefix + rest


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
    if not any(s.get("outcome") == "ok" for s in steps):
        raise InvalidReplay("selected_step_did_not_succeed")
    if ids[-1] not in finding.evidence.trace_step_ids:
        raise InvalidReplay("final_step_missing_from_evidence")
    if match not in str(steps[-1]["observation"].get(field, "")):
        raise InvalidReplay("symptom_missing_from_final_observation")
    spec = dict(
        base_url=base_url,
        actions=_bootstrap_actions(
            history, steps, base_url, role=finding.role or "member", field=field
        ),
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
