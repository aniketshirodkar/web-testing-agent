"""seed-06. Exit 1 when two clicks on Save create two work items."""

import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _client import base_url, env, login_browser, playwright  # noqa: E402
from _locators import (  # noqa: E402
    DOUBLE_CLICK_JS,
    WORK_ITEM_OPENERS,
    WORK_ITEM_SAVE_NAMES,
    double_create_exit,
    ids_named,
    project_id_for_identifier,
)


def click_named(page, names, timeout=15000):
    last_error = None
    for index, name in enumerate(names):
        wait = timeout if index == 0 else 3000
        loc = page.get_by_role("button", name=name)
        try:
            loc.first.click(timeout=wait)
            return name
        except Exception as exc:
            last_error = exc
    raise RuntimeError("work item control was not found") from last_error


def list_issues(context, slug, project_id):
    listed = context.request.get(
        "%s/api/workspaces/%s/projects/%s/issues/" % (base_url(), slug, project_id),
        timeout=10000,
    )
    if listed.status != 200:
        raise RuntimeError("issue list HTTP %s" % listed.status)
    return listed.json()


def main():
    email, password, slug, project_id = (
        env("PLANE_EMAIL"),
        env("PLANE_PASSWORD"),
        env("PLANE_WORKSPACE"),
        env("PLANE_PROJECT_ID"),
    )
    if not all([email, password, slug]):
        print("Set PLANE_EMAIL, PLANE_PASSWORD, and PLANE_WORKSPACE", file=sys.stderr)
        return 2
    sync = playwright()
    if sync is None:
        print("playwright is not installed", file=sys.stderr)
        return 2
    title = "oracle-double-%s" % uuid.uuid4().hex[:8]
    observed_ids = []
    post_count = 0
    with sync() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1400, "height": 900})
        try:
            login_browser(context, email, password)
        except RuntimeError as exc:
            print(exc, file=sys.stderr)
            browser.close()
            return 2
        try:
            if not project_id:
                response = context.request.get(
                    "%s/api/workspaces/%s/projects/" % (base_url(), slug),
                    timeout=10000,
                )
                if response.status != 200:
                    raise RuntimeError("Could not load workspace projects")
                project_id = project_id_for_identifier(response.json(), "APOLLO")
                if not project_id:
                    raise RuntimeError("Set PLANE_PROJECT_ID to select a project")
            page = context.new_page()
            posts = []

            def track(request):
                url = request.url
                if request.method == "POST" and "/issues/" in url:
                    posts.append(url)

            page.on("request", track)
            page.goto(
                "%s/%s/projects/%s/issues/" % (base_url(), slug, project_id),
                wait_until="domcontentloaded",
                timeout=30000,
            )
            click_named(page, WORK_ITEM_OPENERS)
            dialog = page.get_by_role("dialog")
            dialog.wait_for(state="visible", timeout=15000)
            field = dialog.locator("input#name, input[name='name']")
            field.first.wait_for(state="visible", timeout=15000)
            field.first.fill(title)
            save = None
            for name in WORK_ITEM_SAVE_NAMES:
                loc = dialog.get_by_role("button", name=name)
                if loc.count():
                    save = loc.first
                    break
            if save is None:
                raise RuntimeError("Save control was not found")
            save.wait_for(state="visible", timeout=15000)
            # Two DOM clicks before React handles the first submit. Sequential
            # Playwright clicks wait for the modal to settle and only create one.
            save.evaluate(DOUBLE_CLICK_JS)
            deadline = time.monotonic() + 10
            while True:
                payload = list_issues(context, slug, project_id)
                observed_ids = ids_named(payload, title)
                post_count = len(posts)
                if len(observed_ids) >= 2 or time.monotonic() >= deadline:
                    break
                page.wait_for_timeout(250)
        finally:
            # Copy counts before Playwright shuts down. Do not read API
            # responses after the browser context is closed.
            observed_ids = list(observed_ids)
            post_count = int(post_count)
            browser.close()
    print(
        "title=%s observed_count=%s ids=%s posts=%s"
        % (title, len(observed_ids), observed_ids, post_count)
    )
    return double_create_exit(observed_ids)


if __name__ == "__main__":
    try:
        result = main()
    except Exception as exc:
        print("Oracle inconclusive (%s)" % type(exc).__name__, file=sys.stderr)
        result = 2
    sys.exit(result)
