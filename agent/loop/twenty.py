"""Conservative coverage from Twenty GraphQL responses observed in the browser."""

from urllib.parse import unquote, urlsplit

WRITE_FIELDS = frozenset({"createCompany", "createPerson", "createOpportunity"})
SIGN_IN_PATHS = frozenset({"/", "/welcome", "/sign-in", "/signin", "/login"})


def covered_crm_journeys(journeys, history, base_url, brief):
    origin = urlsplit(base_url)
    emails = _brief_emails(brief)
    authenticated = set()
    created = {}
    company_people = set()
    people_company = set()
    done = set()
    signed_in = set()
    for step in history:
        obs = step.get("observation") or {}
        url = urlsplit(obs.get("url") or "")
        if (url.scheme, url.netloc) != (origin.scheme, origin.netloc):
            continue
        role = step.get("role")
        for event in obs.get("crm_events") or []:
            field = event.get("field")
            rows = event.get("rows") or []
            if field in ("currentUser", "me"):
                for record in rows:
                    email = _record_email(record)
                    if email and email in emails:
                        authenticated.add(role)
            if (
                role == "guest"
                and field in WRITE_FIELDS
                and role in authenticated
                and not any(isinstance(record.get("id"), str) and record.get("id") for record in rows)
                and (event.get("denied") or not rows)
            ):
                done.add("guest is denied a change")
            if role not in authenticated:
                continue
            if role not in ("admin", "member"):
                continue
            for record in rows:
                if not record.get("id"):
                    continue
                key = role, record["id"]
                if field in WRITE_FIELDS:
                    created[key] = (field, record)
                elif field in ("company", "companies"):
                    company_people.update(
                        (role, record["id"], person) for person in record.get("people") or []
                    )
                    initial = created.get(key)
                    if initial and initial[0] == "createCompany" and _same_name(initial[1], record):
                        done.add("create a company")
                elif field in ("person", "people"):
                    company_id = record.get("companyId")
                    if key in created and created[key][0] == "createPerson" and company_id:
                        if (role, company_id) in created:
                            people_company.add((role, company_id, record["id"]))
                elif field in ("opportunity", "opportunities"):
                    if key in created and created[key][0] == "createOpportunity":
                        done.add("create an opportunity")
        if role in authenticated and step.get("outcome") == "ok" and _crm_app_path(url.path):
            signed_in.add(role)
            opened = unquote(url.geturl())
            if role in ("admin", "member"):
                for (saved_role, record_id), (field, _record) in created.items():
                    if saved_role == role and record_id and record_id in opened:
                        if field == "createCompany":
                            done.add("create a company")
                        elif field == "createOpportunity":
                            done.add("create an opportunity")
    if signed_in:
        done.add("sign in")
    if people_company & company_people:
        done.add("create a person and link it")
    folded = {name.casefold() for name in done}
    return [name for name in journeys if name.casefold() in folded]


def _brief_emails(brief):
    emails = set()
    for line in brief.splitlines():
        for cell in line.strip().strip("|").split("|"):
            value = cell.strip().casefold()
            if "@" in value:
                emails.add(value)
    return emails


def _record_email(record):
    email = record.get("email")
    if isinstance(email, str) and "@" in email:
        return email.casefold()
    for key in ("userEmail", "primaryEmail"):
        value = record.get(key)
        if isinstance(value, str) and "@" in value:
            return value.casefold()
    user = record.get("user")
    if isinstance(user, dict):
        return _record_email(user)
    emails = record.get("emails")
    if isinstance(emails, dict):
        return _record_email(emails)
    return None


def _same_name(created_record, read_record):
    left = created_record.get("name")
    right = read_record.get("name")
    return bool(left) and left == right


def _crm_app_path(path):
    lowered = (path or "/").casefold().rstrip("/") or "/"
    if lowered in SIGN_IN_PATHS or lowered.startswith("/welcome"):
        return False
    return True
