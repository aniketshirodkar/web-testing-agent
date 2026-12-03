"""No-model crawler over a folder of saved HTML or a base URL.

Fixture pages stand in for a browser with comments:

  <!-- console-error: MESSAGE -->
  <!-- failed-request: URL STATUS -->
  <!-- status: 404 -->

Same-origin links only. depth_limit counts the start page as depth 0.
Folder mode does not use a browser or the network. URL mode fetches
HTML with urllib unless a fetcher is injected. Tests use the folder.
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


def _failed_severity(status: str) -> str:
    try:
        code = int(status)
    except ValueError:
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
    for form in page.forms:
        names = [field["name"] for field in form["fields"]]
        payloads = [{name: value for name in names} for value in FUZZ_VALUES]
        field_list = ", ".join(names) if names else "(no named fields)"
        findings.append(_finding(
            title=f"Form fuzz record on {label}",
            severity="cosmetic",
            category="form_fuzz",
            expected="The form is submitted with well-formed values",
            actual="Fixture mode does not submit; it records junk values that would be submitted",
            evidence={
                "page": label,
                "method": form["method"],
                "action": form["action"],
                "fields": names,
                "payloads": payloads,
            },
            replay_hint=(
                f"Open {label} and submit the junk payloads for {field_list}"
            ),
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


def _same_origin_links(page_url: str, hrefs):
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


def main(argv=None):
    parser = argparse.ArgumentParser(description="Crawl saved HTML or a base URL and print findings")
    parser.add_argument("source", help="Fixture directory, HTML file, or base URL")
    parser.add_argument("--depth-limit", type=int, default=5)
    args = parser.parse_args(argv)
    findings = crawl(args.source, depth_limit=args.depth_limit)
    json.dump(findings, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
