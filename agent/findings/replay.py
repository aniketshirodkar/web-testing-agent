"""Build portable Python replays from recorded browser actions and observed evidence."""

import json
from pathlib import Path
import re
from urllib.parse import urlparse

from agent.browser import session


class InvalidReplay(ValueError):
    """The candidate does not identify a reproducible trace observation."""


_FIELDS = (
    "accessibility_summary",
    "console_errors",
    "failed_requests",
    "network_posts",
    "unlabeled_controls",
    "security_gaps",
    "duration_ms",
    "layout_issues",
)
_PAGE_ACTIONS = ("click", "double_click", "type", "select", "wait")
_MAX_PAGE_ACTIONS = 12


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


def _step_index(history, step):
    for index, row in enumerate(history):
        if row is step:
            return index
    number = step.get("step")
    if isinstance(number, int) and 1 <= number <= len(history):
        return number - 1
    return None


def _page_url(row, base_url=""):
    page = str((row.get("observation") or {}).get("url") or "").split("#")[0].strip()
    if page.startswith("/") and base_url:
        page = str(base_url).rstrip("/") + page
    return page


def _password_ref(history, role):
    wanted = str(role or "").casefold()
    fallback = ""
    for row in history:
        action = row.get("action") or {}
        if action.get("type") != "type":
            continue
        if "password" not in str(action.get("target") or "").casefold():
            continue
        value = str(action.get("value") or "")
        if value.startswith("${WTA_PASSWORD_") and value.endswith("}"):
            if str(row.get("role") or "").casefold() == wanted:
                return value
            fallback = fallback or value
    token = re.sub(r"[^A-Z0-9]+", "_", str(role or "member").upper()).strip("_")
    return f"${{WTA_PASSWORD_WORKSPACE_{token}}}" if token else fallback


def _email_for_role(history, role, email):
    if str(email or "").strip():
        return str(email).strip()
    wanted = str(role or "").casefold()
    for row in history:
        action = row.get("action") or {}
        if action.get("type") != "type":
            continue
        if "email" not in str(action.get("target") or "").casefold():
            continue
        if str(row.get("role") or "").casefold() == wanted:
            return str(action.get("value") or "")
    return ""


def _complete_signins(history):
    """Every completed Email / Continue / Password / workspace sequence."""
    collected = []
    role = None
    results = []
    for row in history:
        if row.get("outcome") != "ok":
            continue
        action = dict(row.get("action") or {})
        kind = action.get("type")
        target = str(action.get("target") or "").casefold()
        if kind == "type" and "email" in target:
            collected = [action]
            role = row.get("role")
        elif collected and kind == "click" and "continue" in target:
            collected.append(action)
        elif len(collected) >= 2 and kind == "type" and "password" in target:
            collected.append(action)
        elif len(collected) >= 3 and kind == "click" and "workspace" in target:
            collected.append(action)
            results.append((str(role or ""), [dict(item) for item in collected]))
            collected = []
            role = None
    return results


def _rewrite_signin(template, email, password):
    actions = []
    for action in template:
        copied = dict(action)
        target = str(copied.get("target") or "").casefold()
        if copied.get("type") == "type" and "email" in target and email:
            copied["value"] = email
        if copied.get("type") == "type" and "password" in target and password:
            copied["value"] = password
        actions.append(copied)
    return actions


def _signin_email(actions):
    for action in actions:
        if action.get("type") == "type" and "email" in str(action.get("target") or "").casefold():
            return str(action.get("value") or "")
    return ""


def _signin_actions(history, role, email=None):
    """Sign-in whose email matches the finding, else this role, else a rewritten template."""
    wanted_email = str(email or "").strip().casefold()
    wanted_role = str(role or "").casefold()
    sequences = _complete_signins(history)
    email_match = []
    role_match = []
    for seq_role, actions in sequences:
        if wanted_email and _signin_email(actions).casefold() == wanted_email:
            email_match = actions
        if seq_role.casefold() == wanted_role:
            role_match = actions
    if email_match:
        return email_match
    template = role_match or (sequences[-1][1] if sequences else [
        {"type": "type", "target": "Email", "value": ""},
        {"type": "click", "target": "Continue", "value": ""},
        {"type": "type", "target": "Password", "value": ""},
        {"type": "click", "target": "Go to workspace", "value": ""},
    ])
    return _rewrite_signin(
        template,
        _email_for_role(history, role, email),
        _password_ref(history, role),
    )


def _is_auth_action(action):
    target = str(action.get("target") or "").casefold()
    return action.get("type") == "type" and ("email" in target or "password" in target)


def _same_page_actions(history, last, base_url):
    """Recorded ok actions on the page where the final step began, ending with the final step.

    Returns (actions, page_url). Empty actions mean the final step changed the
    page (navigate, back, new tab, or a click that moved), so opening its URL
    is the replay.
    """
    end = _step_index(history, last)
    final = dict(last.get("action") or {})
    if end is None or end == 0 or final.get("type") not in _PAGE_ACTIONS + ("refresh",):
        return [], ""
    page = _page_url(history[end - 1], base_url)
    if _page_url(last, base_url) != page:
        return [], ""
    actions = []
    for index in range(end - 1, 0, -1):
        row = history[index]
        if row.get("outcome") != "ok":
            continue
        action = dict(row.get("action") or {})
        if action.get("type") not in _PAGE_ACTIONS or _is_auth_action(action):
            break
        if _page_url(row, base_url) != page or _page_url(history[index - 1], base_url) != page:
            break
        actions.append(action)
        if len(actions) >= _MAX_PAGE_ACTIONS:
            break
    actions.reverse()
    return actions + [final], page


def _bootstrap_actions(history, steps, base_url, role="member", field=None, match=None, email=None):
    """Sign in, open the page where the symptom began, and repeat the recorded page actions."""
    prefix = [{"type": "navigate", "target": base_url, "value": ""}]
    prefix.extend(_signin_actions(history, role, email))
    ok_steps = [step for step in steps if step.get("outcome") == "ok"]
    last = None
    if match and field:
        for step in reversed(ok_steps):
            if match in str((step.get("observation") or {}).get(field, "")):
                last = step
                break
    if last is None and ok_steps:
        last = ok_steps[-1]
    if last is None:
        return prefix
    actions, page = _same_page_actions(history, last, base_url)
    if field in ("console_errors", "failed_requests") and (last.get("action") or {}).get("type") == "refresh":
        # A reload is the same as opening the page; load-time errors need nothing else.
        actions = []
    url = page if actions else _page_url(last, base_url)
    if url and _same_origin(url, base_url) and not _is_navigate_to(prefix[-1], url):
        prefix.append({"type": "navigate", "target": url, "value": ""})
    prefix.extend(actions)
    return prefix


def make_replay(finding, history, base_url, directory):
    # The model selects evidence, never executable source or a filesystem path.
    try:
        plan = json.loads(finding.replay_script)
        ids = plan["steps"]
        field = plan["field"]
        match = plan["contains"]
    except (KeyError, ValueError, TypeError):
        raise InvalidReplay("invalid_plan_json_or_missing_fields")
    if field not in _FIELDS:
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
    min_count = plan.get("min_count", 1) if isinstance(plan, dict) else 1
    if type(min_count) is not int or min_count < 1:
        raise InvalidReplay("invalid_min_count")
    actions = _bootstrap_actions(
        history,
        steps,
        base_url,
        role=finding.role or "member",
        field=field,
        match=match,
        email=finding.account_email,
    )
    spec = dict(
        base_url=base_url,
        role=finding.role or "member",
        actions=actions,
        field=field,
        match=match,
        min_count=min_count,
    )
    if field == "duration_ms":
        min_ms = plan.get("min_ms") if isinstance(plan, dict) else None
        if type(min_ms) is not int:
            try:
                min_ms = int(float(match))
            except (TypeError, ValueError):
                min_ms = 1
        spec["min_ms"] = min_ms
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
            browser.start(SPEC.get("role") or "member")
            observation = None
            for index, action in enumerate(SPEC["actions"]):
                action = dict(action)
                stage = f"browser_action_{index + 1}"
                value = action.get("value")
                if action["type"] == "type" and isinstance(value, str) and value.startswith("${WTA_PASSWORD_") and value.endswith("}"):
                    stage = f"credential_for_action_{index + 1}"
                    action = dict(action, value=os.environ[value[2:-1]])
                    stage = f"browser_action_{index + 1}"
                observation = browser.do(action)
            if observation is None:
                observation = browser.observe()
            seen = observation.get(SPEC["field"], "")
            if SPEC["field"] == "network_posts":
                hits = [item for item in (seen or []) if isinstance(item, dict) and SPEC["match"] in str(item.get("url") or "")]
                reproduced = len(hits) >= int(SPEC.get("min_count") or 1)
            elif SPEC["field"] == "duration_ms":
                try:
                    reproduced = float(seen or 0) >= float(SPEC.get("min_ms") or SPEC["match"])
                except (TypeError, ValueError):
                    reproduced = False
            else:
                reproduced = SPEC["match"] in str(seen)
        except Exception as exc:
            print(f"WTA_INCONCLUSIVE {stage} {type(exc).__name__}", file=sys.stderr)
            sys.exit(2)
        finally:
            browser.stop()
        sys.exit(42 if reproduced else 0)
"""
