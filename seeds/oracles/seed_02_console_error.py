"""seed-02. Exit 1 while the work item list logs the display-properties console error."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _client import base_url, env, login_browser, playwright  # noqa: E402

MARKER = "Unable to read work item display properties"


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
    errors = []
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
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.goto(
            "%s/%s/projects/%s/issues" % (base_url(), slug, project_id),
            wait_until="networkidle",
        )
        page.wait_for_timeout(1000)
        browser.close()
    if any(MARKER in text for text in errors):
        print("console error present")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
