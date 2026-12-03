"""Shared HTTP session for the defect oracles.

Exit codes used by every oracle:
  0  the checked behavior matches the product, so the defect is absent
  1  the defect is present
  2  the oracle could not run (missing account, missing tool, or setup error)

These scripts were not executed against the running app.
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar


class PlaneClient:
    def __init__(self, base_url=None):
        self.base = (base_url or os.environ.get("PLANE_BASE_URL") or "http://localhost:8080").rstrip("/")
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.csrf = None

    def request(self, method, path, json_body=None, form=None, headers=None):
        data = None
        hdrs = {
            "Accept": "application/json",
            "Referer": self.base + "/",
            "Origin": self.base,
        }
        if self.csrf:
            hdrs["X-CSRFToken"] = self.csrf
        if headers:
            hdrs.update(headers)
        if json_body is not None:
            data = json.dumps(json_body).encode()
            hdrs["Content-Type"] = "application/json"
        elif form is not None:
            data = urllib.parse.urlencode(form).encode()
            hdrs["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(self.base + path, data=data, headers=hdrs, method=method)
        try:
            with self.opener.open(req) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()

    def refresh_csrf(self):
        status, raw = self.request("GET", "/auth/get-csrf-token/")
        if status != 200:
            raise RuntimeError("csrf status %s" % status)
        self.csrf = json.loads(raw.decode())["csrf_token"]
        return self.csrf

    def login(self, email, password):
        self.refresh_csrf()
        self.request(
            "POST",
            "/auth/sign-in/",
            form={
                "email": email,
                "password": password,
                "csrfmiddlewaretoken": self.csrf,
            },
        )
        self.refresh_csrf()
        status, _ = self.request("GET", "/api/users/me/")
        if status != 200:
            raise RuntimeError("login failed: %s" % status)
        return status

    def json(self, method, path, body=None):
        status, raw = self.request(method, path, json_body=body)
        parsed = None
        if raw:
            try:
                parsed = json.loads(raw.decode())
            except json.JSONDecodeError:
                parsed = None
        return status, parsed

    def me(self):
        status, body = self.json("GET", "/api/users/me/")
        if status != 200 or not isinstance(body, dict):
            raise RuntimeError("users/me status %s" % status)
        return body


def env(name):
    value = os.environ.get(name, "").strip()
    return value or None


def base_url():
    return (os.environ.get("PLANE_BASE_URL") or "http://localhost:8080").rstrip("/")


def login_browser(context, email, password, base=None):
    """Sign in through the Playwright request context so the page shares the cookie."""
    root = (base or base_url()).rstrip("/")
    token_resp = context.request.get(root + "/auth/get-csrf-token/")
    if token_resp.status != 200:
        raise RuntimeError("csrf status %s" % token_resp.status)
    token = token_resp.json()["csrf_token"]
    context.request.post(
        root + "/auth/sign-in/",
        form={"email": email, "password": password, "csrfmiddlewaretoken": token},
        headers={"X-CSRFToken": token, "Referer": root + "/"},
    )
    me = context.request.get(root + "/api/users/me/")
    if me.status != 200:
        raise RuntimeError("login failed: %s" % me.status)
    return me.json()


def playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright
