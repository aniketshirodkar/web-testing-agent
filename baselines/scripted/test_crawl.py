"""Crawler checks against the local HTML fixture. No network.

Browser-mode tests pass a fake page. They do not launch Chromium or open localhost.
"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from baselines.scripted.crawl import FUZZ_VALUES, crawl, crawl_browser, main

FIXTURES = Path(__file__).resolve().parent / "fixtures"
REQUIRED = {"title", "severity", "category", "expected", "actual", "evidence", "replay_hint"}


def _write_site(root, files):
    for name, body in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")


class FixtureCrawlTest(unittest.TestCase):
    def test_fixture_finds_the_observable_issues(self):
        findings = crawl(FIXTURES)
        self.assertEqual(
            [item["category"] for item in findings],
            ["broken_link", "console_error", "accessibility"],
        )
        for finding in findings:
            self.assertTrue(REQUIRED <= set(finding))
            self.assertTrue(finding["replay_hint"])
            self.assertNotIn("example.com", json.dumps(finding))
        json.dumps(findings)

        broken, console, access = findings
        self.assertIn("missing.html", broken["actual"])
        self.assertEqual(broken["severity"], "minor")
        self.assertEqual(
            console["actual"],
            "TypeError: Cannot read properties of undefined",
        )
        self.assertEqual(console["severity"], "major")
        self.assertIn("name=q", access["actual"])
        self.assertIn("no label", access["actual"])
        self.assertEqual(access["severity"], "major")

    def test_depth_limit_stops_at_the_start_page(self):
        only_start = crawl(FIXTURES, depth_limit=0)
        self.assertEqual([item["category"] for item in only_start], ["broken_link"])
        reached = crawl(FIXTURES, depth_limit=1)
        self.assertEqual(
            Counter(item["category"] for item in reached),
            Counter(broken_link=1, console_error=1, accessibility=1),
        )

    def test_negative_depth_is_rejected(self):
        with self.assertRaises(ValueError):
            crawl(FIXTURES, depth_limit=-1)

    def test_folder_mode_does_not_fetch(self):
        def boom(*_args, **_kwargs):
            raise AssertionError("folder mode used the network fetcher")

        with mock.patch("baselines.scripted.crawl._urllib_fetch", boom):
            with mock.patch("urllib.request.urlopen", boom):
                findings = crawl(FIXTURES)
        self.assertEqual(len(findings), 3)

    def test_other_checks_and_same_origin_on_a_temp_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "site"
            root.mkdir()
            (base / "outside.html").write_text(
                "<!-- console-error: leaked -->",
                encoding="utf-8",
            )
            _write_site(root, {
                "index.html": """
                    <a href="ok.html">ok</a>
                    <a href="gone.html">gone</a>
                    <a href="https://example.com/nope">ext</a>
                    <a href="../outside.html">out</a>
                    <img src="logo.png" alt="Logo">
                    <img src="blank.png" alt="">
                    <input type="hidden" name="csrf">
                    <label for="named">Name</label>
                    <input id="named" name="named">
                    <!-- failed-request: https://api.test/items 503 -->
                    <!-- console-error: disk full -->
                """,
                "ok.html": """
                    <img src="pic.png">
                    <label>Wrapped <input type="text" name="wrapped"></label>
                """,
                "gone.html": """
                    <!-- status: 404 -->
                    <!-- console-error: should-not-report -->
                """,
            })
            findings = crawl(root)
        blob = json.dumps(findings)
        self.assertNotIn("leaked", blob)
        self.assertNotIn("should-not-report", blob)
        self.assertNotIn("example.com", blob)
        categories = Counter(item["category"] for item in findings)
        self.assertEqual(categories["broken_link"], 1)
        self.assertEqual(categories["console_error"], 1)
        self.assertEqual(categories["failed_request"], 1)
        self.assertEqual(categories["accessibility"], 1)
        self.assertNotIn("form_fuzz", categories)
        failed = next(item for item in findings if item["category"] == "failed_request")
        self.assertEqual(failed["severity"], "major")
        self.assertIn("503", failed["actual"])
        image = next(item for item in findings if item["category"] == "accessibility")
        self.assertIn("pic.png", image["actual"])
        broken = next(item for item in findings if item["category"] == "broken_link")
        self.assertIn("marked 404", broken["actual"])

    def test_url_mode_with_an_injected_fetcher_does_not_use_urllib(self):
        pages = {
            "http://fixture.test/index.html": (
                200,
                """
                <a href="/other.html">other</a>
                <a href="https://evil.test/nope.html">evil</a>
                <a href="/missing.html">missing</a>
                <!-- console-error: boom -->
                """,
                "http://fixture.test/index.html",
            ),
            "http://fixture.test/other.html": (
                200,
                "<input type='text' name='x'>",
                "http://fixture.test/other.html",
            ),
            "http://fixture.test/missing.html": (
                404,
                "missing",
                "http://fixture.test/missing.html",
            ),
        }
        fetched = []

        def fetcher(url):
            fetched.append(url)
            if url not in pages:
                raise AssertionError(url)
            return pages[url]

        def boom(*_args, **_kwargs):
            raise AssertionError("urllib was called")

        with mock.patch("baselines.scripted.crawl._urllib_fetch", boom):
            findings = crawl("http://fixture.test/index.html", depth_limit=2, fetcher=fetcher)
        self.assertEqual(fetched, [
            "http://fixture.test/index.html",
            "http://fixture.test/other.html",
            "http://fixture.test/missing.html",
        ])
        self.assertEqual(
            [item["category"] for item in findings],
            ["console_error", "broken_link", "accessibility"],
        )
        self.assertIn("HTTP 404", findings[1]["actual"])

    def test_url_mode_defaults_to_the_urllib_fetcher(self):
        def fake(url):
            return 200, "<html><title>x</title></html>", url

        with mock.patch("baselines.scripted.crawl._urllib_fetch", side_effect=fake) as patched:
            findings = crawl("http://fixture.test/index.html")
        patched.assert_called_once_with("http://fixture.test/index.html")
        self.assertEqual(findings, [])


START = "http://fixture.test/"
MISSING = "http://fixture.test/missing"
OTHER = "http://fixture.test/other"
DOWN = "http://fixture.test/down"
EXTERNAL = "https://example.com/nope"


class _Msg:
    def __init__(self, kind, text):
        self.type = kind
        self.text = text


class _Net:
    def __init__(self, url, status, navigation=False):
        self.url = url
        self.status = status
        self.request = self
        self._navigation = navigation

    def is_navigation_request(self):
        return self._navigation


class _Locator:
    def __init__(self, page, selector):
        self.page = page
        self.selector = selector

    def fill(self, value, **kwargs):
        self.page.fills.append((self.selector, value))
        self.page.events.append(("fill", self.selector, value))

    def click(self, **kwargs):
        self.page.clicks.append(("locator", self.selector))
        self.page.events.append(("click", self.selector))

    def press(self, key, **kwargs):
        self.page.presses.append((self.selector, key))

    def evaluate(self, script, value=None, **kwargs):
        return "set"

    def count(self):
        return 1

    @property
    def first(self):
        return self


class _API:
    def __init__(self, statuses):
        self.statuses = statuses
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(url)
        return _Net(url, self.statuses.get(url, 200))


class _Page:
    def __init__(self, pages):
        self.pages = pages
        self.handlers = {}
        self.url = "about:blank"
        self.fills = []
        self.clicks = []
        self.submits = []
        self.presses = []
        self.gotos = []
        self.closed = False
        self.request = None
        self.events = []

    def on(self, event, handler):
        self.handlers.setdefault(event, []).append(handler)

    def goto(self, url, **kwargs):
        self.gotos.append(url)
        self.events.append("goto")
        if url not in self.pages:
            raise AssertionError(url)
        self.url = url
        spec = self.pages[url]
        for msg in spec.get("console", []):
            for handler in self.handlers.get("console", []):
                handler(msg)
        status = spec.get("status", 200)
        nav = _Net(url, status, navigation=True)
        for handler in self.handlers.get("response", []):
            handler(nav)
        for extra in spec.get("responses", []):
            for handler in self.handlers.get("response", []):
                handler(extra)
        return nav

    def locator(self, selector):
        return _Locator(self, selector)

    def get_by_label(self, name, **kwargs):
        return _Locator(self, f"label:{name}")

    def get_by_role(self, role, name=None, **kwargs):
        return _Locator(self, f"role:{role}:{name}")

    def wait_for_url(self, url, **kwargs):
        self.events.append(("wait_for_url", url))
        if callable(url):
            url(self.url)

    def evaluate(self, script):
        self.events.append("evaluate")
        lowered = script.lower()
        if ".click(" in lowered or ".submit(" in lowered:
            raise AssertionError("evaluate tried to click or submit")
        spec = self.pages.get(self.url, {})
        return spec.get("dom", {
            "links": [],
            "images_missing_alt": [],
            "unlabeled_inputs": [],
            "text_fields": [],
        })

    def click(self, *args, **kwargs):
        self.clicks.append(("page", args))

    def submit(self, *args, **kwargs):
        self.submits.append(("page", args))

    def close(self):
        self.closed = True

    def wait_for_load_state(self, *_args, **_kwargs):
        return None


class _Browser:
    def __init__(self, page):
        self.page = page
        self.closed = False
        self.opened = 0

    def new_page(self):
        self.opened += 1
        return self.page

    def close(self):
        self.closed = True


def _empty_dom(**updates):
    dom = {
        "links": [],
        "images_missing_alt": [],
        "unlabeled_inputs": [],
        "text_fields": [],
    }
    dom.update(updates)
    return dom


class BrowserCrawlTest(unittest.TestCase):
    def test_records_console_error_and_does_not_submit_or_click(self):
        page = _Page({
            START: {
                "status": 200,
                "console": [
                    _Msg("log", "ignore-me"),
                    _Msg("error", "TypeError: boom"),
                ],
                "dom": _empty_dom(text_fields=[{
                    "selector": 'input[name="email"]',
                    "name": "email",
                    "type": "email",
                    "value": "",
                }]),
            },
        })
        browser = _Browser(page)
        with mock.patch("baselines.scripted.crawl._urllib_fetch", side_effect=AssertionError("urllib")):
            findings = crawl_browser(START, browser=browser)

        self.assertFalse(browser.closed)
        self.assertEqual(browser.opened, 1)
        self.assertEqual(page.gotos, [START])
        self.assertEqual(page.clicks, [])
        self.assertEqual(page.submits, [])
        self.assertEqual(page.presses, [])
        self.assertNotIn("localhost", json.dumps(findings))
        json.dumps(findings)

        console = next(item for item in findings if item["category"] == "console_error")
        self.assertEqual(console["severity"], "major")
        self.assertEqual(console["actual"], "TypeError: boom")
        self.assertTrue(REQUIRED <= set(console))
        self.assertNotIn("ignore-me", json.dumps(findings))

        self.assertFalse(any(item["category"] == "form_fuzz" for item in findings))
        filled = [value for selector, value in page.fills]
        self.assertEqual(filled[:4], list(FUZZ_VALUES))
        self.assertEqual(filled[4:], [""])
        self.assertTrue(all(selector == 'input[name="email"]' for selector, _value in page.fills))

    def test_exception_during_fill_is_attributed_to_field_once(self):
        page = _Page({START: {"status": 200, "dom": _empty_dom(text_fields=[
            {"selector": "input", "name": "email", "value": ""}])}})
        def fill(locator, value, **kwargs):
            if value == "-1":
                for handler in page.handlers["pageerror"]:
                    handler("Cannot render validation message")
        with mock.patch.object(_Locator, "fill", fill):
            findings = crawl_browser(START, browser=_Browser(page))
        self.assertEqual([f["category"] for f in findings], ["form_fuzz"])
        self.assertEqual(findings[0]["evidence"]["field"], "email")
        self.assertEqual(findings[0]["evidence"]["value"], "-1")

    def test_collects_network_a11y_and_broken_documents(self):
        page = _Page({
            START: {
                "status": 200,
                "console": [_Msg("error", "disk full")],
                "responses": [
                    _Net("http://fixture.test/api/items", 503),
                    _Net("http://fixture.test/static/missing.png", 404),
                ],
                "dom": _empty_dom(
                    links=[MISSING, DOWN, OTHER, EXTERNAL],
                    images_missing_alt=["pic.png"],
                    unlabeled_inputs=[{
                        "tag": "input",
                        "type": "text",
                        "name": "q",
                        "id": "",
                    }],
                ),
            },
            OTHER: {
                "status": 200,
                "console": [_Msg("error", "other-boom")],
                "dom": _empty_dom(links=[START]),
            },
        })
        page.request = _API({MISSING: 404, DOWN: 500, OTHER: 200})
        browser = _Browser(page)
        findings = crawl_browser(START, browser=browser, page_limit=8, depth_limit=2)

        self.assertEqual(page.gotos, [START, OTHER])
        self.assertEqual(page.clicks, [])
        self.assertEqual(page.submits, [])
        self.assertNotIn(EXTERNAL, page.request.calls)
        self.assertNotIn(MISSING, page.gotos)
        self.assertNotIn(DOWN, page.gotos)
        blob = json.dumps(findings)
        self.assertNotIn("example.com", blob)
        self.assertNotIn("localhost", blob)

        self.assertEqual(
            [item["category"] for item in findings],
            [
                "console_error",
                "failed_request",
                "failed_request",
                "accessibility",
                "accessibility",
                "broken_link",
                "broken_link",
                "console_error",
            ],
        )
        console, server, missing_asset, image, unlabeled, missing_doc, down_doc, other = findings
        self.assertEqual(console["actual"], "disk full")
        self.assertEqual(console["severity"], "major")
        self.assertEqual(server["severity"], "major")
        self.assertIn("503", server["actual"])
        self.assertEqual(missing_asset["severity"], "minor")
        self.assertIn("404", missing_asset["actual"])
        self.assertEqual(image["severity"], "cosmetic")
        self.assertIn("pic.png", image["actual"])
        self.assertEqual(unlabeled["severity"], "major")
        self.assertIn("name=q", unlabeled["actual"])
        self.assertIn("no accessible name", unlabeled["actual"])
        self.assertEqual(missing_doc["severity"], "minor")
        self.assertIn("HTTP 404", missing_doc["actual"])
        self.assertIn(MISSING, missing_doc["actual"])
        self.assertEqual(down_doc["severity"], "minor")
        self.assertIn("HTTP 500", down_doc["actual"])
        self.assertEqual(other["actual"], "other-boom")
        self.assertEqual(other["severity"], "major")
        failed_urls = [item["actual"] for item in findings if item["category"] == "failed_request"]
        self.assertFalse(any(MISSING in actual or DOWN in actual for actual in failed_urls))

    def test_document_status_without_a_probe_and_limits(self):
        page = _Page({
            START: {
                "status": 200,
                "dom": _empty_dom(links=[MISSING, OTHER]),
            },
            MISSING: {
                "status": 404,
                "console": [_Msg("error", "should-not-report")],
                "dom": _empty_dom(),
            },
            OTHER: {"status": 200, "dom": _empty_dom()},
        })
        browser = _Browser(page)
        findings = crawl_browser(START, browser=browser, depth_limit=1)
        self.assertEqual(page.gotos, [START, MISSING, OTHER])
        self.assertEqual(page.clicks, [])
        self.assertEqual(page.submits, [])
        broken = next(item for item in findings if item["category"] == "broken_link")
        self.assertEqual(broken["severity"], "minor")
        self.assertIn("HTTP 404", broken["actual"])
        self.assertNotIn("should-not-report", json.dumps(findings))

        capped = _Page({
            START: {"status": 200, "dom": _empty_dom(links=[OTHER])},
            OTHER: {"status": 200, "dom": _empty_dom()},
        })
        crawl_browser(START, browser=_Browser(capped), page_limit=1)
        self.assertEqual(capped.gotos, [START])

        shallow = _Page({
            START: {
                "status": 200,
                "dom": _empty_dom(links=[MISSING, OTHER]),
            },
        })
        shallow.request = _API({MISSING: 404, OTHER: 200})
        found = crawl_browser(START, browser=_Browser(shallow), depth_limit=0, page_limit=8)
        self.assertEqual(shallow.gotos, [START])
        self.assertIn(MISSING, shallow.request.calls)
        self.assertNotIn(OTHER, shallow.gotos)
        self.assertEqual(
            [item["category"] for item in found],
            ["broken_link"],
        )
        self.assertEqual(found[0]["severity"], "minor")

    def test_passed_browser_is_not_closed_and_bad_args_do_not_navigate(self):
        page = _Page({START: {"status": 200, "dom": _empty_dom()}})
        browser = _Browser(page)

        def boom(url, **kwargs):
            page.gotos.append(url)
            raise RuntimeError("nav down")

        page.goto = boom
        findings = crawl_browser(START, browser=browser)
        self.assertFalse(browser.closed)
        self.assertEqual(page.clicks, [])
        self.assertEqual(page.submits, [])
        self.assertEqual(findings[0]["category"], "broken_link")
        self.assertIn("navigation failed", findings[0]["actual"])

        fresh = _Page({START: {"status": 200, "dom": _empty_dom()}})
        held = _Browser(fresh)
        with self.assertRaises(ValueError):
            crawl_browser(START, browser=held, page_limit=0)
        with self.assertRaises(ValueError):
            crawl_browser(START, browser=held, depth_limit=-1)
        with self.assertRaises(TypeError):
            crawl_browser(START, browser=held, page_limit=True)
        with self.assertRaises(ValueError):
            crawl_browser(str(FIXTURES), browser=held)
        self.assertEqual(fresh.gotos, [])
        self.assertEqual(held.opened, 0)
        self.assertFalse(held.closed)

    def test_launched_browser_is_closed(self):
        page = _Page({
            START: {
                "status": 200,
                "console": [_Msg("error", "from-launch")],
                "dom": _empty_dom(),
            },
        })
        browser = _Browser(page)
        playwright = mock.Mock()
        playwright.chromium.launch.return_value = browser
        manager = mock.Mock()
        manager.start.return_value = playwright
        with mock.patch("playwright.sync_api.sync_playwright", return_value=manager):
            findings = crawl_browser(START)
        playwright.chromium.launch.assert_called_once_with(headless=True)
        playwright.stop.assert_called_once()
        self.assertTrue(browser.closed)
        self.assertEqual(findings[0]["actual"], "from-launch")
        self.assertEqual(page.clicks, [])
        self.assertEqual(page.submits, [])

        failed = mock.Mock()
        failed.chromium.launch.side_effect = RuntimeError("no chromium")
        failed_manager = mock.Mock()
        failed_manager.start.return_value = failed
        with mock.patch("playwright.sync_api.sync_playwright", return_value=failed_manager):
            with self.assertRaises(RuntimeError):
                crawl_browser(START)
        failed.stop.assert_called_once()

        owned = mock.Mock()
        owned.new_page.side_effect = RuntimeError("no page")
        runner = mock.Mock()
        runner.chromium.launch.return_value = owned
        runner_manager = mock.Mock()
        runner_manager.start.return_value = runner
        with mock.patch("playwright.sync_api.sync_playwright", return_value=runner_manager):
            with self.assertRaises(RuntimeError):
                crawl_browser(START)
        owned.close.assert_called_once()
        runner.stop.assert_called_once()

    def test_login_fills_and_clicks_before_collecting_links(self):
        page = _Page({
            START: {
                "status": 200,
                "dom": _empty_dom(links=[OTHER], text_fields=[{
                    "selector": 'input[name="title"]',
                    "name": "title",
                    "type": "text",
                    "value": "",
                }]),
            },
            OTHER: {"status": 200, "dom": _empty_dom()},
        })
        findings = crawl_browser(
            START,
            browser=_Browser(page),
            email="member@example.test",
            password="dummy-password",
        )
        json.dumps(findings)
        self.assertIn(("role:textbox:Email", "member@example.test"), page.fills)
        self.assertIn(("role:textbox:Password", "dummy-password"), page.fills)
        self.assertIn(("locator", "role:button:Continue"), page.clicks)
        self.assertIn(("locator", "role:button:Go to workspace"), page.clicks)
        self.assertIn("evaluate", page.events)
        self.assertLess(page.events.index(("fill", "role:textbox:Email", "member@example.test")), page.events.index("evaluate"))
        self.assertLess(page.events.index(("click", "role:button:Continue")), page.events.index("evaluate"))
        self.assertLess(
            page.events.index(("fill", "role:textbox:Password", "dummy-password")),
            page.events.index("evaluate"),
        )
        self.assertLess(
            page.events.index(("click", "role:button:Go to workspace")),
            page.events.index("evaluate"),
        )
        self.assertEqual(page.gotos, [START, OTHER])

    def test_cli_keeps_urllib_unless_browser_is_set(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = main([str(FIXTURES)])
        self.assertEqual(code, 0)
        self.assertEqual(
            [item["category"] for item in json.loads(stdout.getvalue())],
            ["broken_link", "console_error", "accessibility"],
        )

        with mock.patch("baselines.scripted.crawl.crawl", return_value=[]) as crawled, \
                mock.patch("baselines.scripted.crawl.crawl_browser", return_value=[]) as browsed, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(main(["http://fixture.test/index.html"]), 0)
        crawled.assert_called_once_with("http://fixture.test/index.html", depth_limit=5)
        browsed.assert_not_called()

        with mock.patch("baselines.scripted.crawl.crawl", return_value=[]) as crawled, \
                mock.patch("baselines.scripted.crawl.crawl_browser", return_value=[]) as browsed, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(main([
                "http://fixture.test/index.html",
                "--browser",
                "--page-limit", "3",
                "--depth-limit", "1",
            ]), 0)
        crawled.assert_not_called()
        browsed.assert_called_once_with(
            "http://fixture.test/index.html",
            page_limit=3,
            depth_limit=1,
        )

        with mock.patch("baselines.scripted.crawl.crawl", return_value=[]) as crawled, \
                mock.patch("baselines.scripted.crawl.crawl_browser", return_value=[]) as browsed, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(main([
                "http://fixture.test/index.html",
                "--browser",
                "--email", "member@example.test",
                "--password", "dummy-password",
            ]), 0)
        crawled.assert_not_called()
        browsed.assert_called_once_with(
            "http://fixture.test/index.html",
            page_limit=8,
            depth_limit=5,
            email="member@example.test",
            password="dummy-password",
        )

        with self.assertRaises(SystemExit):
            with redirect_stderr(io.StringIO()):
                main([str(FIXTURES), "--browser"])


if __name__ == "__main__":
    unittest.main()
