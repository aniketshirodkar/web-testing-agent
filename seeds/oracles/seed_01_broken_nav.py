"""seed-01. Exit 1 while Your work links to /profiles/ instead of /profile/."""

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
        page.goto(base_url() + "/" + slug + "/", wait_until="networkidle")
        hrefs = page.eval_on_selector_all("a[href]", "els => els.map(el => el.getAttribute('href') || '')")
        browser.close()
    broken = [href for href in hrefs if "/profiles/" in href]
    if broken:
        print("broken Your work hrefs: %s" % broken)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
