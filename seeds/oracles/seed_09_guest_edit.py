"""seed-09. Exit 1 when a guest can PATCH a work item they did not create."""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _client import PlaneClient, env  # noqa: E402


def main():
    admin_email, admin_password = env("PLANE_EMAIL"), env("PLANE_PASSWORD")
    guest_email, guest_password = env("PLANE_GUEST_EMAIL"), env("PLANE_GUEST_PASSWORD")
    slug = env("PLANE_WORKSPACE")
    if not all([admin_email, admin_password, guest_email, guest_password, slug]):
        print(
            "Set PLANE_EMAIL, PLANE_PASSWORD, PLANE_GUEST_EMAIL, PLANE_GUEST_PASSWORD, and PLANE_WORKSPACE",
            file=sys.stderr,
        )
        return 2
    admin = PlaneClient()
    guest = PlaneClient()
    try:
        guest.login(guest_email, guest_password)
        guest_id = guest.me()["id"]
        admin.login(admin_email, admin_password)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 2
    token = uuid.uuid4().hex[:8].upper()
    status, project = admin.json(
        "POST",
        "/api/workspaces/%s/projects/" % slug,
        {"name": "oracle guest edit %s" % token, "identifier": token},
    )
    if status not in (200, 201) or not isinstance(project, dict):
        print("could not create a project: %s" % status, file=sys.stderr)
        return 2
    project_id = project["id"]
    status, _ = admin.json(
        "POST",
        "/api/workspaces/%s/projects/%s/members/" % (slug, project_id),
        {"members": [{"member_id": guest_id, "role": 5}]},
    )
    if status not in (200, 201):
        print("could not add the guest: %s" % status, file=sys.stderr)
        return 2
    status, issue = admin.json(
        "POST",
        "/api/workspaces/%s/projects/%s/issues/" % (slug, project_id),
        {"name": "guest must not edit"},
    )
    if status not in (200, 201) or not isinstance(issue, dict):
        print("could not create a work item: %s" % status, file=sys.stderr)
        return 2
    status, _ = guest.json(
        "PATCH",
        "/api/workspaces/%s/projects/%s/issues/%s/" % (slug, project_id, issue["id"]),
        {"priority": "low"},
    )
    if status in (200, 204):
        print("guest patch status %s" % status)
        return 1
    if status == 403:
        return 0
    print("unexpected patch status %s" % status, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
