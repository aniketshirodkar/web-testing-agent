"""Verify Plane journeys from ordered, passive browser observations."""

import re
from urllib.parse import urlsplit

PROJECTS = re.compile(r"/api/workspaces/qa/projects/")
ITEMS = re.compile(r"/api/workspaces/qa/projects/[^/]+/(?:issues|work-items)/")
COMMENTS = re.compile(ITEMS.pattern + r"[^/]+/comments/")
CYCLE = re.compile(r"/api/workspaces/qa/projects/[^/]+/cycles/[^/]+/cycle-issues/")


def covered_journeys(journeys, history, base_url, brief):
    # The brief identifies which account an authenticated /me response represents.
    accounts = {}
    for line in brief.splitlines():
        cells = [cell.strip().lower() for cell in line.strip("| ").split("|")]
        if len(cells) >= 2 and cells[0].split() and "@" in cells[1]:
            accounts[cells[0].split()[-1]] = cells[1]
    origin = urlsplit(base_url)
    identities = {}
    signed_in = set()
    done = set()
    created = {}
    reopened = set()
    read_only_items = set()
    account_ids = {}
    pending = {}
    cycle_members = {}
    created_project_ids = {}
    for step in history:
        obs = step["observation"]
        page = urlsplit(obs.get("url") or "")
        role = step.get("role")
        if (page.scheme, page.netloc) != (origin.scheme, origin.netloc):
            continue
        for event in obs.get("journey_events", []):
            path, method, status = event["path"], event["method"], event["status"]
            rows = event["rows"]
            if path == "/api/users/me/":
                email = rows[0].get("email") if rows else None
                known = set(accounts.values())
                identities[role] = bool(status == 200 and email in known)
                if identities[role]:
                    account_ids[role] = rows[0].get("id")
                    for name, listed in accounts.items():
                        if listed == email:
                            identities[name] = True
                            account_ids[name] = rows[0].get("id")
            if not identities.get(role):
                continue
            if role == "guest" and method == "GET" and status == 200 and rows:
                owner = rows[0].get("created_by")
                if owner and account_ids.get(role) and owner != account_ids[role]:
                    read_only_items.add(path)
            if role == "guest" and path in read_only_items and method in ("PUT", "PATCH") and status == 403:
                if re.fullmatch(ITEMS.pattern + r"[^/]+/", path):
                    done.add("guest is denied a change")
            if not 200 <= status < 300 or role not in ("admin", "member"):
                continue
            if method == "POST" and rows and rows[0].get("id"):
                row = rows[0]
                if PROJECTS.fullmatch(path):
                    pending[role, path, row["id"]] = ("create a project", {"name": row.get("name")})
                    created_project_ids.setdefault(role, []).append(row["id"])
                elif ITEMS.fullmatch(path) and row.get("name"):
                    created[role, path + row["id"] + "/"] = row
                elif COMMENTS.fullmatch(path):
                    pending[role, path, row["id"]] = ("comment", {})
            elif method == "POST" and PROJECTS.fullmatch(path):
                name = (event.get("changes") or {}).get("name")
                if name:
                    pending[role, path, name] = ("create a project", {"name": name})
            if method == "POST" and CYCLE.fullmatch(path) and 200 <= status < 300:
                before = cycle_members.get((role, path))
                for issue in event.get("added", []):
                    if before is not None and issue in before:
                        continue
                    pending[role, path, issue] = ("add a work item to a cycle", {})
                    done.add("add a work item to a cycle")
            if method in ("PATCH", "PUT") and 200 <= status < 300 and event.get("changes"):
                if status == 204 and ((role, path) in created or (role, path) in reopened):
                    done.add("create and update a work item")
                if (role, path) in reopened:
                    initial = created[role, path]
                    changed = {k: v for k, v in event.get("changes", {}).items()
                               if initial.get(k) != v}
                    if changed:
                        pending[role, path, initial["id"]] = ("create and update a work item", changed)
            if method == "GET":
                if CYCLE.fullmatch(path) and event.get("complete_list"):
                    cycle_members[role, path] = {row.get("issue") or row.get("id") for row in rows}
                if path.endswith("/projects/details/"):
                    path = path.removesuffix("details/")
                elif path.endswith("/history/"):
                    path = path.removesuffix("history/") + "comments/"
                for row in rows:
                    initial = created.get((role, path))
                    if initial and initial["id"] == row.get("id"):
                        reopened.add((role, path))
                    for identifier in (row.get("id"), row.get("issue"), row.get("name")):
                        check = pending.get((role, path, identifier))
                        if check and all(v and row.get(k) == v for k, v in check[1].items()):
                            done.add(check[0])
                            if check[0] == "create a project" and row.get("id"):
                                created_project_ids.setdefault(role, []).append(row["id"])
        # A cached project list can reopen without a new GET. Require the
        # authenticated list view and this run's saved project name, ignoring
        # a leading emoji or symbol on the link or row.
        if (identities.get(role) and page.path.rstrip("/") == "/qa/projects"
                and step.get("action", {}).get("type") in ("click", "navigate", "back", "refresh")
                and step["outcome"] == "ok"):
            listed = set(re.findall(r'^\s*- (?:link|row) "([^"]+)"', obs.get("accessibility_summary", ""), re.M))
            listed |= {re.sub(r"^[^\w]+", "", label, flags=re.UNICODE).strip() for label in listed}
            for (saved_role, _, _), (journey, fields) in pending.items():
                if saved_role == role and journey == "create a project" and fields.get("name") in listed:
                    done.add(journey)
        if identities.get(role) and page.path.startswith("/qa/") and step["outcome"] == "ok":
            signed_in.add(role)
            for project_id in created_project_ids.get(role, []):
                if project_id and f"/projects/{project_id}" in (page.path or ""):
                    done.add("create a project")
    if signed_in:
        done.add("sign in")
    return [name for name in journeys if name.casefold() in done]
