"""seed-07. Exit 1 when reloading the work item posts the same comment again."""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _client import base_url, env, login_browser, playwright  # noqa: E402


def main():
    email, password, slug = env("PLANE_EMAIL"), env("PLANE_PASSWORD"), env("PLANE_WORKSPACE")
    identifier = env("PLANE_PROJECT_IDENTIFIER")
    sequence = env("PLANE_ISSUE_SEQUENCE")
    if not all([email, password, slug, identifier, sequence]):
        print(
            "Set PLANE_EMAIL, PLANE_PASSWORD, PLANE_WORKSPACE, PLANE_PROJECT_IDENTIFIER, and PLANE_ISSUE_SEQUENCE",
            file=sys.stderr,
        )
        return 2
    sync = playwright()
    if sync is None:
        print("playwright is not installed", file=sys.stderr)
        return 2
    marker = "oracle-refresh-%s" % uuid.uuid4().hex[:8]
    url = "%s/%s/browse/%s-%s" % (base_url(), slug, identifier, sequence)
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
        page.goto(url, wait_until="networkidle")
        editor = page.locator("[contenteditable='true']").last
        if not editor.count():
            print("comment editor was not found", file=sys.stderr)
            browser.close()
            return 2
        editor.click()
        page.keyboard.type(marker)
        page.get_by_role("button", name="Comment").last.click()
        page.wait_for_timeout(1000)
        before = page.locator("text=%s" % marker).count()
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(1000)
        after = page.locator("text=%s" % marker).count()
        browser.close()
    if after > before and after >= 2:
        print("comment count went from %s to %s" % (before, after))
        return 1
    if after == before and before >= 1:
        return 0
    print("comment count before %s after %s" % (before, after), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
