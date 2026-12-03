# Memory

The tester keeps two layers of plain Markdown so a person can read the files and git can diff them. `app/` is facts about one product: routes, which role opened what, journeys that worked, and expected non-bugs. Load that layer only for that product. `policy/` is testing tactics that may move to a second app, such as how to test id changes, double submit, refresh, dedupe, and severity. Do not put a product's routes in `policy/`.

`MemoryStore` in `store.py` takes a store root and a per-layer byte cap (`max_bytes`, default 32768). `load(mode, layer)` with mode `cold` returns an empty string and does not read files. Mode `warm` returns the `app` layer, the `policy` layer, or `both`. `save_note(layer, title, body)` writes one Markdown file named with a slug and lists it in that layer's `INDEX.md`.

The cap is the UTF-8 size of the files in that layer. A save that would exceed it drops the oldest notes in that layer until the layer fits, and records each drop as a one-line log at the top of `INDEX.md`. The log is inside the cap; older log lines are trimmed only when that is what keeps the layer under the cap. A note that cannot fit on its own is refused. Notes that contain the strings `seed-` or `oracle` are refused so planted-bug ids cannot be memorized. A line that contains `querySelector`, or a path ending in `.tsx`, is refused.

`begin_run` copies the current layers to `.before/` inside the store root. That directory is scratch for `diff_since_start`, which prints a unified diff of what changed during the run, and it is gitignored. Run artifacts copy `snapshot(dest)` out of the store (for example under `runs/`). A snapshot is the `app/` and `policy/` tree only, so a diff of two snapshots shows what a later run already knew that an earlier run did not.

Pass a store root other than this package directory. This directory is code. Notes live in the root you pass.
