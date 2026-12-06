"""Action validation without a browser, plus an optional localhost smoke test.

The smoke test runs only when RUN_BROWSER=1. It opens the landing page and
does not click, type, or submit anything.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

if __name__ == "__main__" and __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.browser import ACTION_TYPES, ROLES, BrowserSession, validate_action
from agent.browser.session import (
    _crm_row,
    _graphql_rows,
    _is_graphql_request,
    _nested_email,
    _security_gaps,
    _truncate,
)


def _none():
    return {"type": "none", "target": None, "value": None}


class FakeConsole:
    def __init__(self, kind: str, text: str, page):
        self.type = kind
        self.text = text
        self.page = page


class FakeFrame:
    def __init__(self, page):
        self._page = page

    @property
    def page(self):
        return self._page


class FakeRequest:
    def __init__(self, page, navigation: bool, method: str = "GET"):
        self._page = page
        self._navigation = navigation
        self.method = method

    @property
    def frame(self):
        return self._page.main_frame

    def is_navigation_request(self) -> bool:
        return self._navigation


class FakeResponse:
    def __init__(self, url: str, status: int, page, navigation: bool, method: str = "GET"):
        self.url = url
        self.status = status
        self.frame = page.main_frame
        self.request = FakeRequest(page, navigation, method)


class FakeLocator:
    def __init__(self, page, kind: str, target: str, **kwargs):
        self.page = page
        self.kind = kind
        self.target = target
        self.role = kwargs.get("role")
        self.exact = kwargs.get("exact", False)
        self.hidden = bool(kwargs.get("hidden", False))
        visible = kwargs.get("visible")
        if visible is None:
            self.visible = not self.hidden
        else:
            self.visible = bool(visible)
            if not self.visible:
                self.hidden = True
        self._empty = bool(kwargs.get("empty", False))

    def aria_snapshot(self, **kwargs):
        return self.page.aria_snapshot(**kwargs)

    def count(self) -> int:
        if self._empty:
            return 0
        return 1 if self.page.matches(self) else 0

    def locator(self, selector):
        if selector == "visible=true":
            hidden = self.hidden or self.visible is False or self._empty
            return FakeLocator(
                self.page,
                self.kind,
                self.target,
                role=self.role,
                exact=self.exact,
                hidden=hidden,
                visible=not hidden,
                empty=hidden,
            )
        return FakeLocator(self.page, "css", selector)

    @property
    def first(self):
        return self

    @property
    def last(self):
        return self

    def click(self, **kwargs):
        self.page.clicks.append(self)

    def fill(self, value, **kwargs):
        self.page.fills.append((self, value))

    def evaluate(self, expression, arg=None):
        self.page.evaluations.append((self, arg))

    def select_option(self, **kwargs):
        label = kwargs.get("label")
        value = kwargs.get("value")
        if label is not None:
            if label not in self.page.option_labels:
                raise RuntimeError(f"no option label {label}")
            self.page.selects.append(("label", label))
            return
        if value is not None:
            if value not in self.page.option_values:
                raise RuntimeError(f"no option value {value}")
            self.page.selects.append(("value", value))
            return
        raise RuntimeError("missing option")

    def wait_for(self, **kwargs):
        self.page.waited_for = kwargs


class FakePage:
    def __init__(self):
        self.url = "about:blank"
        self.main_frame = FakeFrame(self)
        self.context = None
        self.calls = []
        self.clicks = []
        self.fills = []
        self.evaluations = []
        self.selects = []
        self.role_names = set()
        self.hidden_role_names = set()
        self.labels = set()
        self.placeholders = set()
        self.texts = set()
        self.titles = set()
        self.alts = set()
        self.option_labels = set()
        self.option_values = set()
        self.aria = '- button "Save"\n'
        self.aria_error = None
        self.history = ["about:blank"]
        self.status_for_nav = 200
        self.waited = None
        self.waited_for = None
        self._listeners = {}

    def on(self, event, handler):
        self._listeners.setdefault(event, []).append(handler)

    def locator(self, selector):
        self.calls.append(("locator", selector))
        return FakeLocator(self, "css", selector)

    def get_by_role(self, role, name=None, exact=False):
        self.calls.append(("role", role, name, exact))
        hidden = bool(self.hidden_role_names) and _name_hit(
            self.hidden_role_names, role, name, exact
        )
        return FakeLocator(
            self, "role", name, role=role, exact=exact, hidden=hidden, visible=not hidden
        )

    def get_by_label(self, name, exact=False):
        self.calls.append(("label", name, exact))
        return FakeLocator(self, "label", name, exact=exact)

    def get_by_placeholder(self, name, exact=False):
        self.calls.append(("placeholder", name, exact))
        return FakeLocator(self, "placeholder", name, exact=exact)

    def get_by_text(self, name, exact=False):
        self.calls.append(("text", name, exact))
        return FakeLocator(self, "text", name, exact=exact)

    def get_by_title(self, name, exact=False):
        self.calls.append(("title", name, exact))
        return FakeLocator(self, "title", name, exact=exact)

    def get_by_alt_text(self, name, exact=False):
        self.calls.append(("alt", name, exact))
        return FakeLocator(self, "alt", name, exact=exact)

    def matches(self, locator: FakeLocator) -> bool:
        if locator.kind == "css":
            return True
        if locator.kind == "role":
            return _name_hit(self.role_names, locator.role, locator.target, locator.exact)
        pools = {
            "label": self.labels,
            "placeholder": self.placeholders,
            "text": self.texts,
            "title": self.titles,
            "alt": self.alts,
        }
        names = pools[locator.kind]
        if locator.exact:
            return locator.target in names
        needle = (locator.target or "").lower()
        return any(needle and needle in name.lower() for name in names)

    def goto(self, url, **kwargs):
        self.url = url
        self.history.append(url)
        return self._nav_response(url)

    def go_back(self, **kwargs):
        if len(self.history) <= 1:
            return None
        self.history.pop()
        self.url = self.history[-1]
        return self._nav_response(self.url)

    def reload(self, **kwargs):
        return self._nav_response(self.url)

    def screenshot(self, path, **kwargs):
        dest = Path(path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"\x89PNG\r\n\x1a\nfake")

    def wait_for_load_state(self, state="load", **kwargs):
        return None

    def wait_for_timeout(self, ms):
        self.waited = ms

    def aria_snapshot(self, **kwargs):
        if self.aria_error:
            raise RuntimeError(self.aria_error)
        return self.aria

    def bring_to_front(self):
        return None

    def emit_console(self, kind: str, text: str):
        message = FakeConsole(kind, text, self)
        for handler in self._listeners.get("console", []):
            handler(message)

    def emit_response(self, url: str, status: int, navigation: bool = False, method: str = "GET"):
        response = FakeResponse(url, status, self, navigation, method)
        for handler in self._listeners.get("response", []):
            handler(response)

    def _nav_response(self, url: str):
        response = FakeResponse(url, self.status_for_nav, self, navigation=True)
        for handler in self._listeners.get("response", []):
            handler(response)
        return response


def _name_hit(pairs, role, target, exact: bool) -> bool:
    if exact:
        return (role, target) in pairs
    needle = (target or "").lower()
    return any(pair_role == role and needle and needle in name.lower() for pair_role, name in pairs)


class FakeContext:
    def __init__(self):
        self.pages = []
        self.closed = False
        self._handlers = {}
        self.timeout = None

    def on(self, event, handler):
        self._handlers.setdefault(event, []).append(handler)

    def new_page(self):
        page = FakePage()
        page.context = self
        self.pages.append(page)
        for handler in self._handlers.get("page", []):
            handler(page)
        return page

    def set_default_timeout(self, ms):
        self.timeout = ms

    def set_default_navigation_timeout(self, ms):
        self.timeout = ms

    def close(self):
        self.closed = True


class FakeBrowser:
    def __init__(self):
        self.contexts = []
        self.closed = False

    def new_context(self, **kwargs):
        context = FakeContext()
        self.contexts.append(context)
        return context

    def close(self):
        self.closed = True


class FakePlaywright:
    def __init__(self):
        self.stopped = False

    def stop(self):
        self.stopped = True


class SecurityHeaderTests(unittest.TestCase):
    def test_missing_document_headers_are_gaps(self):
        self.assertEqual(
            _security_gaps({"content-type": "text/html"}),
            [
                "content-security-policy",
                "x-content-type-options",
                "x-frame-options",
                "referrer-policy",
            ],
        )

    def test_present_headers_are_not_gaps(self):
        self.assertEqual(
            _security_gaps({
                "Content-Security-Policy": "default-src 'self'",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
            }),
            [],
        )


class ValidateActionTests(unittest.TestCase):
    def test_accepts_every_contract_type(self):
        samples = [
            {"type": "click", "target": "Save", "value": None},
            {"type": "double_click", "target": "Save", "value": None},
            {"type": "type", "target": "Email", "value": "a@b.c"},
            {"type": "type", "target": "Email", "value": ""},
            {"type": "select", "target": "State", "value": "Open"},
            {"type": "navigate", "target": "http://localhost:8080", "value": None},
            {"type": "navigate", "target": None, "value": "/login"},
            {"type": "back", "target": None, "value": None},
            {"type": "refresh", "target": None, "value": None},
            {"type": "new_tab", "target": None, "value": None},
            {"type": "switch_tab", "target": 1, "value": None},
            {"type": "switch_tab", "target": None, "value": "inbox"},
            {"type": "switch_role", "target": "admin", "value": None},
            {"type": "wait", "target": None, "value": 200},
            {"type": "wait", "target": "Save", "value": "1000"},
            {"type": "none", "target": None, "value": None},
        ]
        seen = {validate_action(sample)["type"] for sample in samples}
        self.assertEqual(seen, set(ACTION_TYPES))

    def test_rejects_shape_and_unknown_type(self):
        with self.assertRaises(TypeError):
            validate_action(["click"])
        with self.assertRaises(ValueError):
            validate_action({"target": "Save"})
        with self.assertRaises(ValueError):
            validate_action({"type": "hover", "target": "Save", "value": None})
        with self.assertRaises(TypeError):
            validate_action({"type": "click", "target": {"css": "a"}, "value": None})
        with self.assertRaises(TypeError):
            validate_action({"type": "wait", "target": None, "value": True})

    def test_requires_fields_for_input_actions(self):
        for kind in ("click", "type", "select"):
            with self.assertRaises(ValueError):
                validate_action({"type": kind, "target": "  ", "value": "x"})
        with self.assertRaises(ValueError):
            validate_action({"type": "type", "target": "Email", "value": None})
        with self.assertRaises(ValueError):
            validate_action({"type": "select", "target": "State", "value": ""})
        with self.assertRaises(ValueError):
            validate_action({"type": "navigate", "target": None, "value": None})
        with self.assertRaises(ValueError):
            validate_action({"type": "switch_tab", "target": "", "value": None})
        with self.assertRaises(ValueError):
            validate_action({"type": "switch_role", "target": "owner", "value": None})
        with self.assertRaises(ValueError):
            validate_action({"type": "switch_role", "target": None, "value": "admin"})
        with self.assertRaises(ValueError):
            validate_action({"type": "wait", "target": None, "value": "soon"})
        with self.assertRaises(ValueError):
            validate_action({"type": "wait", "target": None, "value": -5})
        with self.assertRaises(ValueError):
            validate_action({"type": "wait", "target": None, "value": 30_001})

    def test_drops_unknown_keys(self):
        action = validate_action({"type": "none", "target": None, "value": None, "extra": 1})
        self.assertEqual(action, {"type": "none", "target": None, "value": None})

    def test_navigate_target_must_be_text(self):
        with self.assertRaises(ValueError):
            validate_action({"type": "navigate", "target": 8080, "value": None})


class TruncateTests(unittest.TestCase):
    def test_short_text_unchanged(self):
        self.assertEqual(_truncate("button \"Save\"\n", 8192), "button \"Save\"\n")

    def test_cuts_near_eight_kilobytes_on_a_newline(self):
        text = ("line\n" * 3000) + "TAIL\n"
        clipped = _truncate(text, 8192)
        self.assertNotIn("TAIL", clipped)
        self.assertTrue(clipped.endswith("\n… truncated"))
        self.assertLessEqual(len(clipped.encode("utf-8")), 8192 + len("\n… truncated".encode("utf-8")))
        self.assertGreater(len(clipped.encode("utf-8")), 4000)


class FakeSessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.session = BrowserSession(self.tmp.name, base_url="http://localhost:8080")
        self.browser = FakeBrowser()
        self.playwright = FakePlaywright()
        self.session._browser = self.browser
        self.session._playwright = self.playwright
        self.session.start("guest")
        self.page = self.session._slots["guest"]["context"].pages[0]

    def tearDown(self):
        self.session.stop()
        self.tmp.cleanup()

    def test_defaults_and_bad_role_do_not_launch(self):
        session = BrowserSession(self.tmp.name)
        self.assertEqual(session.base_url, "http://localhost:8080")
        self.assertTrue(session.headless)
        self.assertIsNone(session.screenshot_path)

        def boom():
            raise AssertionError("browser launched")

        session._ensure_browser = boom
        with self.assertRaises(ValueError) as caught:
            session.start("owner")
        self.assertIn("admin", str(caught.exception))
        for role in ROLES:
            self.assertIn(role, str(caught.exception))

    def test_do_before_start_and_invalid_action(self):
        session = BrowserSession(self.tmp.name)
        with self.assertRaises(ValueError):
            session.do({"type": "fly", "target": None, "value": None})
        with self.assertRaises(RuntimeError):
            session.do(_none())
        self.assertIsNone(session._browser)
        self.assertIsNone(session.screenshot_path)

    def test_none_observation_and_shot_numbers(self):
        first = self.session.do(_none())
        second = self.session.do(_none())
        self.assertEqual(
            set(first),
            {"url", "status", "screenshot", "console_errors", "failed_requests", "accessibility_summary"},
        )
        self.assertEqual(first["url"], "about:blank")
        self.assertIsNone(first["status"])
        self.assertEqual(first["screenshot"], "shots/001.png")
        self.assertEqual(second["screenshot"], "shots/002.png")
        self.assertEqual(first["console_errors"], [])
        self.assertEqual(first["failed_requests"], [])
        self.assertIn("button", first["accessibility_summary"])
        self.assertNotIn("truncated", first["accessibility_summary"])
        shot = Path(self.session.screenshot_path)
        self.assertTrue(shot.is_file())
        self.assertEqual(shot.name, "002.png")
        self.assertEqual(shot.parent.name, "shots")
        json.dumps(first)

    def test_roles_keep_separate_storage(self):
        self.session.start("admin")
        self.session.start("member")
        self.session.start("admin")
        self.assertEqual(len(self.browser.contexts), 3)
        self.assertIs(self.session._slots["admin"]["context"], self.browser.contexts[1])
        self.assertIs(self.session._slots["member"]["context"], self.browser.contexts[2])
        self.assertIsNot(
            self.session._slots["admin"]["context"],
            self.session._slots["member"]["context"],
        )
        admin_page = self.session._slots["admin"]["context"].pages[0]
        member_page = self.session._slots["member"]["context"].pages[0]
        admin_page.emit_console("error", "admin-boom")
        member_page.emit_console("error", "member-boom")
        admin_obs = self.session.do(_none())
        self.assertEqual(admin_obs["console_errors"], ["admin-boom"])
        self.session.start("member")
        self.assertEqual(self.session.do(_none())["console_errors"], ["member-boom"])

    def test_switch_role_uses_start_and_keeps_contexts(self):
        guest_context = self.browser.contexts[0]
        obs = self.session.do({"type": "switch_role", "target": "admin", "value": None})
        self.assertEqual(self.session.role, "admin")
        self.assertEqual(obs["url"], "about:blank")
        self.assertNotIn("duration_ms", obs)
        self.assertEqual(len(self.browser.contexts), 2)
        admin_context = self.browser.contexts[1]
        self.session.do({"type": "switch_role", "target": "guest", "value": ""})
        self.assertEqual(self.session.role, "guest")
        self.assertIs(self.session._slots["guest"]["context"], guest_context)
        self.assertIs(self.session._slots["admin"]["context"], admin_context)
        self.assertEqual(len(self.browser.contexts), 2)
        with self.assertRaises(ValueError):
            self.session.do({"type": "switch_role", "target": "owner", "value": None})
        self.assertEqual(self.session.role, "guest")

    def test_switch_role_can_be_the_first_call(self):
        session = BrowserSession(self.tmp.name, base_url="http://localhost:8080")
        session._browser = FakeBrowser()
        session._playwright = FakePlaywright()
        obs = session.do({"type": "switch_role", "target": "member", "value": None})
        self.assertEqual(session.role, "member")
        self.assertEqual(obs["url"], "about:blank")
        self.assertNotIn("duration_ms", obs)
        session.stop()

    def test_stop_closes_contexts(self):
        contexts = list(self.browser.contexts)
        self.session.stop()
        self.assertTrue(all(context.closed for context in contexts))
        self.assertTrue(self.browser.closed)
        self.assertTrue(self.playwright.stopped)
        self.assertIsNone(self.session._browser)
        self.session.stop()

    def test_click_prefers_role_then_label_then_text(self):
        self.page.role_names = {("link", "Save"), ("button", "Save")}
        self.page.labels.add("Save")
        self.session.do({"type": "click", "target": "Save", "value": None})
        self.assertEqual(self.page.clicks[0].kind, "role")
        self.assertEqual(self.page.clicks[0].role, "button")

        self.page.role_names.clear()
        self.page.labels.add("Email")
        self.page.clicks.clear()
        self.page.calls.clear()
        self.session.do({"type": "type", "target": "Email", "value": "a@b.c"})
        self.assertEqual(self.page.fills[-1][0].kind, "label")
        self.assertEqual(self.page.fills[-1][1], "a@b.c")

        self.page.labels.clear()
        self.page.texts.add("Welcome")
        self.session.do({"type": "click", "target": "Welcome", "value": None})
        self.assertEqual(self.page.clicks[-1].kind, "text")

    def test_click_and_type_skip_hidden_locator_when_visible_match_exists(self):
        self.page.role_names = {("button", "Save"), ("link", "Save")}
        self.page.hidden_role_names = {("button", "Save")}
        self.session.do({"type": "click", "target": "Save", "value": None})
        self.assertEqual(self.page.clicks[-1].kind, "role")
        self.assertEqual(self.page.clicks[-1].role, "link")
        self.assertFalse(self.page.clicks[-1].hidden)
        self.assertNotEqual(self.page.clicks[-1].visible, False)

        self.page.role_names = {("textbox", "Email")}
        self.page.hidden_role_names = {("textbox", "Email")}
        self.page.labels.add("Email")
        self.page.fills.clear()
        self.session.do({"type": "type", "target": "Email", "value": "a@b.c"})
        self.assertEqual(self.page.fills[-1][0].kind, "label")
        self.assertFalse(getattr(self.page.fills[-1][0], "hidden", False))

    def test_comment_aliases_try_placeholder_names(self):
        self.page.placeholders.add("Add a comment")
        self.session.do({"type": "type", "target": "Leave a comment", "value": "hello"})
        self.assertEqual(self.page.fills[-1][0].kind, "placeholder")
        self.assertEqual(self.page.fills[-1][0].target, "Add a comment")

    def test_comment_types_into_placeholder_editor_not_the_submit_button(self):
        self.page.role_names.add(("button", "Comment"))
        self.session.do({"type": "type", "target": "Add comment", "value": "hello"})
        self.assertEqual(self.page.fills[-1][0].kind, "css")
        self.assertEqual(self.page.fills[-1][0].target, '[data-placeholder="Add comment"]')

    def test_snapshot_line_uses_role_and_quoted_name(self):
        self.page.role_names = {("button", "Go to workspace"), ("textbox", "Email")}
        self.session.do({"type": "click", "target": 'button "Go to workspace"', "value": None})
        self.assertEqual(self.page.clicks[-1].kind, "role")
        self.assertEqual(self.page.clicks[-1].role, "button")
        self.assertEqual(self.page.clicks[-1].target, "Go to workspace")
        self.page.fills.clear()
        self.session.do({"type": "type", "target": '- textbox "Email"', "value": "a@b.c"})
        self.assertEqual(self.page.fills[-1][0].kind, "role")
        self.assertEqual(self.page.fills[-1][0].role, "textbox")
        self.assertEqual(self.page.fills[-1][0].target, "Email")

    def test_css_prefix_skips_accessible_name(self):
        self.page.calls.clear()
        self.session.do({"type": "click", "target": "css=button.primary", "value": None})
        self.assertEqual(self.page.calls[0], ("locator", "button.primary"))
        self.assertTrue(all(call[0] == "locator" for call in self.page.calls))
        self.assertEqual(self.page.clicks[-1].kind, "css")
        with self.assertRaises(ValueError):
            self.session.do({"type": "click", "target": "css=  ", "value": None})

    def test_type_coerces_numbers_and_select_falls_back_to_value(self):
        self.page.labels.add("Count")
        self.session.do({"type": "type", "target": "Count", "value": 3})
        self.assertEqual(self.page.fills[-1][1], "3")
        self.assertEqual(self.page.evaluations[-1][1], "3")
        self.page.role_names.add(("combobox", "State"))
        self.page.option_values.add("open")
        self.session.do({"type": "select", "target": "State", "value": "open"})
        self.assertEqual(self.page.selects, [("value", "open")])
        self.page.option_labels.add("Open")
        self.page.selects.clear()
        self.session.do({"type": "select", "target": "State", "value": "Open"})
        self.assertEqual(self.page.selects, [("label", "Open")])

    def test_missing_target_raises_without_a_new_shot(self):
        with self.assertRaises(LookupError):
            self.session.do({"type": "click", "target": "Missing", "value": None})
        self.assertIsNone(self.session.screenshot_path)
        self.assertEqual(self.session._shot, 0)

    def test_navigate_status_relative_url_and_failures(self):
        self.page.status_for_nav = 201
        obs = self.session.do({"type": "navigate", "target": "/login", "value": None})
        self.assertEqual(self.page.url, "http://localhost:8080/login")
        self.assertEqual(obs["status"], 201)
        self.assertEqual(obs["failed_requests"], [])
        self.assertIsInstance(obs["duration_ms"], int)
        self.assertGreaterEqual(obs["duration_ms"], 0)
        self.page.status_for_nav = 404
        obs = self.session.do({"type": "navigate", "target": "http://localhost:8080/missing", "value": None})
        self.assertEqual(obs["status"], 404)
        self.assertEqual(obs["failed_requests"], [{"url": "http://localhost:8080/missing", "status": 404}])
        back = self.session.do({"type": "back", "target": None, "value": None})
        self.assertEqual(back["url"], "http://localhost:8080/login")
        self.assertEqual(back["status"], 404)
        self.assertIsInstance(back["duration_ms"], int)
        self.page.status_for_nav = 200
        refreshed = self.session.do({"type": "refresh", "target": None, "value": None})
        self.assertEqual(refreshed["status"], 200)
        self.assertEqual(refreshed["url"], "http://localhost:8080/login")
        self.assertIsInstance(refreshed["duration_ms"], int)
        self.assertNotIn("duration_ms", self.session.do(_none()))

    def test_console_and_failed_requests_since_previous_action(self):
        self.session.do(_none())
        self.page.emit_console("warning", "careful")
        self.page.emit_console("error", "boom")
        self.page.emit_response("http://localhost:8080/ok.js", 200)
        self.page.emit_response("http://localhost:8080/nope.js", 399)
        self.page.emit_response("http://localhost:8080/missing.js", 400)
        self.page.emit_response("http://localhost:8080/bad.js", 500)
        obs = self.session.do(_none())
        self.assertEqual(obs["console_errors"], ["boom"])
        self.assertIsNone(obs["status"])
        self.assertEqual(
            obs["failed_requests"],
            [
                {"url": "http://localhost:8080/missing.js", "status": 400},
                {"url": "http://localhost:8080/bad.js", "status": 500},
            ],
        )
        self.assertEqual(self.session.do(_none())["console_errors"], [])
        self.assertEqual(self.session.do(_none())["failed_requests"], [])

    def test_successful_same_origin_writes_are_recorded(self):
        self.session.do(_none())
        created = "http://localhost:8080/api/records/"
        self.page.emit_response(created, 201, method="POST")
        self.page.emit_response(created, 200, method="GET")
        self.page.emit_response("http://localhost:8080/api/records/7/", 200, method="PUT")
        self.page.emit_response("https://cdn.example/records/", 201, method="POST")
        self.page.emit_response(created, 500, method="POST")
        self.page.emit_response("http://localhost:8080/api/other/", 201, method="POST")
        obs = self.session.do(_none())
        self.assertEqual(
            obs["network_posts"],
            [
                {"url": created, "status": 201, "method": "POST"},
                {"url": "http://localhost:8080/api/records/7/", "status": 200, "method": "PUT"},
                {"url": "http://localhost:8080/api/other/", "status": 201, "method": "POST"},
            ],
        )
        self.assertEqual(obs["failed_requests"], [{"url": created, "status": 500}])
        self.assertNotIn("network_posts", self.session.do(_none()))

    def test_console_and_failed_request_caps(self):
        self.session.do(_none())
        for index in range(105):
            self.page.emit_console("error", f"e{index}")
            self.page.emit_response(f"http://localhost:8080/{index}", 500)
        obs = self.session.do(_none())
        self.assertEqual(obs["console_errors"][0], "e0")
        self.assertEqual(obs["console_errors"][99], "e99")
        self.assertEqual(obs["console_errors"][-1], "… 5 more console errors")
        self.assertEqual(len(obs["failed_requests"]), 100)
        self.assertEqual(obs["failed_requests"][0]["url"], "http://localhost:8080/0")
        self.assertNotIn("http://localhost:8080/104", [item["url"] for item in obs["failed_requests"]])

    def test_accessibility_truncation_and_failure(self):
        self.page.aria = ("line\n" * 3000) + "TAIL\n"
        obs = self.session.do(_none())
        self.assertNotIn("TAIL", obs["accessibility_summary"])
        self.assertIn("truncated", obs["accessibility_summary"])
        self.assertLess(len(obs["accessibility_summary"].encode("utf-8")), 8192 + 32)
        self.page.aria_error = "unavailable"
        empty = self.session.do(_none())
        self.assertEqual(empty["accessibility_summary"], "")

    def test_tabs_wait_and_click_navigation_status(self):
        opened = self.session.do(
            {"type": "new_tab", "target": "http://localhost:8080/other", "value": None}
        )
        self.assertEqual(opened["url"], "http://localhost:8080/other")
        self.assertEqual(opened["status"], 200)
        self.assertNotIn("duration_ms", opened)
        self.assertEqual(len(self.page.context.pages), 2)
        back = self.session.do({"type": "switch_tab", "target": 0, "value": None})
        self.assertEqual(back["url"], "about:blank")
        self.assertIsNone(back["status"])
        by_url = self.session.do({"type": "switch_tab", "target": None, "value": "/other"})
        self.assertEqual(by_url["url"], "http://localhost:8080/other")
        with self.assertRaises(ValueError):
            self.session.do({"type": "switch_tab", "target": 9, "value": None})
        self.session.do({"type": "wait", "target": None, "value": 250})
        self.assertEqual(self.page.context.pages[self.session._slots["guest"]["active"]].waited, 250)
        self.session.do({"type": "wait", "target": None, "value": None})
        active = self.page.context.pages[self.session._slots["guest"]["active"]]
        self.assertEqual(active.waited, 500)
        active.role_names.add(("button", "Save"))
        self.session.do({"type": "wait", "target": "Save", "value": 100})
        self.assertEqual(active.waited_for["state"], "visible")
        self.assertEqual(active.waited_for["timeout"], 100)

    def test_click_records_document_status_when_the_url_changes(self):
        self.page.role_names = {("link", "Next")}
        original = FakeLocator.click

        def navigate_on_click(locator, **kwargs):
            original(locator, **kwargs)
            if locator.target == "Next":
                locator.page.status_for_nav = 204
                locator.page.goto("http://localhost:8080/next")

        FakeLocator.click = navigate_on_click
        try:
            obs = self.session.do({"type": "click", "target": "Next", "value": None})
        finally:
            FakeLocator.click = original
        self.assertEqual(obs["url"], "http://localhost:8080/next")
        self.assertEqual(obs["status"], 204)


@unittest.skipUnless(os.environ.get("RUN_BROWSER") == "1", "set RUN_BROWSER=1 to open localhost")
class LocalhostSmokeTest(unittest.TestCase):
    def test_open_landing_page_without_interacting(self):
        override = os.environ.get("BROWSER_SHOT_DIR")
        if override:
            root = Path(override)
            root.mkdir(parents=True, exist_ok=True)
        else:
            root = Path(tempfile.mkdtemp(prefix="wta-browser-"))
        session = BrowserSession(root)
        try:
            session.start("guest")
            try:
                obs = session.do(
                    {"type": "navigate", "target": "http://localhost:8080", "value": None}
                )
            except Exception as exc:
                if _plane_down(exc):
                    self.skipTest(f"Plane is down: {exc}")
                raise
            shot = session.screenshot_path
            self.assertIsNotNone(shot)
            shot_path = Path(shot)
            self.assertTrue(shot_path.is_file())
            self.assertEqual(shot_path.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(obs["screenshot"], "shots/001.png")
            self.assertIn("localhost:8080", obs["url"])
            self.assertIsInstance(obs["status"], int)
            self.assertIsInstance(obs["console_errors"], list)
            self.assertIsInstance(obs["failed_requests"], list)
            self.assertTrue(obs["accessibility_summary"].strip())
            self.assertLess(len(obs["accessibility_summary"].encode("utf-8")), 8192 + 32)
            json.dumps(obs)
        finally:
            session.stop()


class FakeGraphQLResponse:
    def __init__(self, status, body):
        self.status = status
        self._body = body

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class FakeGraphQLRequest:
    def __init__(self, url, body, page=None, frame=True, post=None, status=200):
        self.url = url
        self.method = "POST"
        self._page = page
        self._frame = FakeFrame(page) if frame and page is not None else None
        self._response = FakeGraphQLResponse(status, body)
        self.post_data_json = post

    @property
    def frame(self):
        return self._frame

    def response(self):
        return self._response


class GraphqlHelperTests(unittest.TestCase):
    def test_rows_accept_object_edges_and_lists(self):
        self.assertEqual(_graphql_rows({"id": "1", "name": "Acme"}), [{"id": "1", "name": "Acme"}])
        self.assertEqual(
            _graphql_rows({"edges": [{"node": {"id": "1"}}, {"node": {"id": "2"}}]}),
            [{"id": "1"}, {"id": "2"}],
        )
        self.assertEqual(_graphql_rows([{"id": "1"}, "skip", {"id": "2"}]), [{"id": "1"}, {"id": "2"}])
        self.assertEqual(_graphql_rows(None), [])

    def test_nested_email_from_object_and_user(self):
        self.assertEqual(_nested_email({"email": "a@b.c"}), "a@b.c")
        self.assertEqual(_nested_email({"emails": {"primaryEmail": "a@b.c"}}), "a@b.c")
        self.assertEqual(_nested_email({"user": {"email": "a@b.c"}}), "a@b.c")
        self.assertEqual(_crm_row({"id": "u1", "user": {"email": "a@b.c"}})["email"], "a@b.c")

    def test_graphql_url_or_post_body(self):
        graphql = FakeGraphQLRequest("http://localhost:3000/graphql", {}, post=None)
        other = FakeGraphQLRequest(
            "http://localhost:3000/api",
            {},
            post={"query": "query { currentUser { email } }"},
        )
        html = FakeGraphQLRequest("http://localhost:3000/objects/companies", {}, post={"name": "Acme"})
        self.assertTrue(_is_graphql_request(graphql, "/graphql"))
        self.assertTrue(_is_graphql_request(other, "/api"))
        self.assertFalse(_is_graphql_request(html, "/objects/companies"))


class CrmCaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.session = BrowserSession(self.tmp.name, base_url="http://localhost:3000")
        self.session.coverage_target = "twenty"
        self.session._browser = FakeBrowser()
        self.session._playwright = FakePlaywright()
        self.session.start("member")
        self.page = self.session._slots["member"]["context"].pages[0]
        self.page.url = "http://localhost:3000/objects/companies"

    def tearDown(self):
        self.session.stop()
        self.tmp.cleanup()

    def _finish(self, body, url="http://localhost:3000/graphql", frame=True, post=None, status=200):
        request = FakeGraphQLRequest(url, body, page=self.page, frame=frame, post=post, status=status)
        self.session._on_finished(request)
        return request

    def test_errors_with_data_populate_current_user(self):
        self._finish({
            "errors": [{"message": "partial"}],
            "data": {"currentUser": {"id": "u1", "email": "member@twenty.local"}},
        })
        obs = self.session.do(_none())
        self.assertEqual(
            obs["crm_events"],
            [{"field": "currentUser", "rows": [{"id": "u1", "email": "member@twenty.local"}], "denied": True}],
        )

    def test_frame_none_uses_current_page_context(self):
        self._finish(
            {"data": {"createCompany": {"id": "c1", "name": "Acme"}}},
            frame=False,
        )
        obs = self.session.do(_none())
        self.assertEqual(
            obs["crm_events"][0]["rows"],
            [{"id": "c1", "name": "Acme"}],
        )

    def test_nested_email_and_company_edges(self):
        self._finish({
            "data": {
                "me": {"id": "u1", "emails": {"primaryEmail": "member@twenty.local"}},
                "companies": {
                    "edges": [
                        {"node": {"id": "c1", "name": "Acme", "people": {"edges": [{"node": {"id": "p1"}}]}}},
                    ]
                },
            }
        })
        obs = self.session.do(_none())
        fields = {event["field"]: event["rows"] for event in obs["crm_events"]}
        self.assertEqual(fields["me"][0]["email"], "member@twenty.local")
        self.assertEqual(fields["companies"][0]["people"], ["p1"])

    def test_array_payload_and_post_body_without_graphql_path(self):
        self._finish(
            [{"data": {"createPerson": {"id": "p1", "company": {"id": "c1"}}}}],
            url="http://localhost:3000/api",
            post={"operationName": "CreatePerson", "query": "mutation CreatePerson { createPerson { id } }"},
        )
        obs = self.session.do(_none())
        self.assertEqual(obs["crm_events"][0]["rows"], [{"id": "p1", "companyId": "c1"}])

    def test_errors_without_data_are_ignored(self):
        self._finish({"errors": [{"message": "Authentication required"}]})
        obs = self.session.do(_none())
        self.assertNotIn("crm_events", obs)


def _plane_down(exc: Exception) -> bool:
    text = str(exc)
    markers = (
        "ERR_CONNECTION_REFUSED",
        "ERR_CONNECTION_RESET",
        "ERR_CONNECTION_CLOSED",
        "ERR_NAME_NOT_RESOLVED",
        "ECONNREFUSED",
        "NS_ERROR_CONNECTION_REFUSED",
    )
    return any(marker in text for marker in markers)


if __name__ == "__main__":
    unittest.main()
