"""Playwright session shared by the testing agent and the baselines.

One browser, one context per role. Cookies and storage do not cross roles.
Screenshots land in ``{screenshot_dir}/shots/NNN.png``. The observation stores
the run-relative path ``shots/NNN.png``.
"""

from __future__ import annotations

import re
import time
import urllib.parse
from pathlib import Path
from typing import NotRequired, TypedDict

ACTION_TYPES = (
    "click",
    "type",
    "select",
    "navigate",
    "back",
    "refresh",
    "new_tab",
    "switch_tab",
    "switch_role",
    "wait",
    "none",
)

ROLES = ("admin", "member", "guest")

# Role order is the preference when several accessible names match.
_CLICK_ROLES = (
    "button",
    "link",
    "menuitem",
    "tab",
    "checkbox",
    "radio",
    "switch",
    "option",
    "treeitem",
    "heading",
    "img",
    "cell",
    "row",
    "textbox",
    "searchbox",
    "combobox",
    "listbox",
)
_TYPE_ROLES = (
    "textbox",
    "searchbox",
    "combobox",
    "spinbutton",
    "slider",
    "checkbox",
    "radio",
    "switch",
    "button",
    "link",
)
_SELECT_ROLES = ("combobox", "listbox", "listitem")
_NAME_METHODS = (
    "get_by_placeholder",
    "get_by_text",
    "get_by_title",
    "get_by_alt_text",
)

_A11Y_LIMIT_BYTES = 8 * 1024
_MAX_CONSOLE_ERRORS = 100
_MAX_FAILED_REQUESTS = 100
_MAX_BUFFER = 500
_CREATE_POST_PATH = re.compile(r"/issues|/work-items", re.I)
_MAX_WAIT_MS = 30_000
_DEFAULT_WAIT_MS = 500
_CONSOLE_TEXT_LIMIT = 2000
_NAVIGATION_ACTIONS = {"navigate", "back", "refresh", "new_tab"}
# Playwright aria_snapshot lines look like: button "Continue" or - textbox "Email"
_SNAPSHOT_TARGET = re.compile(
    r"""^\s*(?:-\s*)?(?P<role>[A-Za-z][A-Za-z0-9]*)\s+["'](?P<name>.*)["']\s*$"""
)
_ARIA_ROLES = frozenset(_CLICK_ROLES + _TYPE_ROLES + _SELECT_ROLES)
_CRM_FIELDS = frozenset({
    "me",
    "currentUser",
    "createCompany",
    "createPerson",
    "createOpportunity",
    "company",
    "companies",
    "person",
    "people",
    "opportunity",
    "opportunities",
})


class FailedRequest(TypedDict):
    url: str
    status: int


class NetworkPost(TypedDict):
    url: str
    status: int
    method: str


class Observation(TypedDict):
    url: str
    status: int | None
    screenshot: str
    console_errors: list[str]
    failed_requests: list[FailedRequest]
    accessibility_summary: str
    duration_ms: NotRequired[int]
    network_posts: NotRequired[list[NetworkPost]]


def validate_action(action: object) -> dict:
    """Check an action dict and return ``{type, target, value}``.

    Raises TypeError or ValueError. Does not touch a browser.
    """
    if not isinstance(action, dict):
        raise TypeError("action must be a dict")
    if "type" not in action:
        raise ValueError("action requires 'type'")
    action_type = action["type"]
    if not isinstance(action_type, str) or action_type not in ACTION_TYPES:
        raise ValueError(f"unknown action type: {action_type!r}")
    target = action.get("target")
    value = action.get("value")
    _check_target_type(target)
    _check_value_type(value)
    if action_type in {"click", "type", "select"}:
        if not isinstance(target, str) or not target.strip():
            raise ValueError(f"{action_type} requires a string target")
    if action_type == "type" and value is None:
        raise ValueError("type requires value")
    if action_type == "select" and not _present(value):
        raise ValueError("select requires value")
    if action_type == "navigate" and not _url_source(target, value):
        raise ValueError("navigate requires a url in target or value")
    if action_type == "switch_tab" and not _present(target) and not _present(value):
        raise ValueError("switch_tab requires a tab index or url in target or value")
    if action_type == "switch_role" and target not in ROLES:
        raise ValueError(
            f"switch_role target must be one of {', '.join(ROLES)}; got {target!r}"
        )
    if action_type == "wait":
        if _present(target) and not isinstance(target, str):
            raise ValueError("wait target must be a string")
        if _present(value):
            _parse_wait_ms(value)
    return {"type": action_type, "target": target, "value": value}


# React keeps a value tracker on inputs. Setting the DOM value alone does not
# update component state, so buttons that depend on that state stay disabled.
_CONTROLLED_VALUE_JS = """(el, value) => {
  const field = el instanceof HTMLTextAreaElement || el instanceof HTMLInputElement;
  if (!field) return "skipped";
  const proto = el instanceof HTMLTextAreaElement
    ? HTMLTextAreaElement.prototype
    : HTMLInputElement.prototype;
  const descriptor = Object.getOwnPropertyDescriptor(proto, "value");
  const setter = descriptor && descriptor.set;
  if (setter) setter.call(el, value);
  else el.value = value;
  if (el._valueTracker) el._valueTracker.setValue("");
  el.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: value }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
  return "set";
}"""


def _commit_controlled_value(locator, text: str) -> None:
    evaluate = getattr(locator, "evaluate", None)
    if evaluate is None:
        return
    try:
        evaluate(_CONTROLLED_VALUE_JS, text)
    except Exception:
        return


def _split_snapshot_target(target: str) -> tuple[str | None, str]:
    """Turn ``button "Continue"`` into (button, Continue). Bare names stay as-is."""
    match = _SNAPSHOT_TARGET.match(target)
    if match is None:
        return None, target.strip()
    role = match.group("role").casefold()
    name = match.group("name").strip()
    if role not in _ARIA_ROLES or not name:
        return None, target.strip()
    return role, name


def _visible_first(locator):
    """First visible match, or None. Hidden controls still report count() > 0."""
    chain = getattr(locator, "locator", None)
    if callable(chain):
        try:
            visible = chain("visible=true")
        except Exception:
            visible = None
        if visible is not None:
            count = getattr(visible, "count", None)
            if callable(count) and count() > 0:
                return getattr(visible, "first", visible)
            return None
    count = getattr(locator, "count", None)
    if not callable(count) or count() <= 0:
        return None
    if getattr(locator, "hidden", False) or getattr(locator, "visible", True) is False:
        return None
    return getattr(locator, "first", locator)


def resolve_locator(page, target: str, *, kind: str = "click"):
    """Find a locator by accessible name, or by CSS when target starts with ``css=``."""
    if not isinstance(target, str) or not target.strip():
        raise ValueError("target must be a non-empty string")
    # css= is the contract's selector escape hatch. Anything else is a name.
    if target.startswith("css="):
        selector = target[4:]
        if not selector.strip():
            raise ValueError("css= target has an empty selector")
        locator = page.locator(selector)
        chain = getattr(locator, "locator", None)
        if callable(chain):
            try:
                return chain("visible=true")
            except Exception:
                pass
        return locator
    roles = {"click": _CLICK_ROLES, "type": _TYPE_ROLES, "select": _SELECT_ROLES}[kind]
    hinted_role, name = _split_snapshot_target(target)
    comment = _comment_locator(page, name, kind)
    if comment is not None:
        return comment
    search_roles = (hinted_role,) + tuple(role for role in roles if role != hinted_role) if hinted_role else roles
    if kind == "type":
        search_roles = tuple(role for role in search_roles if role != "button")
    for candidate in _name_aliases(name):
        for exact in (True, False):
            for role in search_roles:
                visible = _visible_first(page.get_by_role(role, name=candidate, exact=exact))
                if visible is not None:
                    return visible
            visible = _visible_first(page.get_by_label(candidate, exact=exact))
            if visible is not None:
                return visible
            for method_name in _NAME_METHODS:
                visible = _visible_first(getattr(page, method_name)(candidate, exact=exact))
                if visible is not None:
                    return visible
    raise LookupError(
        f"no element found for {target!r}. "
        "Pass an accessible name, or a CSS selector as css=<selector>."
    )


def _name_aliases(name: str) -> list[str]:
    names = [name]
    folded = name.casefold()
    if "comment" in folded:
        for alias in ("Add comment", "Add a comment", "Leave a comment", "Write a comment"):
            if alias.casefold() != folded:
                names.append(alias)
    return names


def _comment_locator(page, name: str, kind: str):
    if name.casefold() not in {"add comment", "add a comment"}:
        return None
    field = page.locator('[data-placeholder="Add comment"]')
    visible = _visible_first(field)
    if visible is not None:
        return visible
    return None


class BrowserSession:
    """Drives one Chromium browser for an agent run.

    ``start(role)`` opens a fresh context the first time that role is seen.
    A later ``start`` of the same role switches back and keeps its cookies.
    ``admin``, ``member``, and ``guest`` never share storage.

    Not thread-safe. Dialogs are accepted so a confirm cannot stall the run.
    ``screenshot_path`` is the absolute path of the last shot, or None.
    """

    def __init__(
        self,
        screenshot_dir: str | Path,
        *,
        base_url: str = "http://localhost:8080",
        headless: bool = True,
        timeout_ms: int = 15_000,
    ) -> None:
        self.screenshot_dir = Path(screenshot_dir)
        self.base_url = base_url
        self.headless = headless
        self.timeout_ms = timeout_ms
        self._shot = 0
        self._last_screenshot: Path | None = None
        self._playwright = None
        self._browser = None
        self._crm_events = {}
        self._journey_events = {}
        self._finished_ids: set[int] = set()
        self._slots: dict[str, dict] = {}
        self._role: str | None = None
        self._wired: set[int] = set()
        self._console: list[tuple[int | None, str]] = []
        self._failed: list[tuple[int | None, FailedRequest]] = []
        self._posts: list[tuple[int | None, NetworkPost]] = []
        self._doc_status: dict[int, int | None] = {}

    @property
    def screenshot_path(self) -> str | None:
        if self._last_screenshot is None:
            return None
        return str(self._last_screenshot)

    @property
    def role(self) -> str | None:
        return self._role

    def start(self, role: str) -> None:
        if not isinstance(role, str) or role not in ROLES:
            raise ValueError(f"role must be one of {', '.join(ROLES)}; got {role!r}")
        self._ensure_browser()
        if role not in self._slots:
            # First start for this role is a fresh context. Later starts reuse it.
            context = self._browser.new_context(
                viewport={"width": 1280, "height": 720},
                base_url=self.base_url,
            )
            context.set_default_timeout(self.timeout_ms)
            context.set_default_navigation_timeout(self.timeout_ms)
            context.on("page", self._wire_page)
            # Twenty GraphQL often has request.frame is None; the context
            # listener still sees those responses.
            if getattr(self, "coverage_target", "plane") == "twenty":
                context.on("requestfinished", self._on_finished)
            page = context.new_page()
            self._wire_page(page)
            self._slots[role] = {"context": context, "active": 0}
        self._role = role

    @property
    def page(self):
        return self._current_page()

    def observe(self):
        """Capture the page left on screen after a failed UI operation."""
        return self._observe(self._current_page(), None)

    def do(self, action: dict) -> Observation:
        normalized = validate_action(action)
        kind = normalized["type"]
        # A role switch can be the first call. start() does not need a page.
        if kind == "switch_role":
            self._perform(None, normalized)
            page = self._current_page()
            self._settle(page, kind)
            return self._observe(page, None)
        page = self._current_page()
        context = page.context
        self._doc_status[id(context)] = None
        url_before = page.url
        # Settle is included. Screenshot time is not.
        timed = kind in {"navigate", "back", "refresh"}
        started = time.perf_counter()
        explicit_status = self._perform(page, normalized)
        page = self._current_page()
        self._settle(page, kind)
        elapsed_ms = _millis_since(started)
        status = self._pick_status(
            page.context,
            explicit_status,
            url_before,
            page.url,
            kind,
        )
        observation = self._observe(page, status)
        if timed:
            observation["duration_ms"] = elapsed_ms
        return observation

    def stop(self) -> None:
        slots = list(self._slots.values())
        self._slots.clear()
        self._role = None
        for slot in slots:
            try:
                slot["context"].close()
            except Exception:
                pass
        browser = self._browser
        self._browser = None
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass
        playwright = self._playwright
        self._playwright = None
        if playwright is not None:
            try:
                playwright.stop()
            except Exception:
                pass
        self._crm_events.clear()
        self._journey_events.clear()
        self._finished_ids.clear()
        self._wired.clear()
        self._console.clear()
        self._failed.clear()
        self._posts.clear()
        self._doc_status.clear()

    def __enter__(self) -> BrowserSession:
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.stop()
        return False

    def _ensure_browser(self) -> None:
        if self._browser is not None:
            return
        from playwright.sync_api import sync_playwright

        self._playwright = sync_playwright().start()
        try:
            self._browser = self._playwright.chromium.launch(headless=self.headless)
        except Exception:
            self._playwright.stop()
            self._playwright = None
            raise

    def _current_page(self):
        if self._role is None or self._role not in self._slots:
            raise RuntimeError("call start(role) before do()")
        slot = self._slots[self._role]
        pages = list(slot["context"].pages)
        if not pages:
            raise RuntimeError("no open pages")
        active = slot["active"]
        if active < 0 or active >= len(pages):
            active = 0
            slot["active"] = 0
        return pages[active]

    def _perform(self, page, action: dict) -> int | None:
        kind = action["type"]
        target = action["target"]
        value = action["value"]
        if kind == "click":
            resolve_locator(page, target, kind="click").click(timeout=self.timeout_ms)
            return None
        if kind == "type":
            text = value if isinstance(value, str) else str(value)
            locator = resolve_locator(page, target, kind="type")
            click = getattr(locator, "click", None)
            if callable(click):
                try:
                    click(timeout=min(3_000, self.timeout_ms))
                except Exception:
                    pass
            locator.fill(text, timeout=self.timeout_ms)
            # fill() paints the DOM. React controlled inputs ignore that unless
            # the native value setter runs and an input event bubbles.
            _commit_controlled_value(locator, text)
            page.wait_for_timeout(100)
            return None
        if kind == "select":
            chosen = value if isinstance(value, str) else str(value)
            _select_option(resolve_locator(page, target, kind="select"), chosen, self.timeout_ms)
            return None
        if kind == "navigate":
            response = page.goto(
                self._action_url(target, value),
                wait_until="load",
                timeout=self.timeout_ms,
            )
            return _response_status(response)
        if kind == "back":
            response = page.go_back(wait_until="load", timeout=self.timeout_ms)
            return _response_status(response)
        if kind == "refresh":
            response = page.reload(wait_until="load", timeout=self.timeout_ms)
            return _response_status(response)
        if kind == "new_tab":
            return self._new_tab(page, target, value)
        if kind == "switch_tab":
            self._switch_tab(page, target, value)
            return None
        if kind == "switch_role":
            self.start(target if isinstance(target, str) else str(target))
            return None
        if kind == "wait":
            self._wait(page, target, value)
            return None
        return None

    def _new_tab(self, page, target, value) -> int | None:
        context = page.context
        new_page = context.new_page()
        self._wire_page(new_page)
        pages = list(context.pages)
        slot = self._slots[self._role]
        try:
            slot["active"] = pages.index(new_page)
        except ValueError:
            slot["active"] = max(0, len(pages) - 1)
        if not _present(target) and not _present(value):
            return None
        response = new_page.goto(
            self._action_url(target, value),
            wait_until="load",
            timeout=self.timeout_ms,
        )
        return _response_status(response)

    def _switch_tab(self, page, target, value) -> None:
        raw = target if _present(target) else value
        pages = list(page.context.pages)
        index = _tab_index(pages, raw)
        self._slots[self._role]["active"] = index
        bring = getattr(pages[index], "bring_to_front", None)
        if callable(bring):
            try:
                bring()
            except Exception:
                pass

    def _wait(self, page, target, value) -> None:
        timeout = _parse_wait_ms(value) if _present(value) else None
        if _present(target):
            locator = resolve_locator(page, str(target), kind="click")
            locator.wait_for(
                state="visible",
                timeout=self.timeout_ms if timeout is None else timeout,
            )
            return
        page.wait_for_timeout(_DEFAULT_WAIT_MS if timeout is None else timeout)

    def _action_url(self, target, value) -> str:
        raw = _url_source(target, value)
        if raw is None:
            raise ValueError("navigate requires a url in target or value")
        return _resolve_url(self.base_url, raw)

    def _settle(self, page, action_type: str) -> None:
        try:
            page.wait_for_load_state("domcontentloaded", timeout=min(5_000, self.timeout_ms))
        except Exception:
            pass
        if action_type in _NAVIGATION_ACTIONS or action_type == "click":
            try:
                page.wait_for_load_state("networkidle", timeout=3_000)
            except Exception:
                pass

    def _pick_status(self, context, explicit, url_before: str, url_after: str, action_type: str):
        if explicit is not None:
            return explicit
        observed = self._doc_status.get(id(context))
        if action_type in {"navigate", "back", "refresh"}:
            return observed
        if url_after != url_before and observed is not None:
            return observed
        return None

    def _observe(self, page, status: int | None) -> Observation:
        screenshot = self._shoot(page)
        summary = self._accessibility(page)
        console_errors, failed_requests, network_posts = self._drain(page.context)
        crm = self._take_bucket(self._crm_events, page)
        journeys = self._take_bucket(self._journey_events, page)
        self._finished_ids.clear()
        return {
            "url": page.url,
            "status": status,
            "screenshot": screenshot,
            "console_errors": console_errors,
            "failed_requests": failed_requests,
            "accessibility_summary": summary,
            **({"network_posts": network_posts} if network_posts else {}),
            **({"crm_events": crm} if crm is not None else {}),
            **({"journey_events": journeys} if journeys is not None else {}),
        }

    def _take_bucket(self, store, page):
        for key in self._owner_keys(page=page):
            if key in store:
                return store.pop(key)
        return None

    def _owner_keys(self, request=None, page=None) -> list[int]:
        pages = []
        if request is not None:
            try:
                frame = request.frame
            except Exception:
                frame = None
            if frame is not None:
                try:
                    pages.append(frame.page)
                except Exception:
                    pass
        if page is not None:
            pages.append(page)
        try:
            pages.append(self._current_page())
        except Exception:
            pass
        keys: list[int] = []
        seen: set[int] = set()

        def add(key):
            if key is not None and key not in seen:
                seen.add(key)
                keys.append(key)

        for candidate in pages:
            context = None
            try:
                context = candidate.context
            except Exception:
                context = None
            if context is not None:
                for slot in self._slots.values():
                    stored = slot.get("context")
                    if stored is context:
                        add(id(stored))
                add(id(context))
            add(_context_id(candidate))
        return keys

    def _shoot(self, page) -> str:
        self._shot += 1
        relative = f"shots/{self._shot:03d}.png"
        path = self.screenshot_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        masks = [page.locator('input[type="password"], input[autocomplete*="password"]')]
        for password in getattr(self, "screenshot_secrets", ()):
            masks.append(page.get_by_text(password, exact=False))
        page.screenshot(path=str(path), type="png", mask=masks)
        self._last_screenshot = path.resolve()
        return relative

    def _accessibility(self, page) -> str:
        try:
            snapshot = getattr(page, "aria_snapshot", None)
            if snapshot is None:
                snapshot = page.locator("body").aria_snapshot
            text = snapshot(timeout=self.timeout_ms) or ""
        except Exception:
            text = ""
        return _truncate(text, _A11Y_LIMIT_BYTES)

    def _drain(self, context) -> tuple[list[str], list[FailedRequest], list[NetworkPost]]:
        context_id = id(context)
        console: list[str] = []
        kept_console: list[tuple[int | None, str]] = []
        for owner, text in self._console:
            if owner == context_id or owner is None:
                console.append(text)
            else:
                kept_console.append((owner, text))
        failed: list[FailedRequest] = []
        kept_failed: list[tuple[int | None, FailedRequest]] = []
        for owner, item in self._failed:
            if owner == context_id or owner is None:
                failed.append({"url": item["url"], "status": item["status"]})
            else:
                kept_failed.append((owner, item))
        posts: list[NetworkPost] = []
        kept_posts: list[tuple[int | None, NetworkPost]] = []
        for owner, item in self._posts:
            if owner == context_id or owner is None:
                posts.append(
                    {"url": item["url"], "status": item["status"], "method": item["method"]}
                )
            else:
                kept_posts.append((owner, item))
        self._console = kept_console
        self._failed = kept_failed
        self._posts = kept_posts
        return _cap_console(console), failed[:_MAX_FAILED_REQUESTS], posts[:_MAX_FAILED_REQUESTS]

    def _wire_page(self, page) -> None:
        if page is None:
            return
        key = id(page)
        if key in self._wired:
            return
        self._wired.add(key)
        page.on("console", self._on_console)
        page.on("response", self._on_response)
        page.on("requestfinished", self._on_finished)
        page.on("dialog", _accept_dialog)

    def _on_console(self, msg) -> None:
        try:
            if msg.type != "error":
                return
            if len(self._console) >= _MAX_BUFFER:
                return
            page = getattr(msg, "page", None)
            text = msg.text or ""
            if len(text) > _CONSOLE_TEXT_LIMIT:
                text = text[:_CONSOLE_TEXT_LIMIT] + "…"
            self._console.append((_context_id(page), text))
        except Exception:
            return

    def _capture_crm(self, request):
        response = request.response()
        if response is None or response.status != 200:
            return
        body = response.json()
        payloads = body if isinstance(body, list) else [body]
        keys = self._owner_keys(request=request)
        if not keys:
            return
        events = None
        for payload in payloads:
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
                continue
            denied = bool(payload.get("errors"))
            for field, data in payload["data"].items():
                if field not in _CRM_FIELDS:
                    continue
                if events is None:
                    events = self._crm_events.setdefault(keys[0], [])
                if len(events) < 128:
                    event = {"field": field, "rows": [_crm_row(item) for item in _graphql_rows(data)]}
                    if denied:
                        event["denied"] = True
                    events.append(event)

    def _on_finished(self, request):
        """Store minimal facts for scoring. Ignore all unrelated response bodies."""
        marker = id(request)
        if marker in self._finished_ids:
            return
        self._finished_ids.add(marker)
        url = urllib.parse.urlsplit(request.url)
        origin = urllib.parse.urlsplit(self.base_url)
        if (url.scheme, url.netloc) != (origin.scheme, origin.netloc):
            return
        path = url.path
        if getattr(self, "coverage_target", "plane") == "twenty":
            if _is_graphql_request(request, path):
                try:
                    self._capture_crm(request)
                except Exception:
                    pass
            return
        if not (path == "/api/users/me/" or re.fullmatch(
            r"/api/workspaces/[^/]+/projects/(?:details/|[^/]+/(?:"
            r"(?:issues|work-items)/(?:[^/]+/(?:(?:comments|history)/)?)?|cycles/[^/]+/cycle-issues/))?", path
        )):
            return
        try:
            owner = self._owner_keys(request=request)
            owner = owner[0] if owner else _context_id(request.frame.page)
        except Exception:
            return
        if owner is None:
            return
        response = request.response()
        if response is None:
            return
        try:
            body = response.json()
        except Exception:
            body = None
        rows = body.get("results", [body]) if isinstance(body, dict) else body

        def fields(row):
            result = {}
            for key in ("id", "name", "state", "description_html", "issue", "email", "created_by"):
                value = row.get(key)
                if isinstance(value, str):
                    result[key] = value.lower() if key == "email" else value[:2048]
            return result

        event = {"method": request.method, "path": path, "status": response.status,
                 "rows": [fields(row) for row in rows[:250] if isinstance(row, dict)]
                         if isinstance(rows, list) else []}
        if request.method == "GET" and path.endswith("/cycle-issues/"):
            event["complete_list"] = isinstance(body, list) and len(body) <= 250
        if request.method in ("POST", "PUT", "PATCH"):
            try:
                data = request.post_data_json
            except Exception:
                data = None
            if isinstance(data, dict):
                event["changes"] = {k: v for k, v in fields(data).items()
                                    if k in ("name", "state", "description_html")}
                issues = data.get("issues")
                if isinstance(issues, list):
                    event["added"] = [v for v in issues[:100] if isinstance(v, str)]
        bucket = self._journey_events.setdefault(owner, [])
        if len(bucket) < 128:
            bucket.append(event)

    def _on_response(self, response) -> None:
        try:
            status = int(response.status)
            url = str(response.url)
        except Exception:
            return
        page = None
        navigation = False
        method = "GET"
        try:
            request = response.request
            method = str(getattr(request, "method", None) or "GET").upper()
            frame = response.frame
            page = frame.page
            navigation = bool(request.is_navigation_request()) and frame == page.main_frame
        except Exception:
            navigation = False
        owner = _context_id(page)
        if status >= 400 and len(self._failed) < _MAX_BUFFER:
            self._failed.append((owner, {"url": url, "status": status}))
        if _is_create_post(url, method, status, self.base_url) and len(self._posts) < _MAX_BUFFER:
            self._posts.append((owner, {"url": url, "status": status, "method": method}))
        if navigation and owner is not None:
            self._doc_status[owner] = status


def _millis_since(started: float) -> int:
    return max(0, int((time.perf_counter() - started) * 1000))


def _accept_dialog(dialog) -> None:
    try:
        dialog.accept()
    except Exception:
        pass


def _context_id(page) -> int | None:
    if page is None:
        return None
    try:
        return id(page.context)
    except Exception:
        return None


def _select_option(locator, value: str, timeout_ms: int) -> None:
    errors: list[str] = []
    for kwargs in ({"label": value}, {"value": value}):
        try:
            locator.select_option(**kwargs, timeout=timeout_ms)
            return
        except Exception as exc:
            errors.append(str(exc))
    detail = errors[-1] if errors else "no matching option"
    raise ValueError(f"could not select {value!r}: {detail}")


def _response_status(response) -> int | None:
    if response is None:
        return None
    try:
        return int(response.status)
    except Exception:
        return None


def _check_target_type(target) -> None:
    if target is None:
        return
    if isinstance(target, bool) or not isinstance(target, (str, int)):
        raise TypeError("target must be a string, int, or null")


def _check_value_type(value) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise TypeError("value must be a string, number, or null")


def _present(value) -> bool:
    if value is None or isinstance(value, bool):
        return False
    if isinstance(value, str) and value.strip() == "":
        return False
    return True


def _url_source(target, value) -> str | None:
    for candidate in (target, value):
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return None


def _resolve_url(base_url: str, raw: str) -> str:
    base = urllib.parse.urlsplit(base_url)
    destination = urllib.parse.urljoin(base_url.rstrip("/") + "/", raw.strip())
    target = urllib.parse.urlsplit(destination)
    if (target.scheme not in ("http", "https") or (target.scheme, target.netloc) !=
            (base.scheme, base.netloc) or "\\" in destination or target.username is not None):
        raise ValueError("Navigation must stay on the configured application origin")
    return destination


def _is_create_post(url: str, method: str, status: int, base_url: str) -> bool:
    """True for a same-origin POST/PUT that created a work item."""
    if method not in {"POST", "PUT"} or status not in (200, 201):
        return False
    if not _CREATE_POST_PATH.search(url or ""):
        return False
    origin = urllib.parse.urlsplit(base_url)
    target = urllib.parse.urlsplit(url)
    return (target.scheme, target.netloc) == (origin.scheme, origin.netloc)


def _parse_wait_ms(value) -> int:
    if isinstance(value, bool):
        raise ValueError("wait value must be milliseconds")
    if isinstance(value, (int, float)):
        milliseconds = int(value)
    elif isinstance(value, str):
        try:
            milliseconds = int(float(value.strip()))
        except ValueError as exc:
            raise ValueError(f"wait value must be milliseconds, got {value!r}") from exc
    else:
        raise ValueError(f"wait value must be milliseconds, got {value!r}")
    if milliseconds < 0:
        raise ValueError("wait milliseconds must be >= 0")
    if milliseconds > _MAX_WAIT_MS:
        raise ValueError(f"wait exceeds {_MAX_WAIT_MS} ms")
    return milliseconds


def _tab_index(pages, raw) -> int:
    if isinstance(raw, int) and not isinstance(raw, bool):
        index = raw
    elif isinstance(raw, str) and _is_int_text(raw):
        index = int(raw.strip())
    else:
        text = "" if raw is None else str(raw)
        for index, candidate in enumerate(pages):
            url = getattr(candidate, "url", "") or ""
            if text and text in url:
                return index
        known = [getattr(candidate, "url", "") for candidate in pages]
        raise ValueError(f"no tab matching {text!r}; open tabs: {known}")
    if index < 0 or index >= len(pages):
        raise ValueError(f"tab index {index} out of range; {len(pages)} tab(s) open")
    return index


def _is_int_text(value: str) -> bool:
    text = value.strip()
    if text.startswith("-"):
        text = text[1:]
    return bool(text) and text.isdigit()


def _truncate(text: str, limit: int) -> str:
    raw = text.encode("utf-8")
    if len(raw) <= limit:
        return text
    clipped = raw[:limit].decode("utf-8", errors="ignore")
    newline = clipped.rfind("\n")
    if newline >= limit // 2:
        clipped = clipped[:newline]
    return clipped + "\n… truncated"


def _cap_console(items: list[str]) -> list[str]:
    if len(items) <= _MAX_CONSOLE_ERRORS:
        return items
    extra = len(items) - _MAX_CONSOLE_ERRORS
    capped = items[:_MAX_CONSOLE_ERRORS]
    capped.append(f"… {extra} more console errors")
    return capped


def _graphql_rows(data):
    if data is None:
        return []
    if isinstance(data, dict):
        if isinstance(data.get("edges"), list):
            data = [edge.get("node") for edge in data["edges"][:250] if isinstance(edge, dict)]
        elif isinstance(data.get("nodes"), list):
            data = data["nodes"]
        elif isinstance(data.get("records"), list):
            data = data["records"]
        else:
            data = [data]
    if not isinstance(data, list):
        return []
    return [row for row in data[:250] if isinstance(row, dict)]


def _nested_email(item):
    if isinstance(item, str):
        return item if "@" in item else None
    if isinstance(item, list):
        for part in item:
            found = _nested_email(part)
            if found:
                return found
        return None
    if not isinstance(item, dict):
        return None
    for key in ("email", "userEmail", "primaryEmail", "emails"):
        found = _nested_email(item.get(key))
        if found:
            return found
    user = item.get("user")
    if isinstance(user, dict):
        return _nested_email(user)
    return None


def _crm_row(item):
    row = {key: item[key] for key in ("id", "companyId", "pointOfContactId")
           if isinstance(item.get(key), str)}
    name = item.get("name")
    if isinstance(name, str):
        row["name"] = name
    elif isinstance(name, dict):
        joined = " ".join(
            part for part in (name.get("firstName"), name.get("lastName"))
            if isinstance(part, str) and part.strip()
        )
        if joined:
            row["name"] = joined
    email = _nested_email(item)
    if email:
        row["email"] = email
    for relation in ("company", "pointOfContact"):
        related = item.get(relation)
        if isinstance(related, dict) and isinstance(related.get("id"), str):
            row[relation + "Id"] = related["id"]
    if "people" in item:
        row["people"] = [
            person["id"] for person in _graphql_rows(item["people"])
            if isinstance(person.get("id"), str)
        ]
    return row


def _post_json(request):
    try:
        return request.post_data_json
    except Exception:
        return None


def _is_graphql_request(request, path: str) -> bool:
    lowered = (path or "").casefold()
    if "/graphql" in lowered:
        return True
    body = _post_json(request)
    payloads = body if isinstance(body, list) else [body]
    for payload in payloads:
        if isinstance(payload, dict) and (
            isinstance(payload.get("query"), str) or payload.get("operationName")
        ):
            return True
    return False

SPEC = {'base_url': 'http://localhost:8080', 'role': 'member', 'actions': [{'type': 'navigate', 'target': 'http://localhost:8080', 'value': ''}, {'type': 'type', 'target': 'Email', 'value': 'member@example.com'}, {'type': 'click', 'target': 'Continue', 'value': ''}, {'type': 'type', 'target': 'Password', 'value': '${WTA_PASSWORD_WORKSPACE_MEMBER}'}, {'type': 'click', 'target': 'Go to workspace', 'value': ''}, {'type': 'navigate', 'target': 'http://localhost:8080/qa/projects/1749c25e-a8c7-436d-b7f0-484a7e8447b7/issues/', 'value': ''}, {'type': 'click', 'target': 'New work item', 'value': ''}, {'type': 'type', 'target': 'Title', 'value': 'Double submit test 2025-06-14'}, {'type': 'click', 'target': 'Save', 'value': ''}, {'type': 'click', 'target': 'Save', 'value': ''}], 'field': 'network_posts', 'match': '/issues/', 'duplicate_title': 'Double submit test 2025-06-14', 'unique_title': True}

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
