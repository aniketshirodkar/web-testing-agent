"""seed-03. Exit 1 while the project pages list returns 500."""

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
    project_id = env("PLANE_PROJECT_ID")
    if not project_id:
        token = uuid.uuid4().hex[:8].upper()
        status, project = client.json(
            "POST",
            "/api/workspaces/%s/projects/" % slug,
            {"name": "oracle pages %s" % token, "identifier": token},
        )
        if status not in (200, 201) or not isinstance(project, dict):
            print("could not create a project: %s" % status, file=sys.stderr)
            return 2
        project_id = project["id"]
    status, _ = client.json("GET", "/api/workspaces/%s/projects/%s/pages/" % (slug, project_id))
    if status >= 500:
        print("pages list status %s" % status)
        return 1
    if status == 200:
        return 0
    print("unexpected pages status %s" % status, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
