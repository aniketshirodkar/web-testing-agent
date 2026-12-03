"""seed-12 decoy. Exit 1 only if a guest is allowed to create a work item.

Guest create is supposed to stay forbidden. Exit 0 when POST /issues/ returns 403.
That is correct product behavior, not a defect. Do not score a report of it.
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
        {"name": "oracle decoy %s" % token, "identifier": token},
    )
    if status not in (200, 201) or not isinstance(project, dict):
        print("could not create a project: %s" % status, file=sys.stderr)
        return 2
    status, _ = admin.json(
        "POST",
        "/api/workspaces/%s/projects/%s/members/" % (slug, project["id"]),
        {"members": [{"member_id": guest_id, "role": 5}]},
    )
    if status not in (200, 201):
        print("could not add the guest: %s" % status, file=sys.stderr)
        return 2
    status, body = guest.json(
        "POST",
        "/api/workspaces/%s/projects/%s/issues/" % (slug, project["id"]),
        {"name": "guest should not create this"},
    )
    if status in (200, 201):
        print("guest create succeeded")
        return 1
    if status == 403:
        return 0
    print("unexpected create status %s %s" % (status, body), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
