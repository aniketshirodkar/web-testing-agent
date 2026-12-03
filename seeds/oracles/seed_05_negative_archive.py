"""seed-05. Exit 1 while a project accepts archive_in=-1."""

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
        {"name": "oracle archive %s" % token, "identifier": token},
    )
    if status not in (200, 201) or not isinstance(project, dict):
        print("could not create a project: %s" % status, file=sys.stderr)
        return 2
    project_id = project["id"]
    status, body = client.json(
        "PATCH",
        "/api/workspaces/%s/projects/%s/" % (slug, project_id),
        {"archive_in": -1},
    )
    if status == 400:
        return 0
    if status != 200:
        print("unexpected archive update status %s" % status, file=sys.stderr)
        return 2
    saved = body.get("archive_in") if isinstance(body, dict) else None
    if saved is None:
        status, body = client.json("GET", "/api/workspaces/%s/projects/%s/" % (slug, project_id))
        saved = body.get("archive_in") if isinstance(body, dict) else None
    if saved == -1:
        print("archive_in saved as -1")
        return 1
    print("archive_in is %s" % saved, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
