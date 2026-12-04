"""seed-06. Exit 1 when two clicks on Save create two work items."""

import re
import sys
import time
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
    if not all([email, password, slug]):
        print("Set PLANE_EMAIL, PLANE_PASSWORD, and PLANE_WORKSPACE", file=sys.stderr)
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
        if not project_id:
            response = context.request.get(f"{base_url()}/api/workspaces/{slug}/projects/")
            if response.status != 200:
                raise RuntimeError("Could not load workspace projects")
            projects = response.json()
            if isinstance(projects, dict):
                projects = projects.get("results", [])
            matches = [p["id"] for p in projects if p.get("identifier") == "APOLLO"]
            if len(matches) != 1:
                raise RuntimeError("Set PLANE_PROJECT_ID to select a project")
            project_id = matches[0]
        page = context.new_page()
        page.goto(f"{base_url()}/{slug}/projects/{project_id}/issues/", wait_until="domcontentloaded")
        page.get_by_role("button", name=re.compile(r"^(new|add|create) work item$", re.I)).first.click()
        dialog = page.get_by_role("dialog")
        dialog.locator("#name").fill(title)
        dialog.get_by_role("button", name=re.compile(r"^(save|create work item)$", re.I)).first.dblclick()
        endpoint = f"{base_url()}/api/workspaces/{slug}/projects/{project_id}/issues/"
        deadline = time.monotonic() + 6
        ids = set()
        while True:
            listed = context.request.get(endpoint, timeout=5000)
            try:
                if listed.status != 200:
                    raise RuntimeError(f"issue list HTTP {listed.status}")
                body = listed.json()
            finally:
                listed.dispose()
            rows = body if isinstance(body, list) else body.get("results")
            if not isinstance(rows, list):
                raise RuntimeError("issue list did not return rows")
            ids.update(row["id"] for row in rows if isinstance(row, dict)
                       and row.get("name") == title and row.get("id"))
            if len(ids) >= 2 or time.monotonic() >= deadline:
                break
            page.wait_for_timeout(250)
        print(f"title={title} observed_count={len(ids)} ids={sorted(ids)}")
        if len(ids) >= 2:
            return 1
        return 0 if ids else 2


if __name__ == "__main__":
    try:
        result = main()
    except Exception as exc:
        print(f"Oracle inconclusive ({type(exc).__name__})", file=sys.stderr)
        result = 2
    sys.exit(result)
