"""No-model crawler over a folder of saved HTML or a base URL.

Fixture pages stand in for a browser with comments:

  <!-- console-error: MESSAGE -->
  <!-- failed-request: URL STATUS -->
  <!-- status: 404 -->

Same-origin links only. depth_limit counts the start page as depth 0.
Folder mode does not use a browser or the network. URL mode fetches
HTML with urllib unless a fetcher is injected. Tests use the folder.
Default for an http URL stays urllib; pass --browser to force Playwright (the matrix does).
With --browser, --email and --password sign in after the first page load, then the crawl starts.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

FUZZ_VALUES = ("", "a" * 200, "-1", "'><x>")
HTML_SUFFIXES = {".html", ".htm"}
LABEL_SKIP_TYPES = {"hidden", "submit", "button", "reset", "image"}
FUZZ_SKIP_TYPES = {"submit", "button", "reset", "image", "file"}
_SKIP_HREF_PREFIXES = ("javascript:", "mailto:", "tel:", "data:")

_CONSOLE_RE = re.compile(r"^console-error:\s*(.*)$", re.IGNORECASE | re.DOTALL)
_FAILED_RE = re.compile(r"^failed-request:\s*(\S+)\s+(\S+)\s*$", re.IGNORECASE)
_STATUS_404_RE = re.compile(r"^status:\s*404\b", re.IGNORECASE)


class Page:
    def __init__(self, links, console_errors, failed_requests, images_missing_alt,
                 unlabeled_inputs, forms, status_404):
        self.links = links
        self.console_errors = console_errors
        self.failed_requests = failed_requests
        self.images_missing_alt = images_missing_alt
        self.unlabeled_inputs = unlabeled_inputs
        self.forms = forms
        self.status_404 = status_404


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.console_errors = []
        self.failed_requests = []
        self.images_missing_alt = []
        self.unlabeled_inputs = []
        self.forms = []
        self.status_404 = False
        self._label_depth = 0
        self._label_fors = set()
        self._controls = []
        self._form_stack = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        attr = {}
        for key, value in attrs:
            attr[key.lower()] = "" if value is None else value
        if tag == "a" and "href" in attr:
            self.links.append(attr["href"])
        elif tag == "img":
            if "alt" not in attr:
                self.images_missing_alt.append(attr.get("src") or "(no src)")
        elif tag == "label":
            self._label_depth += 1
            label_for = attr.get("for", "").strip()
            if label_for:
                self._label_fors.add(label_for)
        elif tag == "form":
            self._form_stack.append({
                "action": attr.get("action", ""),
                "method": (attr.get("method") or "get").lower(),
                "fields": [],
            })
        elif tag == "input":
            self._add_control("input", attr)
        elif tag in {"textarea", "select"}:
            self._add_field(tag, attr)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "label" and self._label_depth:
            self._label_depth -= 1
        elif tag == "form" and self._form_stack:
            self.forms.append(self._form_stack.pop())

    def handle_comment(self, data):
        text = data.strip()
        console = _CONSOLE_RE.match(text)
        if console:
            message = console.group(1).strip()
            self.console_errors.append(message or "(empty)")
            return
        failed = _FAILED_RE.match(text)
        if failed:
            self.failed_requests.append((failed.group(1), failed.group(2)))
            return
        if _STATUS_404_RE.match(text):
            self.status_404 = True

    def finish(self):
        if self._form_stack:
            self.forms.extend(self._form_stack)
            self._form_stack.clear()
        for control in self._controls:
            labeled = (
                control["wrapped"]
                or control["aria"]
                or (control["id"] and control["id"] in self._label_fors)
            )
            if control["type"] in LABEL_SKIP_TYPES or labeled:
                continue
            self.unlabeled_inputs.append(control)

    def _add_control(self, tag, attr):
        ctype = (attr.get("type") or "text").lower()
        control = {
            "tag": tag,
            "type": ctype,
            "name": attr.get("name", ""),
            "id": attr.get("id", "").strip(),
            "wrapped": self._label_depth > 0,
            "aria": bool(attr.get("aria-label", "").strip() or attr.get("aria-labelledby", "").strip()),
        }
        self._controls.append(control)
        self._add_field(tag, attr, ctype)

    def _add_field(self, tag, attr, ctype=None):
        if not self._form_stack:
            return
        name = attr.get("name", "").strip()
        if not name:
            return
        if ctype is None:
            ctype = (attr.get("type") or tag).lower()
        if ctype in FUZZ_SKIP_TYPES:
            return
        self._form_stack[-1]["fields"].append({"name": name, "type": ctype})


def parse_html(html: str) -> Page:
    parser = _Parser()
    parser.feed(html)
    parser.close()
    parser.finish()
    return Page(
        links=parser.links,
        console_errors=parser.console_errors,
        failed_requests=parser.failed_requests,
        images_missing_alt=parser.images_missing_alt,
        unlabeled_inputs=parser.unlabeled_inputs,
        forms=parser.forms,
        status_404=parser.status_404,
    )


def _finding(title, severity, category, expected, actual, evidence, replay_hint):
    return {
        "title": title,
        "severity": severity,
        "category": category,
        "expected": expected,
        "actual": actual,
        "evidence": evidence,
        "replay_hint": replay_hint,
    }


def _failed_severity(status) -> str:
    try:
        code = int(status)
    except (TypeError, ValueError):
        return "minor"
    return "major" if code >= 500 else "minor"


def _mine(page: Page, label: str) -> list[dict]:
    findings = []
    for message in page.console_errors:
        findings.append(_finding(
            title=f"Console error on {label}",
            severity="major",
            category="console_error",
            expected="The page records no console errors",
            actual=message,
            evidence=f"{label} contains <!-- console-error: {message} -->",
            replay_hint=f"Open {label} and read the console-error comment",
        ))
    for url, status in page.failed_requests:
        findings.append(_finding(
            title=f"Failed request {url} on {label}",
            severity=_failed_severity(status),
            category="failed_request",
            expected="Recorded requests succeed",
            actual=f"{url} returned {status}",
            evidence=f"{label} contains <!-- failed-request: {url} {status} -->",
            replay_hint=f"Open {label} and read the failed-request comment for {url}",
        ))
    for src in page.images_missing_alt:
        findings.append(_finding(
            title=f"Image without alt on {label}",
            severity="cosmetic",
            category="accessibility",
            expected="Every img has an alt attribute",
            actual=f"img src={src} has no alt attribute",
            evidence=f"{label} img src={src}",
            replay_hint=f"Open {label} and inspect the img without alt",
        ))
    for control in page.unlabeled_inputs:
        name = control["name"] or control["id"] or "(unnamed)"
        findings.append(_finding(
            title=f"Input without a label on {label}",
            severity="major",
            category="accessibility",
            expected="Every input has an associated label",
            actual=(
                f"<{control['tag']} name={control['name']} "
                f"type={control['type']}> has no label"
            ),
            evidence=f"{label} input name={name} type={control['type']}",
            replay_hint=f"Open {label} and inspect the unlabeled input named {name}",
        ))
    return findings


def _broken(source: str, target: str, reason: str) -> dict:
    return _finding(
        title=f"Broken link to {target}",
        severity="minor",
        category="broken_link",
        expected="Same-origin link targets exist and are not marked 404",
        actual=f"{target} from {source}: {reason}",
        evidence=f"{source} links to {target}",
        replay_hint=f"Open {source} and follow the link to {target}",
    )


def _is_url(source) -> bool:
    return isinstance(source, str) and source.split("://", 1)[0].lower() in {"http", "https"}


def _check_depth(depth_limit: int) -> int:
    if not isinstance(depth_limit, int) or isinstance(depth_limit, bool):
        raise TypeError("depth_limit must be an int")
    if depth_limit < 0:
        raise ValueError("depth_limit must be >= 0")
    return depth_limit


def _resolve_file_link(href: str, page: Path, root: Path):
    raw = (href or "").strip()
    if not raw or raw.startswith("#"):
        return None
    lowered = raw.lower()
    if lowered.startswith(_SKIP_HREF_PREFIXES) or raw.startswith("//"):
        return None
    split = urllib.parse.urlsplit(raw)
    # Any scheme (http, https, file, ...) is outside the fixture origin.
    if split.scheme:
        return None
    path_part = urllib.parse.unquote(split.path)
    if not path_part:
        return None
    if path_part.startswith("/"):
        candidate = root
        for part in path_part.split("/"):
            if part in {"", "."}:
                continue
            if part == "..":
                return None
            candidate = candidate / part
    else:
        candidate = page.parent
        for part in path_part.split("/"):
            if part in {"", "."}:
                continue
            if part == "..":
                candidate = candidate.parent
            else:
                candidate = candidate / part
    try:
        resolved = candidate.resolve()
        resolved.relative_to(root.resolve())
    except ValueError:
        return None
    return resolved


def _crawl_files(source: Path, depth_limit: int) -> list[dict]:
    source = source.resolve()
    if source.is_dir():
        root = source
        start = (root / "index.html").resolve()
        if not start.is_file():
            raise FileNotFoundError(f"no index.html in {root}")
    elif source.is_file():
        start = source
        root = source.parent.resolve()
    else:
        raise FileNotFoundError(source)

    cache = {}

    def load(path: Path) -> Page:
        path = path.resolve()
        if path not in cache:
            text = path.read_text(encoding="utf-8", errors="replace")
            cache[path] = parse_html(text)
        return cache[path]

    def label_for(path: Path) -> str:
        return path.resolve().relative_to(root).as_posix()

    findings = []
    queue = [(start, 0)]
    seen = set()
    while queue:
        path, depth = queue.pop(0)
        path = path.resolve()
        if path in seen:
            continue
        seen.add(path)
        page = load(path)
        label = label_for(path)
        if page.status_404:
            if depth == 0:
                findings.append(_broken(label, label, "page is marked 404"))
            continue
        findings.extend(_mine(page, label))
        for href in page.links:
            target = _resolve_file_link(href, path, root)
            if target is None:
                continue
            if not target.exists() or not target.is_file():
                shown = href.strip()
                try:
                    shown = target.relative_to(root).as_posix()
                except ValueError:
                    pass
                findings.append(_broken(label, shown, "target is missing from the fixture"))
                continue
            if target.suffix.lower() not in HTML_SUFFIXES:
                continue
            loaded = load(target)
            target_label = label_for(target)
            if loaded.status_404:
                findings.append(_broken(label, target_label, "target is marked 404"))
                continue
            if depth < depth_limit and target.resolve() not in seen:
                queue.append((target.resolve(), depth + 1))
    return findings


def _origin(url: str):
    parts = urllib.parse.urlsplit(url)
    return (parts.scheme.lower(), (parts.hostname or "").lower(), parts.port)


def _clean_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ""))


def _same_origin_links(page_url: str, hrefs, *, origin=None):
    if origin is None:
        origin = _origin(page_url)
    for href in hrefs:
        raw = (href or "").strip()
        if not raw or raw.startswith("#") or raw.lower().startswith(_SKIP_HREF_PREFIXES):
            continue
        absolute = _clean_url(urllib.parse.urljoin(page_url, raw))
        parts = urllib.parse.urlsplit(absolute)
        if parts.scheme not in {"http", "https"}:
            continue
        if _origin(absolute) != origin:
            continue
        yield absolute


def _urllib_fetch(url: str):
    """Fetch one URL. Not used by fixture-folder tests."""
    request = urllib.request.Request(url, headers={"User-Agent": "scripted-baseline/1"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
            charset = response.headers.get_content_charset() or "utf-8"
            body = raw.decode(charset, errors="replace")
            return response.status, body, response.geturl()
    except urllib.error.HTTPError as error:
        raw = error.read()
        body = raw.decode("utf-8", errors="replace")
        return error.code, body, url


def _crawl_url(base: str, depth_limit: int, fetcher) -> list[dict]:
    cache = {}

    def get(url: str):
        url = _clean_url(url)
        if url not in cache:
            status, body, final = fetcher(url)
            cache[url] = (int(status), body, final)
        return cache[url]

    findings = []
    queue = [(_clean_url(base), 0)]
    seen = set()
    while queue:
        url, depth = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        status, body, _final = get(url)
        marked = status == 404 or parse_html(body).status_404
        if marked:
            if depth == 0:
                findings.append(_broken(url, url, "HTTP 404" if status == 404 else "page is marked 404"))
            continue
        page = parse_html(body)
        findings.extend(_mine(page, url))
        if depth >= depth_limit:
            continue
        for child in _same_origin_links(url, page.links):
            if child in seen:
                continue
            child_status, child_body, _child_final = get(child)
            child_marked = child_status == 404 or parse_html(child_body).status_404
            if child_marked:
                reason = "HTTP 404" if child_status == 404 else "target is marked 404"
                findings.append(_broken(url, child, reason))
                continue
            queue.append((child, depth + 1))
    return findings


def crawl(source, depth_limit=5, fetcher=None):
    """Crawl a fixture directory, an HTML file, or a base URL.

    Returns JSON-ready findings with title, severity, category, expected,
    actual, evidence, and replay_hint. Pure static issues have a replay
    hint instead of a replay script. fetcher, when set, is used only for
    URL mode and must return (status, body, final_url).
    """
    depth_limit = _check_depth(depth_limit)
    if _is_url(source):
        if fetcher is None:
            fetcher = _urllib_fetch
        return _crawl_url(source, depth_limit, fetcher)
    return _crawl_files(Path(source), depth_limit)


_GOTO_TIMEOUT_MS = 30_000
_SETTLE_TIMEOUT_MS = 3_000
_FILL_TIMEOUT_MS = 5_000
_LOGIN_TIMEOUT_MS = 15_000
_CONSOLE_TEXT_LIMIT = 2_000

# React keeps a value tracker on inputs. fill() paints the DOM; the native
# setter plus input/change events is what enables the Continue button.
_LOGIN_VALUE_JS = """(el, value) => {
  const field = el instanceof HTMLTextAreaElement || el instanceof HTMLInputElement;
  if (!field) return "skipped";
  const proto = el instanceof HTMLTextAreaElement
    ? HTMLTextAreaElement.prototype
    : HTMLInputElement.prototype;
  const descriptor = Object.getOwnPropertyDescriptor(proto, "value");
  const setter = descriptor && descriptor.set;
  if (setter) setter.call(el, value);
  else el.value = value;
  if (el._valueTracker) el._valueTracker.setValue("");
  el.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: value }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
  return "set";
}"""

# Rendered DOM snapshot. Chromium uses a placeholder as the name when nothing else names the control.
_SNAPSHOT_JS = """() => {
  const skipLabel = new Set(["hidden", "submit", "button", "reset", "image"]);
  const textTypes = new Set(["text", "search", "email", "url", "tel", "number"]);

  function shown(el) {
    if (typeof el.getClientRects === "function" && el.getClientRects().length === 0) {
      return false;
    }
    const style = window.getComputedStyle(el);
    return style.display !== "none" && style.visibility !== "hidden";
  }

  function labelText(node) {
    return ((node && (node.innerText || node.textContent)) || "").trim();
  }

  function accessibleName(el) {
    const aria = (el.getAttribute("aria-label") || "").trim();
    if (aria) return aria;
    const labelledby = (el.getAttribute("aria-labelledby") || "").trim();
    if (labelledby) {
      const parts = [];
      for (const id of labelledby.split(/\\s+/)) {
        if (!id) continue;
        const text = labelText(document.getElementById(id));
        if (text) parts.push(text);
      }
      if (parts.length) return parts.join(" ");
    }
    if (el.id) {
      let label = null;
      try {
        label = document.querySelector("label[for='" + CSS.escape(el.id) + "']");
      } catch (err) {
        label = null;
      }
      const via = labelText(label);
      if (via) return via;
    }
    const wrap = el.closest ? el.closest("label") : null;
    const wrapped = labelText(wrap);
    if (wrapped) return wrapped;
    const title = (el.getAttribute("title") || "").trim();
    if (title) return title;
    return (el.getAttribute("placeholder") || "").trim();
  }

  function fieldName(el) {
    const name = (el.getAttribute("name") || "").trim();
    if (name) return name;
    const id = (el.getAttribute("id") || "").trim();
    if (id) return id;
    const aria = (el.getAttribute("aria-label") || "").trim();
    if (aria) return aria;
    const placeholder = (el.getAttribute("placeholder") || "").trim();
    if (placeholder) return placeholder;
    return "";
  }

  const links = [];
  for (const anchor of document.querySelectorAll("a[href]")) {
    const raw = anchor.getAttribute("href") || "";
    const href = anchor.href && /^https?:/i.test(anchor.href) ? anchor.href : raw;
    if (href) links.push(String(href));
  }

  const images = [];
  for (const img of document.querySelectorAll("img")) {
    if (img.hasAttribute("alt")) continue;
    images.push(img.getAttribute("src") || "(no src)");
  }

  const unlabeled = [];
  const fields = [];
  let marker = 0;
  for (const el of document.querySelectorAll("input, textarea, select")) {
    const tag = el.tagName.toLowerCase();
    let type = tag;
    if (tag === "input") type = (el.getAttribute("type") || "text").toLowerCase();
    if (!skipLabel.has(type) && !accessibleName(el)) {
      unlabeled.push({
        tag: tag,
        type: type,
        name: (el.getAttribute("name") || "").trim(),
        id: (el.getAttribute("id") || "").trim(),
      });
    }
    const textLike = tag === "textarea" || (tag === "input" && textTypes.has(type));
    if (!textLike || el.disabled || el.readOnly || !shown(el)) continue;
    const id = String(marker);
    marker += 1;
    el.setAttribute("data-scripted-fuzz", id);
    fields.push({
      selector: "[data-scripted-fuzz=\\"" + id + "\\"]",
      name: fieldName(el),
      type: type,
      value: el.value || "",
    });
  }

  return {
    links: links,
    images_missing_alt: images,
    unlabeled_inputs: unlabeled,
    text_fields: fields,
  };
}"""


def _check_page_limit(page_limit) -> int:
    if not isinstance(page_limit, int) or isinstance(page_limit, bool):
        raise TypeError("page_limit must be an int")
    if page_limit < 1:
        raise ValueError("page_limit must be >= 1")
    return page_limit


def _status_of(response):
    if response is None or isinstance(response, bool):
        return None
    if isinstance(response, int):
        return response
    status = getattr(response, "status", None)
    if status is None or isinstance(status, bool):
        return None
    try:
        return int(status)
    except (TypeError, ValueError):
        return None


def _page_url(page, fallback: str) -> str:
    try:
        current = page.url
    except Exception:
        return fallback
    if isinstance(current, str) and current.startswith(("http://", "https://")):
        return current
    return fallback


def _is_navigation_response(response) -> bool:
    request = getattr(response, "request", None)
    if request is None:
        return False
    check = getattr(request, "is_navigation_request", None)
    if not callable(check):
        return False
    try:
        return bool(check())
    except Exception:
        return False


def _clip(text: str) -> str:
    if len(text) > _CONSOLE_TEXT_LIMIT:
        return text[:_CONSOLE_TEXT_LIMIT] + "…"
    return text


def _message_text(msg) -> str:
    text = getattr(msg, "text", "")
    if callable(text):
        try:
            text = text()
        except Exception:
            text = ""
    return _clip(str(text or "").strip())


def _dedupe(items):
    seen = set()
    result = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def _close_quietly(obj) -> None:
    closer = getattr(obj, "close", None)
    if not callable(closer):
        return
    try:
        closer()
    except Exception:
        return


def _handle_dialog(dialog) -> None:
    # beforeunload accept leaves the page and does not save. A confirm or
    # prompt is cancelled so fuzz values are not saved.
    kind = getattr(dialog, "type", "") or ""
    try:
        if kind in {"confirm", "prompt"}:
            dialog.dismiss()
        else:
            dialog.accept()
    except Exception:
        return


def _settle(page) -> None:
    wait = getattr(page, "wait_for_load_state", None)
    if not callable(wait):
        return
    try:
        wait("networkidle", timeout=_SETTLE_TIMEOUT_MS)
    except Exception:
        return


def _listen(page, event, handler) -> None:
    try:
        page.on(event, handler)
    except Exception:
        return


def _snapshot(page) -> dict:
    evaluate = getattr(page, "evaluate", None)
    if not callable(evaluate):
        return {}
    try:
        raw = evaluate(_SNAPSHOT_JS)
    except Exception:
        return {}
    return raw if isinstance(raw, dict) else {}


def _probe_status(page, url: str):
    """Document status via the context request API, without navigating."""
    api = getattr(page, "request", None)
    get = getattr(api, "get", None) if api is not None else None
    if not callable(get):
        return None
    try:
        response = get(url, timeout=_GOTO_TIMEOUT_MS)
    except Exception:
        return None
    return _status_of(response)


def _restore(locator, value: str) -> None:
    try:
        locator.fill(value, timeout=_FILL_TIMEOUT_MS)
    except Exception:
        return


def _fuzz_fields(page, fields, label, exceptions):
    """Record an uncaught page exception that first appears while editing a field."""
    findings = []
    if not isinstance(fields, list) or not hasattr(page, "locator"):
        return findings
    seen = set(exceptions)
    for field in fields:
        if not isinstance(field, dict) or not field.get("selector"):
            continue
        name = field.get("name") or field["selector"]
        original = str(field.get("value") or "")
        locator = page.locator(field["selector"])
        try:
            for value in FUZZ_VALUES:
                start = len(exceptions)
                locator.fill(value, timeout=_FILL_TIMEOUT_MS)
                for error in exceptions[start:]:
                    if error in seen:
                        continue
                    seen.add(error)
                    findings.append(_finding(
                        title=f"Editing {name} raised an exception",
                        severity="major", category="form_fuzz",
                        expected="Editing the field leaves the page responsive",
                        actual=error,
                        evidence={"page": label, "field": name, "value": value, "exception": error},
                        replay_hint=f"Open {label}, fill {name} with {value!r} and inspect the page errors",
                    ))
        except Exception:
            pass
        finally:
            _restore(locator, original)
    return findings


def _dom_list(dom, key) -> list:
    if not isinstance(dom, dict):
        return []
    value = dom.get(key)
    return value if isinstance(value, list) else []


def _rendered_findings(label, console_errors, failed, dom) -> list[dict]:
    findings = []
    for message in console_errors:
        findings.append(_finding(
            title=f"Console error on {label}",
            severity="major",
            category="console_error",
            expected="The page records no console errors",
            actual=message,
            evidence=f"{label} console error: {message}",
            replay_hint=f"Open {label} and read the console error",
        ))
    for failed_url, status in failed:
        findings.append(_finding(
            title=f"Failed request {failed_url} on {label}",
            severity=_failed_severity(status),
            category="failed_request",
            expected="Recorded requests succeed",
            actual=f"{failed_url} returned {status}",
            evidence=f"{label} request {failed_url} returned {status}",
            replay_hint=f"Open {label} and reload while watching {failed_url}",
        ))
    for src in _dom_list(dom, "images_missing_alt"):
        shown = str(src or "(no src)")
        findings.append(_finding(
            title=f"Image without alt on {label}",
            severity="cosmetic",
            category="accessibility",
            expected="Every img has an alt attribute",
            actual=f"img src={shown} has no alt attribute",
            evidence=f"{label} img src={shown}",
            replay_hint=f"Open {label} and inspect the img without alt",
        ))
    for control in _dom_list(dom, "unlabeled_inputs"):
        if not isinstance(control, dict):
            continue
        tag = str(control.get("tag") or "input")
        ctype = str(control.get("type") or "text")
        name = str(control.get("name") or "")
        control_id = str(control.get("id") or "")
        shown = name or control_id or "(unnamed)"
        findings.append(_finding(
            title=f"Input without an accessible name on {label}",
            severity="major",
            category="accessibility",
            expected="Every input has an accessible name",
            actual=f"<{tag} name={name} type={ctype}> has no accessible name",
            evidence=f"{label} input name={shown} type={ctype}",
            replay_hint=f"Open {label} and inspect the unlabeled input named {shown}",
        ))
    return findings


def _not_sign_in_url(url: str) -> bool:
    return "sign-in" not in (url or "").lower()


def _fill_label(page, name: str, value: str) -> None:
    # Label "Password" also matches the show-password button. Use the textbox.
    get_role = getattr(page, "get_by_role", None)
    if callable(get_role):
        locator = get_role("textbox", name=name)
    else:
        locator = page.get_by_label(name)
    first = getattr(locator, "first", None)
    if first is not None:
        locator = first
    click = getattr(locator, "click", None)
    if callable(click):
        try:
            click(timeout=_LOGIN_TIMEOUT_MS)
        except Exception:
            pass
    locator.fill(value, timeout=_LOGIN_TIMEOUT_MS)
    evaluate = getattr(locator, "evaluate", None)
    if not callable(evaluate):
        return
    try:
        evaluate(_LOGIN_VALUE_JS, value)
    except Exception:
        return


def _click_button(page, name: str) -> None:
    page.get_by_role("button", name=name).click(timeout=_LOGIN_TIMEOUT_MS)


def _sign_in(page, email: str, password: str) -> None:
    """Type Email, Continue, Password, then Go to workspace (or Continue)."""
    _fill_label(page, "Email", email)
    _click_button(page, "Continue")
    _fill_label(page, "Password", password)
    try:
        _click_button(page, "Go to workspace")
    except Exception:
        _click_button(page, "Continue")
    wait = getattr(page, "wait_for_url", None)
    if callable(wait):
        wait(_not_sign_in_url, timeout=_LOGIN_TIMEOUT_MS)


def _crawl_rendered(page, start: str, page_limit: int, depth_limit: int, email=None, password=None,
                    record=None) -> list[dict]:
    """record, when set, is called once per rendered page so a caller can trace the crawl."""
    console_buf = []
    failed_buf = []
    exceptions = []

    def on_console(msg):
        try:
            if getattr(msg, "type", None) != "error":
                return
            console_buf.append(_message_text(msg) or "(empty)")
        except Exception:
            return

    def on_pageerror(err):
        try:
            exceptions.append(_clip(str(err).strip()) or "(empty)")
        except Exception:
            return

    def on_response(response):
        try:
            status = int(response.status)
        except Exception:
            return
        if status < 400 or _is_navigation_response(response):
            return
        failed_url = _clip(str(getattr(response, "url", "") or ""))
        failed_buf.append((failed_url, status))

    _listen(page, "console", on_console)
    _listen(page, "pageerror", on_pageerror)
    _listen(page, "response", on_response)
    _listen(page, "dialog", _handle_dialog)

    origin = _origin(start)
    queue = [(start, 0, start)]
    seen = set()
    queued = {start}
    findings = []
    visited = 0
    while queue and visited < page_limit:
        url, depth, source = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        visited += 1
        console_buf.clear()
        failed_buf.clear()
        exceptions.clear()
        try:
            response = page.goto(url, wait_until="domcontentloaded", timeout=_GOTO_TIMEOUT_MS)
        except Exception as exc:
            findings.append(_broken(source, url, f"navigation failed: {_clip(str(exc))}"))
            continue
        _settle(page)
        if visited == 1 and email and password:
            _sign_in(page, email, password)
            _settle(page)
            console_buf.clear()
            failed_buf.clear()
            exceptions.clear()
        status = _status_of(response)
        if status is not None and status >= 400:
            findings.append(_broken(source, url, f"HTTP {status}"))
            continue
        final = _clean_url(_page_url(page, url))
        if _origin(final) != origin:
            continue
        seen.add(final)
        dom = _snapshot(page)
        label = final or url
        field_findings = _fuzz_fields(page, dom.get("text_fields") or [], label, exceptions)
        _settle(page)
        attributed = {f["actual"] for f in field_findings}
        messages = console_buf + [error for error in exceptions if error not in attributed]
        findings.extend(_rendered_findings(label, _dedupe(messages), _dedupe(failed_buf), dom))
        findings.extend(field_findings)
        if record is not None:
            record(page, "navigate", label, "", "Crawl a same-origin page and fuzz its text fields",
                   status, _dedupe(messages), _dedupe(failed_buf))
        # Probe every same-origin link. page_limit only caps rendered pages.
        links = list(_same_origin_links(label, _dom_list(dom, "links"), origin=origin))
        for link in links:
            if link in seen or link in queued:
                continue
            probed = _probe_status(page, link)
            if probed is not None and probed >= 400:
                findings.append(_broken(label, link, f"HTTP {probed}"))
                seen.add(link)
                continue
            if depth >= depth_limit or len(queue) >= page_limit - visited:
                continue
            queued.add(link)
            queue.append((link, depth + 1, label))
    return findings


def _stop_quietly(obj) -> None:
    stopper = getattr(obj, "stop", None)
    if not callable(stopper):
        return
    try:
        stopper()
    except Exception:
        return


def _launch_browser():
    from playwright.sync_api import sync_playwright

    playwright = sync_playwright().start()
    try:
        browser = playwright.chromium.launch(headless=True)
    except Exception:
        _stop_quietly(playwright)
        raise
    return playwright, browser


def crawl_browser(url, *, page_limit=8, browser=None, depth_limit=5, email=None, password=None):
    """Render same-origin pages in Chromium and return findings.

    page_limit caps rendered pages. depth_limit counts the start page as
    depth 0. browser, when set, is used as-is and not closed. Otherwise a
    headless Chromium is launched and closed before this returns. Text
    fields are filled with FUZZ_VALUES and left unsubmitted. When email
    and password are both set, sign in after the first page load, then crawl.
    """
    if not _is_url(url):
        raise ValueError("crawl_browser requires an http(s) URL")
    depth_limit = _check_depth(depth_limit)
    page_limit = _check_page_limit(page_limit)
    start = _clean_url(url)
    if browser is not None:
        page = browser.new_page()
        try:
            return _crawl_rendered(
                page, start, page_limit, depth_limit, email=email, password=password,
            )
        finally:
            _close_quietly(page)
    playwright, owned = _launch_browser()
    try:
        page = owned.new_page()
        try:
            return _crawl_rendered(
                page, start, page_limit, depth_limit, email=email, password=password,
            )
        finally:
            _close_quietly(page)
    finally:
        _close_quietly(owned)
        _stop_quietly(playwright)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Crawl saved HTML or a base URL and print findings")
    parser.add_argument("source", help="Fixture directory, HTML file, or base URL")
    parser.add_argument("--depth-limit", type=int, default=5)
    parser.add_argument("--page-limit", type=int, default=8)
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Force Playwright for an http(s) URL. The default URL fetch stays urllib.",
    )
    parser.add_argument("--email", default=None, help="Sign-in email used with --browser")
    parser.add_argument("--password", default=None, help="Sign-in password used with --browser")
    args = parser.parse_args(argv)
    if args.email or args.password:
        if not args.browser:
            parser.error("--email and --password require --browser")
        if not args.email or not args.password:
            parser.error("--email and --password must both be set")
    if args.browser:
        if not _is_url(args.source):
            parser.error("--browser requires an http(s) URL")
        browser_kwargs = dict(
            page_limit=args.page_limit,
            depth_limit=args.depth_limit,
        )
        if args.email and args.password:
            browser_kwargs["email"] = args.email
            browser_kwargs["password"] = args.password
        findings = crawl_browser(args.source, **browser_kwargs)
    else:
        findings = crawl(args.source, depth_limit=args.depth_limit)
    json.dump(findings, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
