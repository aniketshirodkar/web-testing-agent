"""seed-04. Exit 1 while the create-project name input is required and unlabeled."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _client import base_url, env, login_browser, playwright  # noqa: E402


def main():
    email, password, slug = env("PLANE_EMAIL"), env("PLANE_PASSWORD"), env("PLANE_WORKSPACE")
    if not all([email, password, slug]):
        print("Set PLANE_EMAIL, PLANE_PASSWORD, and PLANE_WORKSPACE", file=sys.stderr)
        return 2
    sync = playwright()
    if sync is None:
        print("playwright is not installed", file=sys.stderr)
        return 2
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
        page.goto("%s/%s/" % (base_url(), slug), wait_until="networkidle")
        opened = False
        for label in ("Create project", "New project", "Add project"):
            button = page.get_by_role("button", name=label)
            link = page.get_by_role("link", name=label)
            if button.count():
                button.first.click()
                opened = True
                break
            if link.count():
                link.first.click()
                opened = True
                break
        if not opened:
            print("create-project control was not found", file=sys.stderr)
            browser.close()
            return 2
        page.wait_for_selector("#name", timeout=10000)
        unlabeled = page.eval_on_selector(
            "#name",
            """el => {
                const named = (el.getAttribute('aria-label') || '').trim();
                const labelled = el.labels && el.labels.length > 0;
                return el.required === true && !named && !labelled;
            }""",
        )
        browser.close()
    if unlabeled:
        print("required name input has no accessible name")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
