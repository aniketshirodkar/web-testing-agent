"""Locator helpers for seed-04 and seed-06. No Plane process required."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _locators import (
    CREATE_PROJECT_OPENERS,
    DOUBLE_CLICK_JS,
    NAME_FIELD_JS,
    WORK_ITEM_OPENERS,
    WORK_ITEM_SAVE_NAMES,
    double_create_exit,
    ids_named,
    is_unlabeled_required,
    json_rows,
    project_id_for_identifier,
)


LIVE_NAME_FIELD = {
    "required": True,
    "aria_label": "",
    "aria_labelledby": "",
    "labels": [],
    "placeholder": "Project name",
    "id": "name",
    "name": "name",
}


class LocatorHelperTests(unittest.TestCase):
    def test_live_create_project_opener_is_first(self):
        self.assertEqual(CREATE_PROJECT_OPENERS[0], "Add Project")
        self.assertIn("Create new project", CREATE_PROJECT_OPENERS)

    def test_live_work_item_controls(self):
        self.assertEqual(WORK_ITEM_OPENERS[0], "Add work item")
        self.assertIn("New work item", WORK_ITEM_OPENERS)
        self.assertEqual(WORK_ITEM_SAVE_NAMES[0], "Save")

    def test_placeholder_only_required_field_is_unlabeled(self):
        self.assertTrue(is_unlabeled_required(LIVE_NAME_FIELD))

    def test_aria_label_counts_as_named(self):
        labeled = dict(LIVE_NAME_FIELD, aria_label="Project name")
        self.assertFalse(is_unlabeled_required(labeled))

    def test_associated_label_counts_as_named(self):
        labeled = dict(LIVE_NAME_FIELD, labels=["Name"])
        self.assertFalse(is_unlabeled_required(labeled))

    def test_labelledby_counts_as_named(self):
        labeled = dict(LIVE_NAME_FIELD, aria_labelledby="name-label")
        self.assertFalse(is_unlabeled_required(labeled))

    def test_optional_unlabeled_field_is_not_the_defect(self):
        optional = dict(LIVE_NAME_FIELD, required=False)
        self.assertFalse(is_unlabeled_required(optional))

    def test_empty_snapshot_is_not_the_defect(self):
        self.assertFalse(is_unlabeled_required(None))
        self.assertFalse(is_unlabeled_required({}))

    def test_name_field_js_reads_explicit_attributes(self):
        self.assertIn("aria-label", NAME_FIELD_JS)
        self.assertIn("el.labels", NAME_FIELD_JS)
        self.assertIn("el.required", NAME_FIELD_JS)
        self.assertNotIn("getComputedAccessibleName", NAME_FIELD_JS)

    def test_double_click_js_fires_two_clicks(self):
        self.assertIn("el.click(); el.click();", DOUBLE_CLICK_JS.replace("\n", " "))

    def test_json_rows_accepts_list_or_results(self):
        self.assertEqual(json_rows([{"id": "a"}]), [{"id": "a"}])
        self.assertEqual(json_rows({"results": [{"id": "b"}]}), [{"id": "b"}])
        self.assertEqual(json_rows({"count": 0}), [])
        self.assertEqual(json_rows(None), [])

    def test_ids_named_filters_title(self):
        payload = {
            "results": [
                {"id": "1", "name": "keep"},
                {"id": "2", "name": "other"},
                {"name": "keep"},
                {"id": "3", "name": "keep"},
            ]
        }
        self.assertEqual(ids_named(payload, "keep"), ["1", "3"])

    def test_apollo_project_id(self):
        payload = [
            {"id": "x", "identifier": "OTHER"},
            {"id": "apollo", "identifier": "APOLLO"},
        ]
        self.assertEqual(project_id_for_identifier(payload), "apollo")
        self.assertIsNone(project_id_for_identifier(payload, "MISSING"))
        self.assertIsNone(
            project_id_for_identifier(
                [{"id": "a", "identifier": "APOLLO"}, {"id": "b", "identifier": "APOLLO"}]
            )
        )

    def test_double_create_exit_codes(self):
        self.assertEqual(double_create_exit(["a", "b"]), 1)
        self.assertEqual(double_create_exit(["a"]), 0)
        self.assertEqual(double_create_exit([]), 2)


if __name__ == "__main__":
    unittest.main()
