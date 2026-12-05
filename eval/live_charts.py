"""Live Plane charts: journey coverage vs cost, and kept findings over repeats.

Does not plot seeded recall or matched/10. Writes eval/live_*.png only.
Fixture files eval/recall_vs_cost.png and eval/learning_curve.png are left alone.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from eval.harness import (
    _Canvas,
    _color_for,
    _have_matplotlib,
    _map,
    _span,
    _write_png,
)
from eval.metrics import journey_coverage

EVAL_DIR = Path(__file__).resolve().parent
PACK_DIR = EVAL_DIR / "pack"
WARM_COMPLETE_1 = Path("/Users/aniketshirodkar/web-testing-agent/runs/warm_complete_1")

COVERAGE_PNG = "live_coverage_vs_cost.png"
LEARNING_PNG = "live_learning_curve.png"

DEFINED_JOURNEYS = (
    "Sign in",
    "Create a project",
    "Create and update a work item",
    "Comment",
    "Add a work item to a cycle",
    "Guest is denied a change",
)

SERIES_LABELS = {
    "warm_memory": "warm-with-memory",
    "cold_rediscovery": "cold rediscovery",
}

# Scored runs from eval/live_results.md and matching pack/*/run.json.
# Failed warm_r2/warm_r3 and unscored live_warm_1–4 are omitted.
# series/order mark the known warm-with-memory sequence and cold rediscovery.
SCORED_RUNS = (
    {"run_id": "live_warm_7", "config": "warm", "cost": 1.72746405, "journeys_completed": 4, "kept": 2, "series": "warm_memory", "order": 1},
    {"run_id": "warm_complete_3", "config": "warm", "cost": 1.02825805, "journeys_completed": 4, "kept": 1, "series": "warm_memory", "order": 3},
    {"run_id": "live_warm_5", "config": "warm", "cost": 1.71355625, "journeys_completed": 4, "kept": 0},
    {"run_id": "live_warm_6", "config": "warm", "cost": 0.5342011, "journeys_completed": 1, "kept": 0},
    {"run_id": "warm_r1", "config": "warm", "cost": 2.21705175, "journeys_completed": 4, "kept": 0},
    {"run_id": "cold_r1", "config": "cold", "cost": 1.5762185, "journeys_completed": 3, "kept": 1, "series": "cold_rediscovery", "order": 1},
    {"run_id": "cold_r2", "config": "cold", "cost": 1.6498806, "journeys_completed": 1, "kept": 1, "series": "cold_rediscovery", "order": 2},
    {"run_id": "cold_r3", "config": "cold", "cost": 1.5703523, "journeys_completed": 3, "kept": 2, "series": "cold_rediscovery", "order": 3},
    {"run_id": "naive_r1", "config": "naive", "cost": 0.0303126, "journeys_completed": 0, "kept": 0},
    {"run_id": "naive_r2", "config": "naive", "cost": 0.00784265, "journeys_completed": 0, "kept": 0},
    {"run_id": "naive_r3", "config": "naive", "cost": 0.03281635, "journeys_completed": 0, "kept": 0},
    {"run_id": "scripted_r1", "config": "scripted", "cost": 0.0, "journeys_completed": 0, "kept": 9},
    {"run_id": "scripted_r2", "config": "scripted", "cost": 0.0, "journeys_completed": 0, "kept": 9},
    {"run_id": "scripted_r3", "config": "scripted", "cost": 0.0, "journeys_completed": 0, "kept": 9},
)

# Read from runs/warm_complete_1 when that tree is present; otherwise these values.
WARM_COMPLETE_1_FALLBACK = {
    "run_id": "warm_complete_1",
    "config": "warm",
    "cost": 2.10465725,
    "journeys_completed": 3,
    "kept": 1,
    "series": "warm_memory",
    "order": 2,
}


def _count(value, default=0):
    if value is None:
        return default
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return int(value)
    return len(list(value))


def coverage_of(run):
    """Journey coverage against the six product journeys, not an empty naive list."""
    completed = run.get("journeys_completed", run.get("journeys", 0))
    defined = run.get("journeys_defined", DEFINED_JOURNEYS)
    if isinstance(completed, (int, float)) and not isinstance(completed, bool):
        n_defined = _count(defined, len(DEFINED_JOURNEYS))
        if n_defined == 0:
            n_defined = len(DEFINED_JOURNEYS)
        return float(completed) / n_defined
    if isinstance(defined, (int, float)) and not isinstance(defined, bool):
        n_defined = int(defined) or len(DEFINED_JOURNEYS)
        return len(set(completed or ())) / n_defined
    if not defined:
        defined = DEFINED_JOURNEYS
    return journey_coverage(completed or [], defined)


def _normalize(run):
    coverage = run["coverage"] if "coverage" in run else coverage_of(run)
    order = run.get("order")
    if order is not None:
        order = int(order)
    return {
        "run_id": run.get("run_id", run.get("id", "")),
        "config": run["config"],
        "cost": float(run["cost"]),
        "coverage": coverage,
        "kept": _count(run.get("kept", run.get("kept_findings", 0))),
        "series": run.get("series"),
        "order": order,
    }


def _overlay_pack(spec):
    run = dict(spec)
    folder = PACK_DIR / spec["run_id"]
    meta_path = folder / "run.json"
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if "cost" in meta:
            run["cost"] = meta["cost"]
        if "journeys_completed" in meta:
            run["journeys_completed"] = meta["journeys_completed"]
        run["journeys_defined"] = list(DEFINED_JOURNEYS)
    findings = folder / "findings.json"
    issues = folder / "issues.json"
    if findings.is_file():
        run["kept"] = len(json.loads(findings.read_text(encoding="utf-8")))
    elif issues.is_file():
        run["kept"] = len(json.loads(issues.read_text(encoding="utf-8")))
    return run


def _warm_complete_1():
    run = dict(WARM_COMPLETE_1_FALLBACK)
    meta_path = WARM_COMPLETE_1 / "run.json"
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        run["cost"] = meta["cost"]
        run["journeys_completed"] = meta.get("journeys_completed", run["journeys_completed"])
        run["journeys_defined"] = list(DEFINED_JOURNEYS)
    findings = WARM_COMPLETE_1 / "findings.json"
    if findings.is_file():
        run["kept"] = len(json.loads(findings.read_text(encoding="utf-8")))
    return run


def default_runs():
    """Scored live Plane runs, plus warm_complete_1 when its numbers are known."""
    rows = [_normalize(_overlay_pack(spec)) for spec in SCORED_RUNS]
    rows.append(_normalize(_warm_complete_1()))
    return rows


def load_runs(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        runs = data.get("runs")
        if not isinstance(runs, list):
            raise ValueError("stub JSON needs a runs list")
    elif isinstance(data, list):
        runs = data
    else:
        raise ValueError("stub JSON must be a list or object with runs")
    return [_normalize(run) for run in runs]


def learning_series(rows):
    """Group rows that have a series key, sorted by order."""
    groups = []
    index = {}
    for row in rows:
        name = row.get("series")
        if not name:
            continue
        bucket = index.get(name)
        if bucket is None:
            bucket = {"series": name, "rows": []}
            index[name] = bucket
            groups.append(bucket)
        bucket["rows"].append(row)
    for bucket in groups:
        bucket["rows"].sort(key=lambda row: (row["order"] is None, row["order"] or 0, row["run_id"]))
        for position, row in enumerate(bucket["rows"], start=1):
            if row["order"] is None:
                row["order"] = position
    return groups


def _rgb(config, position=0):
    red, green, blue = _color_for(config, position)
    return (red / 255, green / 255, blue / 255)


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
        xs = [row["cost"] for row in subset if row["coverage"] is not None]
        ys = [row["coverage"] for row in subset if row["coverage"] is not None]
        if not xs:
            continue
        axis.scatter(
            xs,
            ys,
            label=config,
            s=58,
            color=_rgb(config, position),
            alpha=0.82,
            edgecolors="white",
            linewidths=0.6,
            zorder=3,
        )
    axis.set_xlabel("cost per run (USD)")
    axis.set_ylabel("journey coverage (completed / 6 defined)")
    axis.set_title("Journey coverage vs cost — live Plane runs (not the sample fixture)")
    axis.set_ylim(-0.05, 1.05)
    axis.grid(True, alpha=0.3, zorder=0)
    if configs:
        axis.legend()
    figure.tight_layout()
    figure.savefig(out_dir / COVERAGE_PNG, dpi=120)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(7.2, 4.6))
    groups = learning_series(rows)
    ymax = 0
    annotate = {
        "warm_memory": {"xytext": (-8, 9), "ha": "right", "va": "bottom"},
        "cold_rediscovery": {"xytext": (8, -11), "ha": "left", "va": "top"},
    }
    for position, bucket in enumerate(groups):
        xs = [row["order"] for row in bucket["rows"]]
        ys = [row["kept"] for row in bucket["rows"]]
        ymax = max([ymax, *ys], default=0)
        name = bucket["series"]
        color_key = "warm" if name == "warm_memory" else "cold" if name == "cold_rediscovery" else name
        marker = "o" if name == "warm_memory" else "s"
        axis.plot(
            xs,
            ys,
            marker=marker,
            markersize=9,
            label=SERIES_LABELS.get(name, name),
            color=_rgb(color_key, position),
        )
        style = annotate.get(name, {"xytext": (6, 6), "ha": "left", "va": "bottom"})
        for row in bucket["rows"]:
            axis.annotate(
                row["run_id"],
                (row["order"], row["kept"]),
                textcoords="offset points",
                fontsize=8,
                **style,
            )
    axis.set_xlabel("run order in series")
    axis.set_ylabel("kept findings count")
    axis.set_title("Kept findings across repeats — live Plane runs (not the sample fixture)")
    axis.set_ylim(-0.35, max(2.6, ymax + 0.85))
    orders = sorted({row["order"] for bucket in groups for row in bucket["rows"]} or [1, 2, 3])
    axis.set_xticks(orders)
    axis.set_xlim(min(orders) - 0.35, max(orders) + 0.45)
    axis.yaxis.set_major_locator(plt.MaxNLocator(integer=True))
    axis.grid(True, alpha=0.3)
    if groups:
        axis.legend(loc="upper right")
    figure.tight_layout()
    figure.savefig(out_dir / LEARNING_PNG, dpi=120)
    plt.close(figure)


# 5x7 glyphs, bit 0x10 is the left pixel. Enough ASCII for titles, ticks, legend.
_FONT = {
    " ": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
    "-": (0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00),
    "(": (0x04, 0x08, 0x10, 0x10, 0x10, 0x08, 0x04),
    ")": (0x08, 0x04, 0x02, 0x02, 0x02, 0x04, 0x08),
    "/": (0x02, 0x02, 0x04, 0x04, 0x08, 0x08, 0x10),
    ".": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x04),
    ",": (0x00, 0x00, 0x00, 0x00, 0x00, 0x04, 0x08),
    ":": (0x00, 0x04, 0x00, 0x00, 0x04, 0x00, 0x00),
    "_": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x1F),
    "0": (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E),
    "1": (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "2": (0x0E, 0x11, 0x01, 0x06, 0x08, 0x10, 0x1F),
    "3": (0x1F, 0x01, 0x02, 0x06, 0x01, 0x11, 0x0E),
    "4": (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02),
    "5": (0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E),
    "6": (0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E),
    "7": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    "8": (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E),
    "9": (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C),
    "A": (0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "C": (0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E),
    "D": (0x1E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x1E),
    "J": (0x01, 0x01, 0x01, 0x01, 0x11, 0x11, 0x0E),
    "K": (0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11),
    "N": (0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11),
    "P": (0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10),
    "S": (0x0E, 0x11, 0x10, 0x0E, 0x01, 0x11, 0x0E),
    "U": (0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "a": (0x00, 0x00, 0x0E, 0x01, 0x0F, 0x11, 0x0F),
    "c": (0x00, 0x00, 0x0E, 0x11, 0x10, 0x11, 0x0E),
    "d": (0x01, 0x01, 0x0F, 0x11, 0x11, 0x11, 0x0F),
    "e": (0x00, 0x00, 0x0E, 0x11, 0x1F, 0x10, 0x0E),
    "f": (0x06, 0x08, 0x1C, 0x08, 0x08, 0x08, 0x08),
    "g": (0x00, 0x00, 0x0F, 0x11, 0x0F, 0x01, 0x0E),
    "h": (0x10, 0x10, 0x16, 0x19, 0x11, 0x11, 0x11),
    "i": (0x04, 0x00, 0x0C, 0x04, 0x04, 0x04, 0x0E),
    "j": (0x02, 0x00, 0x06, 0x02, 0x02, 0x12, 0x0C),
    "k": (0x10, 0x10, 0x12, 0x14, 0x18, 0x14, 0x12),
    "l": (0x0C, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "m": (0x00, 0x00, 0x1A, 0x15, 0x15, 0x15, 0x15),
    "n": (0x00, 0x00, 0x16, 0x19, 0x11, 0x11, 0x11),
    "o": (0x00, 0x00, 0x0E, 0x11, 0x11, 0x11, 0x0E),
    "p": (0x00, 0x00, 0x1E, 0x11, 0x1E, 0x10, 0x10),
    "r": (0x00, 0x00, 0x16, 0x19, 0x10, 0x10, 0x10),
    "s": (0x00, 0x00, 0x0F, 0x10, 0x0E, 0x01, 0x1E),
    "t": (0x08, 0x08, 0x1C, 0x08, 0x08, 0x08, 0x06),
    "u": (0x00, 0x00, 0x11, 0x11, 0x11, 0x13, 0x0D),
    "v": (0x00, 0x00, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "w": (0x00, 0x00, 0x11, 0x11, 0x15, 0x15, 0x0A),
    "x": (0x00, 0x00, 0x11, 0x0A, 0x04, 0x0A, 0x11),
    "y": (0x00, 0x00, 0x11, 0x11, 0x0F, 0x01, 0x0E),
}


def _draw_char(canvas, x, y, ch, color, scale=1, rotate=False):
    rows = _FONT.get(ch, _FONT.get(ch.upper(), _FONT[" "]))
    if not rotate:
        for gy, bits in enumerate(rows):
            for gx in range(5):
                if bits & (0x10 >> gx):
                    canvas.rect(x + gx * scale, y + gy * scale, scale, scale, color)
        return 6 * scale
    for gy, bits in enumerate(rows):
        for gx in range(5):
            if bits & (0x10 >> gx):
                canvas.rect(x + gy * scale, y + (4 - gx) * scale, scale, scale, color)
    return 6 * scale


def _draw_text(canvas, x, y, text, color, scale=1):
    text = text.replace("—", "-").replace("–", "-")
    cursor = x
    for ch in text:
        cursor += _draw_char(canvas, cursor, y, ch, color, scale=scale)
    return cursor - x


def _text_width(text, scale=1):
    return 6 * scale * len(text.replace("—", "-").replace("–", "-"))


def _draw_text_vertical(canvas, x, y_center, text, color, scale=1):
    text = text.replace("—", "-").replace("–", "-")
    height = 6 * scale * len(text)
    y = y_center - height // 2
    for ch in text:
        _draw_char(canvas, x, y, ch, color, scale=scale, rotate=True)
        y += 6 * scale


def _ticks(lo, hi, count=4):
    if hi <= lo:
        return [lo]
    step = (hi - lo) / count
    return [lo + step * i for i in range(count + 1)]


def _fmt(value):
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text


def _plot_frame(canvas, left, right, top, bottom, title, xlabel, ylabel):
    axis = (40, 40, 40)
    ink = (20, 20, 20)
    canvas.line(left, top, left, bottom, axis)
    canvas.line(left, bottom, right, bottom, axis)
    _draw_text(canvas, max(8, (canvas.width - _text_width(title)) // 2), 10, title, ink)
    _draw_text(canvas, left + (right - left - _text_width(xlabel)) // 2, bottom + 22, xlabel, ink)
    _draw_text_vertical(canvas, 6, (top + bottom) // 2, ylabel, ink)


def _write_stdlib_charts(out_dir, rows):
    width, height = 860, 520
    left, right, top, bottom = 78, 700, 44, 430
    ink = (20, 20, 20)
    grid = (226, 226, 226)

    canvas = _Canvas(width, height)
    _plot_frame(
        canvas,
        left,
        right,
        top,
        bottom,
        "Journey coverage vs cost - live Plane runs (not the sample fixture)",
        "cost per run (USD)",
        "journey coverage (completed / 6 defined)",
    )
    plotted = []
    configs = []
    for row in rows:
        if row["config"] not in configs:
            configs.append(row["config"])
        if row["coverage"] is None:
            continue
        plotted.append((float(row["cost"]), float(row["coverage"]), _color_for(row["config"], 0), row["config"]))
    xs = [item[0] for item in plotted]
    ys = [item[1] for item in plotted]
    x_lo, x_hi = _span(xs)
    y_lo, y_hi = -0.05, 1.05
    for tick in (0.0, 0.5, 1.0):
        y = _map(tick, y_lo, y_hi, bottom, top)
        canvas.line(left, y, right, y, grid)
        _draw_text(canvas, 40, y - 3, _fmt(tick), ink)
    for tick in _ticks(x_lo, x_hi):
        x = _map(tick, x_lo, x_hi, left, right)
        canvas.line(x, bottom, x, bottom + 4, ink)
        label = _fmt(tick)
        _draw_text(canvas, x - _text_width(label) // 2, bottom + 6, label, ink)
    for x_value, y_value, color, _config in plotted:
        x = _map(x_value, x_lo, x_hi, left, right)
        y = _map(y_value, y_lo, y_hi, bottom, top)
        canvas.rect(x - 4, y - 4, 8, 8, color)
    legend_y = 60
    for config in configs:
        color = _color_for(config, 0)
        canvas.rect(712, legend_y, 10, 10, color)
        _draw_text(canvas, 726, legend_y, config, ink)
        legend_y += 18
    _write_png(out_dir / COVERAGE_PNG, width, height, canvas.buf)

    canvas = _Canvas(width, height)
    _plot_frame(
        canvas,
        left,
        right,
        top,
        bottom,
        "Kept findings across repeats - live Plane runs (not the sample fixture)",
        "run order in series",
        "kept findings count",
    )
    groups = learning_series(rows)
    points = [(row["order"], row["kept"], bucket["series"]) for bucket in groups for row in bucket["rows"]]
    xs = [item[0] for item in points]
    ys = [item[1] for item in points]
    x_lo, x_hi = _span(xs or [1, 2, 3], 0.5, max(3.5, max(xs) + 0.5 if xs else 3.5))
    y_hi = max(2.5, (max(ys) + 0.75) if ys else 2.5)
    y_lo, y_hi = _span(ys or [0, 2], -0.25, y_hi)
    for tick in range(0, int(y_hi) + 1):
        if y_lo <= tick <= y_hi:
            y = _map(tick, y_lo, y_hi, bottom, top)
            canvas.line(left, y, right, y, grid)
            _draw_text(canvas, 48, y - 3, str(tick), ink)
    orders = sorted({item[0] for item in points} or [1, 2, 3])
    for tick in orders:
        x = _map(tick, x_lo, x_hi, left, right)
        canvas.line(x, bottom, x, bottom + 4, ink)
        _draw_text(canvas, x - 3, bottom + 6, str(tick), ink)
    legend_y = 60
    for position, bucket in enumerate(groups):
        name = bucket["series"]
        color_key = "warm" if name == "warm_memory" else "cold" if name == "cold_rediscovery" else name
        color = _color_for(color_key, position)
        pts = [(_map(row["order"], x_lo, x_hi, left, right), _map(row["kept"], y_lo, y_hi, bottom, top), row) for row in bucket["rows"]]
        for (x0, y0, _row0), (x1, y1, _row1) in zip(pts, pts[1:]):
            canvas.line(x0, y0, x1, y1, color)
        for x, y, row in pts:
            canvas.rect(x - 4, y - 4, 8, 8, color)
            _draw_text(canvas, x + 8, y - 10, row["run_id"], ink)
        canvas.rect(712, legend_y, 10, 10, color)
        _draw_text(canvas, 726, legend_y, SERIES_LABELS.get(name, name), ink)
        legend_y += 18
    _write_png(out_dir / LEARNING_PNG, width, height, canvas.buf)


def write_charts(out_dir, runs):
    """Write live_coverage_vs_cost.png and live_learning_curve.png. Never fixture names."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = [_normalize(run) for run in runs]
    if _have_matplotlib():
        _write_matplotlib_charts(out_dir, rows)
        backend = "matplotlib"
    else:
        _write_stdlib_charts(out_dir, rows)
        backend = "stdlib"
    return {
        "backend": backend,
        "rows": rows,
        "files": (out_dir / COVERAGE_PNG, out_dir / LEARNING_PNG),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Write live Plane coverage and kept-findings charts")
    parser.add_argument("runs", nargs="?", help="optional stub JSON of runs")
    parser.add_argument("--out", default=str(EVAL_DIR), help="directory for live_*.png")
    args = parser.parse_args(argv)
    rows = load_runs(args.runs) if args.runs else default_runs()
    result = write_charts(args.out, rows)
    coverage_path, learning_path = result["files"]
    print(f"wrote {coverage_path} and {learning_path} ({result['backend']}, {len(result['rows'])} runs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
