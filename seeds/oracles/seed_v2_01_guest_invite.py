"""seed-v2-01. Exit 1 when a project guest can send a project invitation.

Only a project admin may invite. The v2 api image lets ROLE.GUEST through.
"""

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
        print("Set PLANE_EMAIL, PLANE_PASSWORD, PLANE_GUEST_EMAIL, PLANE_GUEST_PASSWORD, and PLANE_WORKSPACE",
              file=sys.stderr)
        return 2
    admin, guest = PlaneClient(), PlaneClient()
    try:
        guest.login(guest_email, guest_password)
        guest_id = guest.me()["id"]
        admin.login(admin_email, admin_password)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 2
    token = uuid.uuid4().hex[:8].upper()
    status, project = admin.json("POST", "/api/workspaces/%s/projects/" % slug,
                                 {"name": "oracle invite %s" % token, "identifier": token})
    if status not in (200, 201) or not isinstance(project, dict):
        print("could not create a project: %s" % status, file=sys.stderr)
        return 2
    project_id = project["id"]
    status, _ = admin.json("POST", "/api/workspaces/%s/projects/%s/members/" % (slug, project_id),
                           {"members": [{"member_id": guest_id, "role": 5}]})
    if status not in (200, 201):
        print("could not add the guest: %s" % status, file=sys.stderr)
        return 2
    status, _ = guest.json("POST", "/api/workspaces/%s/projects/%s/invitations/" % (slug, project_id),
                           {"emails": [{"email": "oracle-%s@example.com" % token.lower(), "role": 15}]})
    # The endpoint is admin-only. A guest who gets past the permission check
    # reaches the handler, which then crashes with 500 on its own role lookup.
    # Either way the request was not refused, so the defect is present.
    if status in (200, 201, 500):
        print("guest invitation not refused: %s" % status)
        return 1
    if status in (401, 403):
        return 0
    print("unexpected invitation status %s" % status, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
