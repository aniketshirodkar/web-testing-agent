"""Conservative coverage from Twenty GraphQL responses observed in the browser."""

from urllib.parse import urlsplit


def covered_crm_journeys(journeys, history, base_url, brief):
    origin = urlsplit(base_url)
    emails = {line.strip("| ").split("|")[1].strip().casefold() for line in brief.splitlines()
              if line.startswith("|") and len(line.strip("| ").split("|")) >= 3 and "@" in line}
    authenticated = set()
    created = {}
    company_people = set()
    people_company = set()
    done = set()
    for step in history:
        obs = step["observation"]
        url = urlsplit(obs.get("url", ""))
        if (url.scheme, url.netloc) != (origin.scheme, origin.netloc):
            continue
        role = step.get("role")
        for event in obs.get("crm_events", []):
            field = event["field"]
            for record in event["rows"]:
                if field in ("currentUser", "me") and record.get("email", "").casefold() in emails:
                    authenticated.add(role)
                    done.add("Sign in")
                if role not in authenticated or not record.get("id"):
                    continue
                key = role, record["id"]
                if field in ("createCompany", "createPerson", "createOpportunity"):
                    created[key] = (field, record)
                elif field in ("company", "companies"):
                    company_people.update((role, record["id"], person) for person in record.get("people", []))
                    if key in created and created[key][0] == "createCompany" and record.get("name") and record["name"] == created[key][1].get("name"):
                        done.add("Create a company")
                elif field in ("person", "people") and key in created and created[key][0] == "createPerson":
                    if record.get("companyId") and (role, record["companyId"]) in created:
                        people_company.add((role, record["companyId"], record["id"]))
                elif field in ("opportunity", "opportunities") and key in created and created[key][0] == "createOpportunity":
                    if any((role, record.get(k)) in created for k in ("companyId", "pointOfContactId")):
                        done.add("Create an opportunity")
    if people_company & company_people:
        done.add("Create a person and link it")
    return [name for name in journeys if name in done]
