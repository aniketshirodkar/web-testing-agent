"""Score a JSON file of web-testing runs and write the eval table and charts.

Input is a list of runs, or an object with a "runs" list and optional shared
defaults: seed_ids, journeys_defined, pages_discovered.

Each run needs config, cost, seconds, finding_ids, valid_finding_ids,
matched_seed_ids, and replay_failures. Journeys are journeys_completed and
journeys_defined, or a journeys object with completed and defined. Pages are
pages_visited and pages_discovered, or a pages object with visited and
discovered. If a live trace has URLs but no discovered set, discovered is
the unique same-origin paths that run actually recorded (a coverage limit,
not a sitemap). A run number may be given as "run"; otherwise it is assigned
within the config.

Writes results.md, recall_vs_cost.csv (config, run, recall, cost), and
learning_curve.csv (run_index, recall, cost). Its index is the 1-based
position of the run in the file. Plots PNGs with matplotlib when it
imports. If matplotlib is missing, writes the same charts with a small
stdlib PNG encoder. CSVs are always written.
"""

from __future__ import annotations

import argparse
import csv
import json
import struct
import zlib
from pathlib import Path

from eval.metrics import (
    accepted_valid_count,
    cost_per_valid,
    journey_coverage,
    mean_and_range,
    page_coverage,
    precision,
    replay_rate,
    same_origin_paths,
    seeded_recall,
)

EVAL_DIR = Path(__file__).resolve().parent
DEFAULT_RUNS = EVAL_DIR / "fixtures" / "sample_runs.json"

_METRIC_KEYS = (
    "recall",
    "precision",
    "replay_rate",
    "journey_coverage",
    "page_coverage",
    "cost",
    "seconds",
    "cost_per_valid",
)

_COLUMN_LABELS = (
    ("recall", "recall"),
    ("precision", "precision"),
    ("replay_rate", "replay rate"),
    ("journey_coverage", "journey coverage"),
    ("page_coverage", "page coverage"),
    ("cost", "cost USD"),
    ("seconds", "seconds"),
    ("cost_per_valid", "cost per valid"),
)

_COLORS = {
    "warm": (31, 119, 180),
    "cold": (255, 127, 14),
    "naive": (214, 39, 40),
    "scripted": (44, 160, 44),
    "warm_v2": (148, 103, 189),
    "warm_learn": (23, 190, 207),
    "warm_after_probes": (23, 190, 207),
}
_COLOR_CYCLE = (
    (31, 119, 180),
    (255, 127, 14),
    (214, 39, 40),
    (44, 160, 44),
    (148, 103, 189),
    (140, 86, 75),
)


def format_range(stats):
    """Format mean and range as 'mean (min–max)', or n/a when undefined."""
    if stats["mean"] is None:
        return "n/a"
    return f"{stats['mean']:.3f} ({stats['min']:.3f}–{stats['max']:.3f})"


def load_run_file(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, list):
        return {}, data
    if isinstance(data, dict):
        runs = data.get("runs")
        if not isinstance(runs, list):
            raise ValueError("run file needs a runs list")
        defaults = {key: value for key, value in data.items() if key != "runs"}
        return defaults, runs
    raise ValueError("run file must be a JSON list or object")


def _nested(run, key):
    value = run.get(key) or {}
    if not isinstance(value, dict):
        raise TypeError(f"{key} must be an object when present")
    return value


def _journeys(run, defaults):
    nested = _nested(run, "journeys")
    completed = nested.get("completed", run.get("journeys_completed", []))
    defined = nested.get(
        "defined",
        run.get("journeys_defined", defaults.get("journeys_defined", [])),
    )
    return completed, defined


def _pages(run, defaults):
    nested = _nested(run, "pages")
    visited = nested.get("visited", run.get("pages_visited", []))
    discovered = nested.get(
        "discovered",
        run.get("pages_discovered", defaults.get("pages_discovered", [])),
    )
    if not discovered:
        origin = run.get("origin", defaults.get("origin"))
        visited = same_origin_paths(visited or [], origin)
        discovered = list(visited)
    return visited, discovered


def _as_list(value):
    if isinstance(value, (str, bytes)) or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return None
    try:
        return list(value)
    except TypeError:
        return None


def _reproduced(run, finding_ids):
    """Finding ids whose replay reproduced the defect.

    ``replay_reproduced`` is that list or a count. Older records store
    ``replay_failures`` for the findings that did not reproduce. A count of
    failures is subtracted from the report length so those records keep the
    same rate.
    """
    if "replay_reproduced" in run:
        return run["replay_reproduced"]
    if run.get("replay_failures") is None:
        return None
    failures = run["replay_failures"]
    found = _as_list(finding_ids)
    missed = _as_list(failures)
    if found is None or missed is None:
        reported = finding_ids if isinstance(finding_ids, int) and not isinstance(finding_ids, bool) else (
            len(found) if found is not None else 0
        )
        failed = failures if isinstance(failures, int) and not isinstance(failures, bool) else (
            len(missed) if missed is not None else 0
        )
        return max(0, reported - failed)
    missed_ids = set(missed)
    return [item for item in found if item not in missed_ids]


def score_run(run, defaults=None, run_number=None):
    """Score one run record. Does not read the filesystem."""
    defaults = defaults or {}
    finding_ids = run.get("finding_ids", [])
    valid_ids = run.get("valid_finding_ids", run.get("valid_findings", []))
    completed, defined = _journeys(run, defaults)
    visited, discovered = _pages(run, defaults)
    valid_count = accepted_valid_count(valid_ids, finding_ids)
    number = run.get("run", run_number)
    return {
        "config": run["config"],
        "run": number,
        "cost": run["cost"],
        "seconds": run["seconds"],
        "recall": seeded_recall(run.get("matched_seed_ids", []), run.get("seed_ids", defaults.get("seed_ids", []))),
        "precision": precision(valid_ids, finding_ids),
        "replay_rate": replay_rate(_reproduced(run, finding_ids), finding_ids),
        "journey_coverage": journey_coverage(completed, defined),
        "page_coverage": page_coverage(visited, discovered),
        "cost_per_valid": cost_per_valid(run["cost"], valid_count),
        "valid_count": valid_count,
    }


def score_runs(defaults, runs):
    seen = {}
    rows = []
    for index, run in enumerate(runs, start=1):
        config = run["config"]
        seen[config] = seen.get(config, 0) + 1
        row = score_run(run, defaults, run_number=seen[config])
        row["run_index"] = index
        rows.append(row)
    return rows


def summarize(rows):
    groups = []
    index = {}
    for row in rows:
        bucket = index.get(row["config"])
        if bucket is None:
            bucket = {"config": row["config"], "rows": []}
            index[row["config"]] = bucket
            groups.append(bucket)
        bucket["rows"].append(row)
    summary = []
    for bucket in groups:
        item = {"config": bucket["config"], "runs": len(bucket["rows"])}
        for key in _METRIC_KEYS:
            present = [row[key] for row in bucket["rows"] if row[key] is not None]
            item[key] = mean_and_range(present)
        summary.append(item)
    return summary


def _csv_number(value):
    if value is None:
        return ""
    return f"{float(value):.6f}"


def write_recall_vs_cost_csv(path, rows):
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["config", "run", "recall", "cost"])
        for row in rows:
            writer.writerow([row["config"], row["run"], _csv_number(row["recall"]), _csv_number(row["cost"])])


def learning_runs(rows):
    """Only successive warm runs share the retained store."""
    warm = (row for row in rows if row["config"] == "warm")
    return [dict(row, run_index=index) for index, row in enumerate(warm, 1)]


def write_learning_curve_csv(path, rows):
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["run_index", "recall", "cost"])
        for row in learning_runs(rows):
            writer.writerow([row["run_index"], _csv_number(row["recall"]), _csv_number(row["cost"])])


def render_results(summary):
    lines = [
        "# Evaluation results",
        "",
        "Each cell is the mean across runs of that config, with the range in parentheses (min–max).",
        "Definitions are in METRICS.md. Seeded recall uses a root-cause match decided by a human.",
        "Precision includes real unseeded bugs the human accepts. A duplicate left in the report is not valid.",
        "",
        "| config | runs | " + " | ".join(label for _key, label in _COLUMN_LABELS) + " |",
        "| --- | --- | " + " | ".join("---" for _label in _COLUMN_LABELS) + " |",
    ]
    for item in summary:
        config = str(item["config"]).replace("|", "/")
        cells = [config, str(item["runs"])]
        cells.extend(format_range(item[key]) for key, _label in _COLUMN_LABELS)
        lines.append("| " + " | ".join(cells) + " |")
    lines.extend([
        "",
        "## Charts",
        "",
        "- `recall_vs_cost.csv` — config, run, recall, cost",
        "- `learning_curve.csv` — run_index, recall, cost",
        "- `recall_vs_cost.png`",
        "- `learning_curve.png`",
        "",
    ])
    return "\n".join(lines)


def _have_matplotlib():
    try:
        import matplotlib  # noqa: F401
    except ImportError:
        return False
    return True


def _color_for(config, position):
    if config in _COLORS:
        return _COLORS[config]
    return _COLOR_CYCLE[position % len(_COLOR_CYCLE)]


def _finite_pairs(rows, x_key, y_key):
    pairs = []
    for row in rows:
        x_value = row[x_key]
        y_value = row[y_key]
        if x_value is None or y_value is None:
            continue
        pairs.append((float(x_value), float(y_value)))
    return pairs


def _write_matplotlib_charts(out_dir, rows):
    import matplotlib
    try:
        matplotlib.use("Agg", force=True)
    except TypeError:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    configs = []
    for row in rows:
        if row["config"] not in configs:
            configs.append(row["config"])

    figure, axis = plt.subplots(figsize=(7.2, 4.6))
    for position, config in enumerate(configs):
        subset = [row for row in rows if row["config"] == config]
        pairs = _finite_pairs(subset, "cost", "recall")
        if not pairs:
            continue
        xs, ys = zip(*pairs)
        red, green, blue = _color_for(config, position)
        axis.scatter(xs, ys, label=config, s=46, color=(red / 255, green / 255, blue / 255))
    axis.set_xlabel("cost (USD)")
    axis.set_ylabel("seeded recall")
    axis.set_title("Seeded recall vs cost")
    axis.set_ylim(-0.05, 1.05)
    axis.grid(True, alpha=0.3)
    if configs:
        axis.legend()
    figure.tight_layout()
    figure.savefig(out_dir / "recall_vs_cost.png", dpi=120)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(7.2, 4.6))
    pairs = _finite_pairs(learning_runs(rows), "run_index", "recall")
    if pairs:
        xs, ys = zip(*pairs)
        axis.plot(xs, ys, marker="o", color="#1f77b4")
    axis.set_xlabel("run index")
    axis.set_ylabel("seeded recall")
    axis.set_title("Recall across warm agent runs")
    axis.set_ylim(-0.05, 1.05)
    axis.grid(True, alpha=0.3)
    figure.tight_layout()
    figure.savefig(out_dir / "learning_curve.png", dpi=120)
    plt.close(figure)


def _png_chunk(tag, data):
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def _write_png(path, width, height, rgb):
    stride = width * 3
    if len(rgb) != height * stride:
        raise ValueError("pixel buffer has the wrong size")
    rows = [b"\x00" + bytes(rgb[y * stride:(y + 1) * stride]) for y in range(height)]
    compressed = zlib.compress(b"".join(rows), 9)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", compressed) + _png_chunk(b"IEND", b"")
    Path(path).write_bytes(raw)


class _Canvas:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.buf = bytearray([255]) * (width * height * 3)

    def set(self, x, y, color):
        if x < 0 or y < 0 or x >= self.width or y >= self.height:
            return
        index = (y * self.width + x) * 3
        self.buf[index:index + 3] = bytes(color)

    def rect(self, x, y, w, h, color):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.set(xx, yy, color)

    def line(self, x0, y0, x1, y1, color):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.set(x0, y0, color)
            if x0 == x1 and y0 == y1:
                break
            twice = 2 * err
            if twice >= dy:
                err += dy
                x0 += sx
            if twice <= dx:
                err += dx
                y0 += sy


def _span(values, floor=None, ceiling=None):
    if floor is not None and ceiling is not None:
        return floor, ceiling
    if not values:
        return 0.0, 1.0
    lo = min(values)
    hi = max(values)
    if lo == hi:
        pad = 1.0 if lo == 0 else abs(lo) * 0.1
        return lo - pad, hi + pad
    pad = (hi - lo) * 0.08
    return lo - pad, hi + pad


def _map(value, lo, hi, start, end):
    if hi == lo:
        return (start + end) // 2
    ratio = (value - lo) / (hi - lo)
    return int(round(start + ratio * (end - start)))


def _draw_scatter(path, rows, x_key, y_key, y_floor=None, y_ceiling=None, connect=False):
    width, height = 640, 400
    left, right, top, bottom = 56, 604, 28, 360
    canvas = _Canvas(width, height)
    axis = (40, 40, 40)
    grid = (226, 226, 226)
    canvas.line(left, top, left, bottom, axis)
    canvas.line(left, bottom, right, bottom, axis)

    configs = []
    for row in rows:
        if row["config"] not in configs:
            configs.append(row["config"])
    plotted = []
    for position, config in enumerate(configs):
        color = _color_for(config, position)
        for row in rows:
            if row["config"] != config:
                continue
            if row[x_key] is None or row[y_key] is None:
                continue
            plotted.append((float(row[x_key]), float(row[y_key]), color))

    xs = [item[0] for item in plotted]
    ys = [item[1] for item in plotted]
    x_lo, x_hi = _span(xs)
    y_lo, y_hi = _span(ys, y_floor, y_ceiling)
    for tick in (0.0, 0.5, 1.0):
        if y_lo <= tick <= y_hi:
            y = _map(tick, y_lo, y_hi, bottom, top)
            canvas.line(left, y, right, y, grid)
    if connect:
        points = plotted
        for (x0, y0, _color0), (x1, y1, color1) in zip(points, points[1:]):
            canvas.line(
                _map(x0, x_lo, x_hi, left, right),
                _map(y0, y_lo, y_hi, bottom, top),
                _map(x1, x_lo, x_hi, left, right),
                _map(y1, y_lo, y_hi, bottom, top),
                color1,
            )
    for x_value, y_value, color in plotted:
        x = _map(x_value, x_lo, x_hi, left, right)
        y = _map(y_value, y_lo, y_hi, bottom, top)
        canvas.rect(x - 3, y - 3, 7, 7, color)
    _write_png(path, width, height, canvas.buf)


def _write_stdlib_charts(out_dir, rows):
    _draw_scatter(out_dir / "recall_vs_cost.png", rows, "cost", "recall", y_floor=-0.05, y_ceiling=1.05)
    _draw_scatter(
        out_dir / "learning_curve.png",
        learning_runs(rows),
        "run_index",
        "recall",
        y_floor=-0.05,
        y_ceiling=1.05,
        connect=True,
    )


def write_charts(out_dir, rows):
    """Write PNGs. Matplotlib when it imports; otherwise the stdlib encoder."""
    if _have_matplotlib():
        _write_matplotlib_charts(out_dir, rows)
        return "matplotlib"
    _write_stdlib_charts(out_dir, rows)
    return "stdlib"


def evaluate(runs_path, out_dir):
    """Read run records and write results.md, both CSVs, and the chart PNGs."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    defaults, runs = load_run_file(runs_path)
    rows = score_runs(defaults, runs)
    summary = summarize(rows)
    (out_dir / "results.md").write_text(render_results(summary), encoding="utf-8")
    write_recall_vs_cost_csv(out_dir / "recall_vs_cost.csv", rows)
    write_learning_curve_csv(out_dir / "learning_curve.csv", rows)
    charts = write_charts(out_dir, rows)
    return {"rows": rows, "summary": summary, "charts": charts}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Score web-testing runs into a table and charts")
    parser.add_argument("runs", nargs="?", default=str(DEFAULT_RUNS))
    parser.add_argument("--out", default=str(EVAL_DIR))
    args = parser.parse_args(argv)
    result = evaluate(args.runs, args.out)
    print(f"wrote {len(result['rows'])} runs to {args.out} ({result['charts']} charts)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
