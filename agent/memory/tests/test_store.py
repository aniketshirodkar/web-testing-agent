"""Tests for the file-based memory store. No network."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from store import MemoryStore  # noqa: E402


def _stored_bytes(directory: Path) -> int:
    return sum(path.stat().st_size for path in directory.rglob("*") if path.is_file())


class MemoryStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "memory"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_warm_loads_layers_and_cold_is_empty(self) -> None:
        store = MemoryStore(self.root)
        store.save_note("app", "Projects", "Admin opened /projects and created a project.")
        store.save_note("policy", "Double submit", "Submit twice and expect one work item.")

        warm_app = store.load("warm", "app")
        warm_policy = store.load("warm", "policy")
        warm_both = store.load("warm", "both")

        self.assertIn("Admin opened /projects and created a project.", warm_app)
        self.assertNotIn("Double submit", warm_app)
        self.assertIn("Submit twice and expect one work item.", warm_policy)
        self.assertNotIn("/projects", warm_policy)
        self.assertIn("Admin opened /projects and created a project.", warm_both)
        self.assertIn("Submit twice and expect one work item.", warm_both)
        self.assertEqual(store.load("cold", "app"), "")
        self.assertEqual(store.load("cold", "policy"), "")
        self.assertEqual(store.load("cold", "both"), "")

    def test_cold_does_not_open_files(self) -> None:
        store = MemoryStore(self.root)
        store.save_note("app", "Projects", "Admin opened /projects.")

        def guarded_open(*_args, **_kwargs):
            raise AssertionError("cold load opened a file")

        with patch("builtins.open", side_effect=guarded_open):
            self.assertEqual(store.load("cold", "both"), "")

    def test_byte_cap_drops_oldest_and_logs_one_line(self) -> None:
        wide = MemoryStore(self.root, max_bytes=32_768)
        wide.save_note("app", "Oldest", "o" * 300)
        wide.save_note("app", "Middle", "m" * 300)
        cap = _stored_bytes(self.root / "app")

        capped = MemoryStore(self.root, max_bytes=cap)
        capped.save_note("app", "Newest", "n" * 300)

        app = self.root / "app"
        self.assertFalse((app / "oldest.md").is_file())
        self.assertTrue((app / "newest.md").is_file())
        self.assertLessEqual(_stored_bytes(app), cap)
        index = (app / "INDEX.md").read_text(encoding="utf-8")
        first = index.splitlines()[0]
        self.assertTrue(first.startswith("dropped "))
        self.assertTrue(first.endswith("oldest.md byte cap"))
        self.assertNotIn("\n", first)
        self.assertIn("newest.md", index)
        self.assertNotIn("o" * 300, index)
        for path in app.glob("*.md"):
            if path.name == "INDEX.md":
                continue
            self.assertNotIn("o" * 300, path.read_text(encoding="utf-8"))

    def test_cap_holds_across_many_saves(self) -> None:
        cap = 800
        store = MemoryStore(self.root, max_bytes=cap)
        for i in range(40):
            store.save_note("policy", f"Tactic {i}", f"Check the id after refresh. {i}")
        self.assertLessEqual(_stored_bytes(self.root / "policy"), cap)
        first = (self.root / "policy" / "INDEX.md").read_text(encoding="utf-8").splitlines()[0]
        self.assertTrue(first.startswith("dropped "))
        self.assertTrue(first.endswith("byte cap"))

    def test_note_larger_than_the_cap_is_refused(self) -> None:
        store = MemoryStore(self.root, max_bytes=200)
        store.save_note("app", "Kept", "small fact")
        with self.assertRaises(ValueError):
            store.save_note("app", "Huge", "h" * 1000)
        self.assertTrue((self.root / "app" / "kept.md").is_file())
        self.assertIn("small fact", (self.root / "app" / "kept.md").read_text(encoding="utf-8"))
        self.assertLessEqual(_stored_bytes(self.root / "app"), 200)
        self.assertNotIn("dropped", (self.root / "app" / "INDEX.md").read_text(encoding="utf-8"))

    def test_caps_are_per_layer(self) -> None:
        store = MemoryStore(self.root, max_bytes=500)
        store.save_note("policy", "Refresh", "r" * 200)
        store.save_note("app", "One", "a" * 200)
        store.save_note("app", "Two", "b" * 200)
        store.save_note("app", "Three", "c" * 200)
        policy = (self.root / "policy" / "refresh.md").read_text(encoding="utf-8")
        self.assertIn("r" * 200, policy)
        self.assertLessEqual(_stored_bytes(self.root / "app"), 500)
        self.assertLessEqual(_stored_bytes(self.root / "policy"), 500)

    def test_refuses_forbidden_content_without_writing(self) -> None:
        store = MemoryStore(self.root, max_bytes=4000)
        samples = [
            ("app", "Planted", "the repro is seed-9"),
            ("policy", "Checker", "ask the oracle for the id"),
            ("app", "Locator", "const el = document.querySelector('#app')"),
            ("app", "Component", "open web/components/Button.tsx"),
            ("app", "Bare file", "Button.tsx"),
            ("policy", "seed-title", "plain body"),
        ]
        for layer, title, body in samples:
            with self.subTest(title=title, body=body):
                layer_dir = self.root / layer
                before = sorted(path.name for path in layer_dir.glob("*")) if layer_dir.exists() else []
                with self.assertRaises(ValueError):
                    store.save_note(layer, title, body)
                after = sorted(path.name for path in layer_dir.glob("*")) if layer_dir.exists() else []
                self.assertEqual(before, after)

    def test_allows_nearby_text(self) -> None:
        store = MemoryStore(self.root)
        saved = store.save_note(
            "app",
            "Seed data",
            "Refresh the page. Do not use a query selector. See file.tsx.bak and Button.ts.",
        )
        self.assertTrue(saved.is_file())
        self.assertIn("Seed data", saved.read_text(encoding="utf-8"))

    def test_diff_shows_an_added_note(self) -> None:
        store = MemoryStore(self.root)
        store.save_note("app", "Existing", "already known")
        store.begin_run()
        self.assertEqual(store.diff_since_start(), "")

        store.save_note("app", "Projects", "Admin opened the projects route.")
        diff = store.diff_since_start()
        again = store.diff_since_start()

        self.assertEqual(diff, again)
        self.assertIn("--- a/app/projects.md", diff)
        self.assertIn("+++ b/app/projects.md", diff)
        self.assertIn("+Admin opened the projects route.", diff)
        self.assertNotIn("already known", diff)
        for line in diff.splitlines():
            if line.startswith("--- ") or line.startswith("+++ "):
                self.assertNotIn("\t", line)

        snap_1 = Path(self._tmp.name) / "snap-1"
        snap_2 = Path(self._tmp.name) / "snap-2"
        empty = MemoryStore(Path(self._tmp.name) / "empty-run")
        empty.snapshot(snap_1)
        store.snapshot(snap_2)
        self.assertFalse((snap_2 / ".before").exists())
        self.assertTrue((snap_2 / "app" / "projects.md").is_file())
        self.assertFalse((snap_1 / "app" / "projects.md").exists())
        added = (snap_2 / "app" / "projects.md").read_text(encoding="utf-8")
        self.assertIn("Admin opened the projects route.", added)
        previous = (snap_2 / "app" / "existing.md").read_text(encoding="utf-8")
        self.assertIn("already known", previous)

    def test_duplicate_titles_get_distinct_files(self) -> None:
        store = MemoryStore(self.root, max_bytes=5000)
        first = store.save_note("app", "Same", "one")
        second = store.save_note("app", "Same", "two")
        self.assertNotEqual(first.name, second.name)
        self.assertTrue(first.is_file() and second.is_file())


if __name__ == "__main__":
    unittest.main()
