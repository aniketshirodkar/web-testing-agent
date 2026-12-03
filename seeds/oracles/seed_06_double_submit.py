"""seed-06. Exit 1 when two clicks on Save create two work items."""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _client import base_url, env, login_browser, playwright  # noqa: E402


def main():
    email, password, slug, project_id = (
        env("PLANE_EMAIL"),
        env("PLANE_PASSWORD"),
        env("PLANE_WORKSPACE"),
        env("PLANE_PROJECT_ID"),
    )
    if not all([email, password, slug, project_id]):
        print("Set PLANE_EMAIL, PLANE_PASSWORD, PLANE_WORKSPACE, and PLANE_PROJECT_ID", file=sys.stderr)
        return 2
    sync = playwright()
    if sync is None:
        print("playwright is not installed", file=sys.stderr)
        return 2
    title = "oracle-double-%s" % uuid.uuid4().hex[:8]
    with sync() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context()
        try:
            login_browser(context, email, password)
        except RuntimeError as exc:
            print(exc, file=sys.stderr)
            browser.close()
            return 2
        page = context.new_page()
        page.goto("%s/%s/projects/%s/issues" % (base_url(), slug, project_id), wait_until="networkidle")
        opener = page.get_by_role("button", name="New work item")
        if not opener.count():
            opener = page.get_by_role("button", name="Add work item")
        if not opener.count():
            print("new work item button was not found", file=sys.stderr)
            browser.close()
            return 2
        opener.first.click()
        page.locator("#name").last.fill(title)
        save = page.get_by_role("button", name="Save")
        save.first.click()
        try:
            save.first.click(timeout=1500)
        except Exception:
            pass
        page.wait_for_timeout(1500)
        listed = context.request.get(
            "%s/api/workspaces/%s/projects/%s/issues/" % (base_url(), slug, project_id)
        )
        browser.close()
    if listed.status != 200:
        print("issue list status %s" % listed.status, file=sys.stderr)
        return 2
    body = listed.json()
    rows = body if isinstance(body, list) else body.get("results", [])
    matches = [row for row in rows if isinstance(row, dict) and row.get("name") == title]
    if len(matches) >= 2:
        print("created %s work items" % len(matches))
        return 1
    if len(matches) == 1:
        return 0
    print("created %s work items" % len(matches), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
