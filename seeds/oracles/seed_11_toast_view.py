"""seed-11. Exit 1 when the create-work-item toast View action opens workspace settings.

After a work item is created, View should open that work item.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _client import env, login_browser, playwright  # noqa: E402


def main():
    email, password, slug = env("PLANE_EMAIL"), env("PLANE_PASSWORD"), env("PLANE_WORKSPACE")
    project_id = env("PLANE_PROJECT_ID")
    if not all([email, password, slug, project_id]):
        print("Set PLANE_EMAIL, PLANE_PASSWORD, PLANE_WORKSPACE, and PLANE_PROJECT_ID", file=sys.stderr)
        return 2
    sync = playwright()
    if sync is None:
        print("playwright is not installed", file=sys.stderr)
        return 2
    with sync() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            context = browser.new_context()
            login_browser(context, email, password)
            page = context.new_page()
            page.goto("http://localhost:8080/%s/projects/%s/issues/" % (slug, project_id), wait_until="load")
            page.get_by_role("button", name="New work item", exact=True).first.click()
            page.get_by_placeholder("Title").fill("oracle toast view")
            page.get_by_role("button", name="Save", exact=True).first.click()
            view = page.get_by_role("link", name="View", exact=True).first
            view.wait_for(timeout=10000)
            href = view.get_attribute("href") or ""
            view.click()
            page.wait_for_load_state("load")
            landed = page.url
        except Exception as exc:
            print("setup failed: %s" % type(exc).__name__, file=sys.stderr)
            return 2
        finally:
            browser.close()
    if "/settings" in href or "/settings" in landed:
        print("View opens settings: %s" % (href or landed))
        return 1
    if "/browse/" in landed or "/issues/" in landed:
        return 0
    print("unexpected destination %s" % landed, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
