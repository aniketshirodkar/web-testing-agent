"""seed-04. Exit 1 while the create-project name input is required and unlabeled."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _client import base_url, env, login_browser, playwright  # noqa: E402
from _locators import (  # noqa: E402
    CREATE_PROJECT_OPENERS,
    NAME_FIELD_JS,
    is_unlabeled_required,
)


def click_create_project(page):
    last_error = None
    for index, name in enumerate(CREATE_PROJECT_OPENERS):
        timeout = 15000 if index == 0 else 3000
        for role in ("button", "link"):
            loc = page.get_by_role(role, name=name)
            try:
                loc.first.click(timeout=timeout)
                return name
            except Exception as exc:
                last_error = exc
    raise RuntimeError("create-project control was not found") from last_error


def main():
    email, password, slug = env("PLANE_EMAIL"), env("PLANE_PASSWORD"), env("PLANE_WORKSPACE")
    if not all([email, password, slug]):
        print("Set PLANE_EMAIL, PLANE_PASSWORD, and PLANE_WORKSPACE", file=sys.stderr)
        return 2
    sync = playwright()
    if sync is None:
        print("playwright is not installed", file=sys.stderr)
        return 2
    snapshot = None
    with sync() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1400, "height": 900})
        try:
            login_browser(context, email, password)
        except RuntimeError as exc:
            print(exc, file=sys.stderr)
            browser.close()
            return 2
        page = context.new_page()
        try:
            page.goto(
                "%s/%s/projects/" % (base_url(), slug),
                wait_until="domcontentloaded",
                timeout=30000,
            )
            clicked = click_create_project(page)
            dialog = page.get_by_role("dialog")
            dialog.wait_for(state="visible", timeout=15000)
            field = dialog.locator("input#name, input[name='name']")
            field.first.wait_for(state="visible", timeout=15000)
            snapshot = field.first.evaluate(NAME_FIELD_JS)
            print(
                "opened via %s; required=%s aria_label=%r labels=%s placeholder=%r"
                % (
                    clicked,
                    snapshot.get("required"),
                    snapshot.get("aria_label"),
                    snapshot.get("labels"),
                    snapshot.get("placeholder"),
                )
            )
        except Exception as exc:
            print("create-project control was not found (%s)" % type(exc).__name__, file=sys.stderr)
            browser.close()
            return 2
        browser.close()
    if is_unlabeled_required(snapshot):
        print("required name input has no accessible name")
        return 1
    return 0


if __name__ == "__main__":
    try:
        result = main()
    except Exception as exc:
        print("Oracle inconclusive (%s)" % type(exc).__name__, file=sys.stderr)
        result = 2
    sys.exit(result)
