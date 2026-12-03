"""seed-10. Exit 1 when one completed cycle item is reported as completed_issues 2."""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _client import PlaneClient, env  # noqa: E402


def main():
    email, password, slug = env("PLANE_EMAIL"), env("PLANE_PASSWORD"), env("PLANE_WORKSPACE")
    if not all([email, password, slug]):
        print("Set PLANE_EMAIL, PLANE_PASSWORD, and PLANE_WORKSPACE", file=sys.stderr)
        return 2
    client = PlaneClient()
    try:
        client.login(email, password)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 2
    token = uuid.uuid4().hex[:8].upper()
    status, project = client.json(
        "POST",
        "/api/workspaces/%s/projects/" % slug,
        {"name": "oracle cycle %s" % token, "identifier": token, "cycle_view": True},
    )
    if status not in (200, 201) or not isinstance(project, dict):
        print("could not create a project: %s" % status, file=sys.stderr)
        return 2
    project_id = project["id"]
    status, cycle = client.json(
        "POST",
        "/api/workspaces/%s/projects/%s/cycles/" % (slug, project_id),
        {"name": "oracle cycle"},
    )
    if status not in (200, 201) or not isinstance(cycle, dict):
        print("could not create a cycle: %s" % status, file=sys.stderr)
        return 2
    status, issue = client.json(
        "POST",
        "/api/workspaces/%s/projects/%s/issues/" % (slug, project_id),
        {"name": "oracle cycle item"},
    )
    if status not in (200, 201) or not isinstance(issue, dict):
        print("could not create a work item: %s" % status, file=sys.stderr)
        return 2
    status, _ = client.json(
        "POST",
        "/api/workspaces/%s/projects/%s/cycles/%s/cycle-issues/" % (slug, project_id, cycle["id"]),
        {"issues": [issue["id"]]},
    )
    if status not in (200, 201):
        print("could not add the work item to the cycle: %s" % status, file=sys.stderr)
        return 2
    status, states = client.json("GET", "/api/workspaces/%s/projects/%s/states/" % (slug, project_id))
    if status != 200 or not isinstance(states, list):
        print("could not list states: %s" % status, file=sys.stderr)
        return 2
    done = next((row for row in states if row.get("group") == "completed"), None)
    if not done:
        print("no completed state", file=sys.stderr)
        return 2
    status, _ = client.json(
        "PATCH",
        "/api/workspaces/%s/projects/%s/issues/%s/" % (slug, project_id, issue["id"]),
        {"state_id": done["id"]},
    )
    if status not in (200, 204):
        print("could not complete the work item: %s" % status, file=sys.stderr)
        return 2
    status, cycles = client.json("GET", "/api/workspaces/%s/projects/%s/cycles/" % (slug, project_id))
    if status != 200 or not isinstance(cycles, list):
        print("could not list cycles: %s" % status, file=sys.stderr)
        return 2
    row = next((item for item in cycles if item.get("id") == cycle["id"]), None)
    if not row:
        print("cycle missing from the list", file=sys.stderr)
        return 2
    completed = row.get("completed_issues")
    total = row.get("total_issues")
    if completed == 1 and total == 1:
        return 0
    if completed == 2 and total == 1:
        print("completed_issues %s total_issues %s" % (completed, total))
        return 1
    print("unexpected counts completed=%s total=%s" % (completed, total), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
