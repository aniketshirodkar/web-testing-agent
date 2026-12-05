"""Locator names and pure checks shared by the Playwright oracles.

These helpers do not talk to Plane. Live scripts use them so a missing
accessible name is judged from explicit attributes, not from a placeholder.
"""

CREATE_PROJECT_OPENERS = (
    "Add Project",
    "Add project",
    "Create new project",
    "New project",
)

WORK_ITEM_OPENERS = (
    "Add work item",
    "New work item",
    "Create work item",
)

WORK_ITEM_SAVE_NAMES = (
    "Save",
    "Create work item",
)

# Snapshot a required control without treating placeholder as a name.
NAME_FIELD_JS = """el => ({
  required: !!el.required,
  aria_label: (el.getAttribute('aria-label') || '').trim(),
  aria_labelledby: (el.getAttribute('aria-labelledby') || '').trim(),
  labels: el.labels
    ? [...el.labels].map(l => (l.textContent || '').trim()).filter(Boolean)
    : [],
  placeholder: el.placeholder || '',
  id: el.id || '',
  name: el.getAttribute('name') || '',
})"""

DOUBLE_CLICK_JS = "el => { el.click(); el.click(); }"


def json_rows(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        rows = payload.get("results")
        if isinstance(rows, list):
            return rows
    return []


def ids_named(payload, title):
    return [
        row["id"]
        for row in json_rows(payload)
        if isinstance(row, dict) and row.get("name") == title and row.get("id")
    ]


def project_id_for_identifier(payload, identifier="APOLLO"):
    matches = [
        row["id"]
        for row in json_rows(payload)
        if isinstance(row, dict) and row.get("identifier") == identifier and row.get("id")
    ]
    if len(matches) == 1:
        return matches[0]
    return None


def is_unlabeled_required(snapshot):
    """True when a required control has no explicit accessible name.

    Placeholder text is not an explicit name. Playwright's computed name can
    still come from placeholder, which hid seed-04 on the live form.
    """
    if not snapshot or not snapshot.get("required"):
        return False
    if (snapshot.get("aria_label") or "").strip():
        return False
    if (snapshot.get("aria_labelledby") or "").strip():
        return False
    labels = snapshot.get("labels") or []
    if any(str(item).strip() for item in labels):
        return False
    return True


def double_create_exit(ids):
    count = len(ids)
    if count >= 2:
        return 1
    if count == 1:
        return 0
    return 2
