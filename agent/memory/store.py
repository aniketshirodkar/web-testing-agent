"""File-based memory for the web testing agent."""

from __future__ import annotations

import difflib
import re
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

_LAYERS = ("app", "policy")
_NOTE_NAME = re.compile(r"^[a-z0-9-]+\.md$")
_NOTE_LINE = re.compile(r"^- \[(?P<title>.*)\]\((?P<filename>[a-z0-9-]+\.md)\)$")
_DROP_LINE = re.compile(
    r"^dropped \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z [a-z0-9-]+\.md byte cap$"
)
# A source path token that ends in .tsx, not a longer name such as file.tsx.bak.
_TSX_PATH = re.compile(
    r"(?<![\w.-])"
    r"(?:[\w.@~+-]+[/\\])*"
    r"[\w.@~+-]+\.tsx"
    r"(?![\w.-])"
)


@dataclass(frozen=True)
class _Note:
    title: str
    filename: str
    content: str


def _read(path: Path) -> str:
    with path.open("r", encoding="utf-8", newline="\n") as handle:
        return handle.read()


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _directory_bytes(directory: Path) -> int:
    if not directory.is_dir():
        return 0
    return sum(path.stat().st_size for path in directory.rglob("*") if path.is_file())


def _slug(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    slug = slug[:80].strip("-")
    return slug or "note"


def _is_note_name(filename: str) -> bool:
    return filename != "index.md" and _NOTE_NAME.fullmatch(filename) is not None


def _unique_filename(existing: set[str], title: str) -> str:
    base = _slug(title)
    # INDEX.md is the manifest. On a case-insensitive disk, index.md is the same file.
    if base == "index":
        base = "index-note"
    taken = {name.lower() for name in existing}
    taken.add("index.md")
    candidate = f"{base}.md"
    number = 2
    while candidate.lower() in taken:
        candidate = f"{base}-{number}.md"
        number += 1
    return candidate


def _link_label(title: str) -> str:
    return title.replace("[", "(").replace("]", ")")


def _render_note(title: str, body: str) -> str:
    cleaned = body.strip("\n")
    if cleaned:
        return f"# {title}\n\n{cleaned}\n"
    return f"# {title}\n"


def _render_index(layer: str, drops: list[str], notes: list[_Note]) -> str:
    lines: list[str] = []
    if drops:
        lines.extend(drops)
        lines.append("")
    lines.append(f"# {layer}")
    lines.append("")
    for note in notes:
        lines.append(f"- [{_link_label(note.title)}]({note.filename})")
    lines.append("")
    return "\n".join(lines)


def _title_from_content(content: str, fallback: str) -> str:
    lines = content.splitlines()
    if lines and lines[0].startswith("# "):
        title = lines[0][2:].strip()
        if title:
            return title
    return fallback or "note"


def _parse_index(text: str) -> tuple[list[str], list[tuple[str, str]]]:
    drops: list[str] = []
    notes: list[tuple[str, str]] = []
    for line in text.splitlines():
        if _DROP_LINE.fullmatch(line):
            drops.append(line)
            continue
        match = _NOTE_LINE.fullmatch(line)
        if match and _is_note_name(match.group("filename")):
            notes.append((match.group("title"), match.group("filename")))
    return drops, notes


def _drop_line(filename: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"dropped {stamp} {filename} byte cap"


def _refusal_reason(title: str, body: str) -> str | None:
    # Exact substrings. Planted-bug ids must not be memorized.
    blob = f"{title}\n{body}"
    if "seed-" in blob:
        return "refusing note that contains 'seed-'"
    if "oracle" in blob:
        return "refusing note that contains 'oracle'"
    for line in blob.splitlines():
        if "querySelector" in line:
            return "refusing note that contains a querySelector locator"
        if line.strip().endswith(".tsx") or _TSX_PATH.search(line):
            return "refusing note that contains a source path ending in .tsx"
    return None


def _byte_size(layer: str, drops: list[str], notes: list[_Note]) -> int:
    total = len(_render_index(layer, drops, notes).encode("utf-8"))
    for note in notes:
        total += len(note.content.encode("utf-8"))
    return total


class MemoryStore:
    """Markdown memory split into an app layer and a policy layer.

    The app layer is one product. The policy layer is tactics that may move
    to another product. ``max_bytes`` caps each layer separately.
    """

    def __init__(self, root: Path, max_bytes: int = 32_768) -> None:
        if max_bytes < 1:
            raise ValueError("max_bytes must be positive")
        self.root = Path(root)
        self.max_bytes = max_bytes

    def load(self, mode: str, layer: str) -> str:
        """Return memory text. Cold is empty and does not read files."""
        if mode not in ("cold", "warm"):
            raise ValueError(f"mode must be 'cold' or 'warm', got {mode!r}")
        if layer not in ("app", "policy", "both"):
            raise ValueError(f"layer must be 'app', 'policy', or 'both', got {layer!r}")
        if mode == "cold":
            return ""
        names = _LAYERS if layer == "both" else (layer,)
        parts = [text for name in names if (text := self._render_layer(name))]
        if not parts:
            return ""
        return "\n".join(parts)

    def save_note(self, layer: str, title: str, body: str) -> Path:
        """Write one note into a layer, evicting the oldest notes if needed."""
        if layer not in _LAYERS:
            raise ValueError(f"layer must be 'app' or 'policy', got {layer!r}")
        if not isinstance(title, str) or not isinstance(body, str):
            raise ValueError("title and body must be strings")
        if title.strip() == "" or "\n" in title or "\r" in title:
            raise ValueError("title must be a single non-empty line")
        reason = _refusal_reason(title, body)
        if reason:
            raise ValueError(reason)
        clean_title = title.strip()
        drops, notes = self._load_notes(layer)
        filename = _unique_filename({note.filename for note in notes}, clean_title)
        new_note = _Note(
            title=clean_title,
            filename=filename,
            content=_render_note(clean_title, body),
        )
        kept_drops, kept_notes = self._fit(layer, drops, notes, new_note)
        self._apply(layer, kept_drops, kept_notes)
        return self.root / layer / filename

    def begin_run(self) -> None:
        """Copy the current layers to ``.before/`` for ``diff_since_start``."""
        before = self.root / ".before"
        if before.exists():
            shutil.rmtree(before)
        before.mkdir(parents=True)
        for layer in _LAYERS:
            source = self.root / layer
            if source.is_dir():
                shutil.copytree(source, before / layer)

    def diff_since_start(self) -> str:
        """Unified diff of the layers since ``begin_run``.

        Paths are relative and sorted, with no timestamps in the headers, so
        two snapshots of unchanged notes diff cleanly.
        """
        old = self._tree_files(self.root / ".before")
        new = self._tree_files(self.root)
        chunks: list[str] = []
        for rel in sorted(set(old) | set(new)):
            before = old.get(rel, "")
            after = new.get(rel, "")
            if before == after:
                continue
            chunks.append(
                "".join(
                    difflib.unified_diff(
                        before.splitlines(keepends=True),
                        after.splitlines(keepends=True),
                        fromfile=f"a/{rel}",
                        tofile=f"b/{rel}",
                    )
                )
            )
        return "".join(chunks)

    def snapshot(self, dest: Path) -> None:
        """Copy ``app/`` and ``policy/`` to ``dest``. ``.before`` is not included."""
        dest = Path(dest)
        dest.mkdir(parents=True, exist_ok=True)
        for layer in _LAYERS:
            source = self.root / layer
            target = dest / layer
            if target.exists():
                shutil.rmtree(target)
            if source.is_dir():
                shutil.copytree(source, target)

    def _render_layer(self, layer: str) -> str:
        directory = self.root / layer
        index_path = directory / "INDEX.md"
        if not index_path.is_file():
            return ""
        index_text = _read(index_path)
        _drops, listed = _parse_index(index_text)
        blocks = [index_text.rstrip("\n")]
        for _label, filename in listed:
            path = directory / filename
            if _is_note_name(filename) and path.is_file():
                blocks.append(_read(path).rstrip("\n"))
        return "\n\n".join(blocks) + "\n"

    def _load_notes(self, layer: str) -> tuple[list[str], list[_Note]]:
        directory = self.root / layer
        index_path = directory / "INDEX.md"
        if not index_path.is_file():
            return [], []
        drops, listed = _parse_index(_read(index_path))
        notes: list[_Note] = []
        for label, filename in listed:
            path = directory / filename
            if not path.is_file():
                continue
            content = _read(path)
            notes.append(
                _Note(
                    title=_title_from_content(content, label),
                    filename=filename,
                    content=content,
                )
            )
        return drops, notes

    def _fit(
        self,
        layer: str,
        old_drops: list[str],
        old_notes: list[_Note],
        new_note: _Note,
    ) -> tuple[list[str], list[_Note]]:
        # Oldest notes are first. Drop those before newer ones. Record each
        # drop. Trim the oldest log lines only when the cap cannot hold them.
        def fits(drops: list[str], notes: list[_Note]) -> bool:
            return _byte_size(layer, drops, notes) <= self.max_bytes

        for drop_count in range(len(old_notes) + 1):
            kept = old_notes[drop_count:] + [new_note]
            added = [_drop_line(note.filename) for note in old_notes[:drop_count]]
            trimmed_old = list(old_drops)
            while True:
                if fits(trimmed_old + added, kept):
                    return trimmed_old + added, kept
                if not trimmed_old:
                    break
                trimmed_old.pop(0)

        kept = [new_note]
        added = [_drop_line(note.filename) for note in old_notes]
        while added and not fits(added, kept):
            added.pop(0)
        if fits(added, kept):
            return added, kept
        raise ValueError(
            f"note does not fit in the {layer} layer cap of {self.max_bytes} bytes"
        )

    def _apply(self, layer: str, drops: list[str], notes: list[_Note]) -> None:
        # Stage outside the layer, then swap, so a save never leaves the layer over the cap.
        payload: dict[str, str] = {"INDEX.md": _render_index(layer, drops, notes)}
        for note in notes:
            payload[note.filename] = note.content
        directory = self.root / layer
        self.root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="memory-stage-") as tmp:
            staging = Path(tmp) / layer
            staging.mkdir()
            for name, text in payload.items():
                _write(staging / name, text)
            staged_bytes = _directory_bytes(staging)
            if staged_bytes > self.max_bytes:
                raise RuntimeError(
                    f"{layer} layer would be {staged_bytes} bytes, "
                    f"over the cap of {self.max_bytes}"
                )
            hold = self.root / ".replacing" / layer
            if hold.exists():
                shutil.rmtree(hold)
            hold.parent.mkdir(parents=True, exist_ok=True)
            if directory.exists():
                directory.rename(hold)
            try:
                shutil.copytree(staging, directory)
            except Exception:
                if directory.exists():
                    shutil.rmtree(directory)
                if hold.exists():
                    hold.rename(directory)
                raise
            if hold.exists():
                shutil.rmtree(hold)
            replacing = self.root / ".replacing"
            if replacing.exists() and not any(replacing.iterdir()):
                replacing.rmdir()

    def _tree_files(self, base: Path) -> dict[str, str]:
        files: dict[str, str] = {}
        if not base.is_dir():
            return files
        for layer in _LAYERS:
            directory = base / layer
            if not directory.is_dir():
                continue
            for path in directory.rglob("*"):
                if path.is_file():
                    files[path.relative_to(base).as_posix()] = _read(path)
        return files
