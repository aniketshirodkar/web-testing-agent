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


def _ui_url(url, base_url):
    """Map an API URL to the app path, or keep a page URL."""
    text = str(url or "").strip()
    if "/api/workspaces/" in text:
        text = text.replace("/api/workspaces/", "/")
    if text.startswith("/") and base_url:
        text = str(base_url).rstrip("/") + text
    return text


def _failed_ui_url(step, base_url):
    obs = step.get("observation") or {}
    for req in obs.get("failed_requests") or []:
        if not isinstance(req, dict):
            continue
        try:
            status = int(req.get("status") or 0)
        except (TypeError, ValueError):
            status = 0
        if status < 400:
            continue
        mapped = _ui_url(req.get("url") or "", base_url)
        if mapped and _same_origin(mapped, base_url):
            return mapped
    return ""


def _symptom_url(step, field, match, base_url):
    """Page that actually showed the symptom.

    Console leftovers can sit on a later route. A 4xx/5xx request URL maps
    to the UI that triggered it (pages API → /pages/).
    """
    if field in ("failed_requests", "console_errors"):
        mapped = _failed_ui_url(step, base_url)
        if mapped:
            return mapped
    page = str((step.get("observation") or {}).get("url") or "").strip()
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


def _comment_actions_before(history, last_step, role):
    """Type/click comment controls on the same page, immediately before a refresh."""
    end = _step_index(history, last_step)
    if end is None or end == 0:
        return []
    page = str((last_step.get("observation") or {}).get("url") or "").split("?")[0]
    extras = []
    for row in reversed(history[:end]):
        if row.get("outcome") != "ok":
            if extras:
                break
            continue
        url = str((row.get("observation") or {}).get("url") or "").split("?")[0]
        if page and url and url != page:
            break
        action = dict(row.get("action") or {})
        target = str(action.get("target") or "").casefold()
        if action.get("type") in ("type", "click") and "comment" in target:
            extras.append(action)
        elif extras:
            break
    extras.reverse()
    return extras


def _write_actions_for_match(last, match):
    """Guest detail autosave only shows Saving... after a title edit."""
    if "saving" not in str(match or "").casefold():
        return []
    text = str(((last.get("observation") or {}).get("accessibility_summary")) or "")
    if "work item title" not in text.casefold():
        return []
    return [
        {"type": "type", "target": "Work item title", "value": "Guest write check"},
    ]


_CREATE_PROJECT_OPENERS = frozenset({
    "create new project",
    "add project",
    "new project",
})


def _open_create_project_actions(last, match):
    """Re-open Create project so a placeholder-only name field is visible."""
    needle = str(match or "")
    text = str(((last.get("observation") or {}).get("accessibility_summary")) or "")
    combined = f"{needle}\n{text}".casefold()
    if "create project" not in combined and "new project" not in combined:
        return []
    if "project name" not in combined and "/placeholder" not in combined:
        if not re.search(r'textbox(?:\s+"name")?(?:\s+\[required\])?$', needle.strip(), re.I):
            return []
    action = last.get("action") or {}
    target = str(action.get("target") or "")
    if action.get("type") == "click" and target.casefold() in _CREATE_PROJECT_OPENERS:
        return [{"type": "click", "target": target, "value": ""}]
    return [{"type": "click", "target": "Create new project", "value": ""}]


def _create_item_actions(history, last, extra=None):
    """Open New work item, type a title, and click Save twice."""
    extra = extra or {}
    opener = "New work item"
    title_target = "Title"
    title_value = str(extra.get("duplicate_title") or "Double save item")
    save_target = "Save"
    end = _step_index(history, last)
    rows = history if end is None else history[: end + 1]
    for row in rows:
        action = dict(row.get("action") or {})
        kind = action.get("type")
        target = str(action.get("target") or "")
        folded = target.casefold()
        if kind == "click" and any(
            name in folded for name in ("new work item", "add work item", "create work item")
        ):
            opener = target
        if kind == "type" and ("title" in folded or folded.endswith("name") or '"name"' in folded):
            title_target = target
            if action.get("value"):
                title_value = str(action.get("value"))
        if kind == "click" and "save" in folded:
            save_target = target
    return [
        {"type": "click", "target": opener, "value": ""},
        {"type": "type", "target": title_target, "value": title_value},
        {"type": "click", "target": save_target, "value": ""},
        {"type": "click", "target": save_target, "value": ""},
    ]


def _bootstrap_actions(history, steps, base_url, role="member", field=None, match=None, email=None, extra=None):
    """Sign in, open the page that showed the symptom, replay comment+refresh if needed."""
    extra = extra or {}
    prefix = [{"type": "navigate", "target": base_url, "value": ""}]
    prefix.extend(_signin_actions(history, role, email))
    ok_steps = [step for step in steps if step.get("outcome") == "ok"]
    last = None
    if match and field:
        for step in reversed(ok_steps):
            blob = str((step.get("observation") or {}).get(field, ""))
            if match in blob:
                last = step
                break
    if last is None and ok_steps:
        last = ok_steps[-1]
    if last is None:
        return prefix
    url = _symptom_url(last, field, match, base_url)
    if url and _same_origin(url, base_url) and not _is_navigate_to(prefix[-1] if prefix else None, url):
        prefix.append({"type": "navigate", "target": url, "value": ""})
    if field in ("console_errors", "failed_requests"):
        return prefix
    if field == "network_posts" or extra.get("unique_title") or extra.get("duplicate_title"):
        prefix.extend(_create_item_actions(history, last, extra))
        return prefix
    if (last.get("action") or {}).get("type") == "refresh":
        prefix.extend(_comment_actions_before(history, last, role))
        prefix.append({"type": "refresh", "target": "", "value": ""})
    prefix.extend(_write_actions_for_match(last, match))
    prefix.extend(_open_create_project_actions(last, match))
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
    extra = {}
    if isinstance(plan, dict):
        if plan.get("duplicate_title"):
            extra["duplicate_title"] = str(plan["duplicate_title"])
        if plan.get("unique_title"):
            extra["unique_title"] = True
    if field not in ("accessibility_summary", "console_errors", "failed_requests", "network_posts"):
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
    blob = str(steps[-1]["observation"].get(field, ""))
    if field == "network_posts":
        blob = str([(step.get("observation") or {}).get("network_posts") for step in steps])
    if match not in blob:
        raise InvalidReplay("symptom_missing_from_final_observation")
    actions = _bootstrap_actions(
        history,
        steps,
        base_url,
        role=finding.role or "member",
        field=field,
        match=match,
        email=finding.account_email,
        extra=extra,
    )
    typed_title = next(
        (action.get("value") for action in actions
         if action.get("type") == "type" and action.get("target") == "Work item title"
         and action.get("value")),
        None,
    )
    spec = dict(
        base_url=base_url,
        role=finding.role or "member",
        actions=actions,
        field=field,
        match=typed_title or match,
    )
    spec.update(extra)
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
    import re
    import sys
    import tempfile
    import uuid
    with tempfile.TemporaryDirectory() as temp:
        browser = BrowserSession(temp, base_url=SPEC["base_url"])
        try:
            stage = "browser_start"
            browser.start(SPEC.get("role") or "member")
            replay_title = None
            if SPEC.get("unique_title"):
                replay_title = "replay-double-" + uuid.uuid4().hex[:8]
            actions = list(SPEC["actions"])
            index = 0
            observation = None
            while index < len(actions):
                action = dict(actions[index])
                stage = f"browser_action_{index + 1}"
                value = action.get("value")
                if action["type"] == "type" and isinstance(value, str) and value.startswith("${WTA_PASSWORD_") and value.endswith("}"):
                    stage = f"credential_for_action_{index + 1}"
                    action = dict(action, value=os.environ[value[2:-1]])
                    stage = f"browser_action_{index + 1}"
                if (
                    replay_title
                    and action.get("type") == "type"
                    and "title" in str(action.get("target") or "").casefold()
                ):
                    action = dict(action, value=replay_title)
                nxt = actions[index + 1] if index + 1 < len(actions) else None
                same_save = (
                    action.get("type") == "click"
                    and nxt
                    and nxt.get("type") == "click"
                    and str(action.get("target") or "") == str(nxt.get("target") or "")
                    and "save" in str(action.get("target") or "").casefold()
                )
                if same_save:
                    locator = resolve_locator(browser.page, action["target"], kind="click")
                    locator.evaluate("el => { el.click(); el.click(); }")
                    try:
                        browser.page.wait_for_timeout(1000)
                    except Exception:
                        pass
                    observation = browser.observe()
                    index += 2
                    continue
                observation = browser.do(action)
                index += 1
            if observation is None:
                observation = browser.observe()
            reproduced = SPEC["match"] in str(observation.get(SPEC["field"], ""))
            if SPEC["field"] == "network_posts" or SPEC.get("duplicate_title") or SPEC.get("unique_title"):
                posts = observation.get("network_posts") or []
                create = []
                for item in posts:
                    if not isinstance(item, dict):
                        continue
                    url = str(item.get("url") or "")
                    method = str(item.get("method") or "").upper()
                    try:
                        status = int(item.get("status") or 0)
                    except (TypeError, ValueError):
                        status = 0
                    if method in ("POST", "PUT") and ("/issues" in url.casefold() or "/work-items" in url.casefold()) and status in (200, 201):
                        create.append(item)
                title = replay_title or SPEC.get("duplicate_title") or ""
                text = str(observation.get("accessibility_summary") or "")
                reproduced = len(create) >= 2 or (bool(title) and text.count(title) >= 2)
                if not reproduced and title:
                    page = browser.page
                    found = re.search(r"https?://[^/]+/([^/]+)/projects/([^/]+)/", str(getattr(page, "url", "") or ""))
                    if found:
                        listed = page.context.request.get(
                            "%s/api/workspaces/%s/projects/%s/issues/"
                            % (SPEC["base_url"].rstrip("/"), found.group(1), found.group(2)),
                            timeout=10000,
                        )
                        payload = listed.json() if listed.status == 200 else []
                        rows = payload.get("results", payload) if isinstance(payload, dict) else payload
                        names = [row.get("name") for row in rows if isinstance(row, dict)]
                        reproduced = names.count(title) >= 2
        except Exception as exc:
            print(f"WTA_INCONCLUSIVE {stage} {type(exc).__name__}", file=sys.stderr)
            sys.exit(2)
        finally:
            browser.stop()
        sys.exit(42 if reproduced else 0)
"""
