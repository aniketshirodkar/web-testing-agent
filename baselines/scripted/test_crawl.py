"""Crawler checks against the local HTML fixture. No network."""

from __future__ import annotations

import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from baselines.scripted.crawl import FUZZ_VALUES, crawl

FIXTURES = Path(__file__).resolve().parent / "fixtures"
REQUIRED = {"title", "severity", "category", "expected", "actual", "evidence", "replay_hint"}


def _write_site(root, files):
    for name, body in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")


class FixtureCrawlTest(unittest.TestCase):
    def test_fixture_finds_the_four_issues(self):
        findings = crawl(FIXTURES)
        self.assertEqual(
            [item["category"] for item in findings],
            ["broken_link", "console_error", "accessibility", "form_fuzz"],
        )
        for finding in findings:
            self.assertTrue(REQUIRED <= set(finding))
            self.assertTrue(finding["replay_hint"])
            self.assertNotIn("example.com", json.dumps(finding))
        json.dumps(findings)

        broken, console, access, form = findings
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

        evidence = form["evidence"]
        self.assertEqual(evidence["page"], "form.html")
        self.assertEqual(evidence["method"], "post")
        self.assertEqual(evidence["action"], "/contact")
        self.assertEqual(evidence["fields"], ["email", "note"])
        self.assertEqual(len(evidence["payloads"]), 4)
        self.assertEqual(FUZZ_VALUES, ("", "a" * 200, "-1", "'><x>"))
        for payload, value in zip(evidence["payloads"], FUZZ_VALUES):
            self.assertEqual(payload, {"email": value, "note": value})
        self.assertEqual(len(evidence["payloads"][1]["email"]), 200)
        self.assertEqual(set(evidence["payloads"][1]["email"]), {"a"})
        self.assertEqual(form["severity"], "cosmetic")

    def test_depth_limit_stops_at_the_start_page(self):
        only_start = crawl(FIXTURES, depth_limit=0)
        self.assertEqual([item["category"] for item in only_start], ["broken_link"])
        reached = crawl(FIXTURES, depth_limit=1)
        self.assertEqual(
            Counter(item["category"] for item in reached),
            Counter(broken_link=1, console_error=1, accessibility=1, form_fuzz=1),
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
        self.assertEqual(len(findings), 4)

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


if __name__ == "__main__":
    unittest.main()
