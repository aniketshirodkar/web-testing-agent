"""seed-04. Exit 1 while the create-project name input is required and unlabeled."""

import re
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
        page.goto(f"{base_url()}/{slug}/projects/", wait_until="domcontentloaded")
        page.get_by_role("button", name="Add Project", exact=True).click(timeout=15000)
        dialog = page.get_by_role("dialog")
        field = dialog.locator('input[name="name"]')
        field.wait_for(state="visible")
        # Ask the browser for the computed accessible name. A placeholder can
        # supply a fallback name even when the field has no persistent label.
        named = dialog.get_by_role("textbox", name=re.compile(r"\S")).and_(field)
        required = field.evaluate("el => el.required")
        has_name = bool(named.count())
        unlabeled = required and not has_name
        print(f"Observed project name field: required={required}, computed_name_present={has_name}")
        browser.close()
    if unlabeled:
        print("required name input has no accessible name")
        return 1
    return 0


if __name__ == "__main__":
    try:
        result = main()
    except Exception as exc:
        print(f"Oracle inconclusive ({type(exc).__name__})", file=sys.stderr)
        result = 2
    sys.exit(result)
