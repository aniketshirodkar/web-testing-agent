"""Keep trial passwords at the browser boundary."""

import re


def account_rows(brief):
    """Map environment-style references to values from the brief's account table."""
    for line in brief.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and "@" in cells[1] and cells[0] and cells[2]:
            role = re.sub(r"[^A-Z0-9]+", "_", cells[0].upper()).strip("_")
            yield cells[0], cells[1], "WTA_PASSWORD_" + role, cells[2]


def passwords(brief):
    return {key: password for _, _, key, password in account_rows(brief)}


def redact(value, secrets):
    if isinstance(value, str):
        for key, secret in sorted(secrets.items(), key=lambda pair: -len(pair[1])):
            value = value.replace(secret, "${" + key + "}")
        return value
    if isinstance(value, list):
        return [redact(item, secrets) for item in value]
    if isinstance(value, dict):
        return {redact(key, secrets): redact(item, secrets) for key, item in value.items()}
    return value


def browser_action(action, secrets):
    live = dict(action)
    if live["type"] == "type":
        for key, secret in secrets.items():
            if live["value"] == "${" + key + "}":
                live["value"] = secret
                break
    return live
