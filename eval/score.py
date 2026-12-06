"""Score the clean Target A v1 runs and write the results table and charts.

Reads eval/pack/triage.json (the hand matching of kept findings to planted
seeds) and each run's run.json, findings.json, and replay-results.json.
Prints a per-configuration table and writes:

  eval/recall_vs_cost.png    seeded recall against cost per run
  eval/learning_curve.png    unique planted seeds found, cumulative, across
                             the learning chain cold_1 -> warm_1 -> warm_2 -> warm_3
  eval/pack/results.md       the same table, kept in the pack

Recall is matched seeds over the 10 deployed v1 seeds. A seed no run attempted
stays unmatched, so it counts against recall rather than being dropped.
Precision is seeded findings over kept findings. Replay rate is reproduced
verdicts over kept findings. Journey coverage is completed over the six
defined journeys.

Usage: python -m eval.score [--runs-dir runs] [--out eval]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from eval.harness import _color_for, _have_matplotlib
from eval.metrics import (
    cost_per_valid,
    journey_coverage,
    mean_and_range,
    page_coverage,
    precision,
    replay_rate,
    seeded_recall,
)

V1_SEEDS = tuple("seed-%02d" % index for index in range(1, 11))

# Reported set, in the order the batch ran them. The first four are the
# learning chain: warm runs continue the memory cold_1 wrote.
RUNS = (
    {"id": "clean_cold_1", "config": "cold", "chain": 1},
    {"id": "clean_warm_1", "config": "warm", "chain": 2},
    {"id": "clean_warm_2", "config": "warm", "chain": 3},
    {"id": "clean_warm_3", "config": "warm", "chain": 4},
    {"id": "clean_cold_2", "config": "cold"},
    {"id": "clean_cold_3", "config": "cold"},
    {"id": "clean_naive_1", "config": "naive"},
    {"id": "clean_naive_2", "config": "naive"},
    {"id": "clean_naive_3", "config": "naive"},
    {"id": "clean_scripted_1", "config": "scripted"},
    {"id": "clean_scripted_2", "config": "scripted"},
    {"id": "clean_scripted_3", "config": "scripted"},
)

CONFIGS = ("cold", "warm", "naive", "scripted")

METRICS = (
    ("recall", "recall"),
    ("precision", "precision"),
    ("replay_rate", "replay rate"),
    ("journey_coverage", "journey coverage"),
    ("page_coverage", "page coverage"),
    ("cost", "cost/run ($)"),
    ("cost_per_valid", "cost/valid ($)"),
    ("seconds", "seconds"),
)


def load_triage(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data.get("runs", {}), data.get("scripted_rules", [])


def _read(path):
    file = Path(path)
    if not file.is_file():
        return None
    return json.loads(file.read_text(encoding="utf-8"))


def score_run(runs_dir, spec, triage, rules):
    folder = Path(runs_dir) / spec["id"]
    meta = _read(folder / "run.json") or {}
    findings = _read(folder / "findings.json") or []
    replays = _read(folder / "replay-results.json") or []
    verdicts = {item["id"]: item["verdict"] for item in replays}
    reproduced = [item["id"] for item in findings if verdicts.get(item["id"]) == "reproduced"]

    matched = []
    assignment = triage.get(spec["id"])
    if assignment == "auto":
        for finding in findings:
            text = "%s %s" % (finding.get("title", ""), finding.get("actual", ""))
            for rule in rules:
                if rule["match"] in text and rule["seed"] not in matched:
                    matched.append(rule["seed"])
    elif isinstance(assignment, dict):
        for finding in findings:
            seed = assignment.get(finding["id"])
            if seed and seed not in matched:
                matched.append(seed)

    valid = [finding["id"] for finding in findings if _is_seeded(finding, assignment, rules)]
    defined = meta.get("journeys_defined") or []
    completed = meta.get("journeys_completed") or []
    cost = float(meta.get("cost") or 0.0)
    row = {
        "id": spec["id"],
        "config": spec["config"],
        "chain": spec.get("chain"),
        "cost": cost,
        "seconds": float(meta.get("seconds") or 0.0),
        "kept": len(findings),
        "matched": matched,
        "recall": seeded_recall(matched, V1_SEEDS),
        "precision": precision(valid, findings),
        "replay_rate": replay_rate(reproduced, findings),
        "journey_coverage": journey_coverage(completed, defined),
        "page_coverage": page_coverage(
            meta.get("pages_visited") or [],
            meta.get("pages_discovered") or [],
        ),
        "journeys_completed": list(completed),
    }
    row["cost_per_valid"] = cost_per_valid(cost, len(valid))
    return row


def _is_seeded(finding, assignment, rules):
    if assignment == "auto":
        text = "%s %s" % (finding.get("title", ""), finding.get("actual", ""))
        return any(rule["match"] in text for rule in rules)
    if isinstance(assignment, dict):
        return bool(assignment.get(finding["id"]))
    return False


def summarize(rows):
    """Mean and range of each metric, per configuration."""
    table = {}
    for config in CONFIGS:
        subset = [row for row in rows if row["config"] == config]
        stats = {}
        for key, _label in METRICS:
            values = [row[key] for row in subset if row.get(key) is not None]
            stats[key] = mean_and_range(values)
            stats[key]["n"] = len(values)
        table[config] = stats
    return table


def learning_chain(rows):
    """Cumulative unique seeds along cold_1 -> warm_3."""
    ordered = sorted((row for row in rows if row["chain"]), key=lambda row: row["chain"])
    seen = []
    points = []
    for row in ordered:
        for seed in row["matched"]:
            if seed not in seen:
                seen.append(seed)
        points.append({"id": row["id"], "order": row["chain"], "unique": len(seen), "cost": row["cost"]})
    return points


def render_table(table):
    header = ["metric"] + list(CONFIGS)
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for key, label in METRICS:
        cells = [label]
        for config in CONFIGS:
            stat = table[config][key]
            if stat["mean"] is None:
                cells.append("n/a")
            else:
                cells.append("%.2f (%.2f–%.2f)" % (stat["mean"], stat["min"], stat["max"]))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _rgb(config):
    red, green, blue = _color_for(config, 0)
    return (red / 255, green / 255, blue / 255)


def write_charts(out_dir, rows, chain):
    if not _have_matplotlib():
        raise SystemExit("matplotlib is required to draw the charts")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out_dir = Path(out_dir)
    figure, axis = plt.subplots(figsize=(7.2, 4.6))
    for config in CONFIGS:
        subset = [row for row in rows if row["config"] == config and row["recall"] is not None]
        axis.scatter(
            [row["cost"] for row in subset],
            [row["recall"] for row in subset],
            label=config,
            s=64,
            color=_rgb(config),
            alpha=0.85,
            edgecolors="white",
            linewidths=0.6,
            zorder=3,
        )
    axis.set_xlabel("cost per run (USD)")
    axis.set_ylabel("seeded recall (matched / 10 deployed v1 seeds)")
    axis.set_title("Seeded recall vs cost — clean Target A v1 runs")
    axis.set_ylim(-0.05, 1.05)
    axis.grid(True, alpha=0.3, zorder=0)
    axis.legend()
    figure.tight_layout()
    figure.savefig(out_dir / "recall_vs_cost.png", dpi=120)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(7.2, 4.6))
    axis.plot(
        [point["order"] for point in chain],
        [point["unique"] for point in chain],
        marker="o",
        markersize=9,
        color=_rgb("warm"),
    )
    for point in chain:
        axis.annotate(
            point["id"].replace("clean_", ""),
            (point["order"], point["unique"]),
            textcoords="offset points",
            xytext=(8, 6),
            fontsize=8,
        )
    axis.set_xlabel("run order (cold_1, then warm_1 to warm_3 on its memory)")
    axis.set_ylabel("unique planted seeds found, cumulative")
    axis.set_title("Learning curve — clean Target A v1 (of 10 deployed seeds)")
    axis.set_xticks([point["order"] for point in chain])
    axis.set_ylim(-0.3, len(V1_SEEDS) + 0.5)
    axis.yaxis.set_major_locator(plt.MaxNLocator(integer=True))
    axis.grid(True, alpha=0.3)
    figure.tight_layout()
    figure.savefig(out_dir / "learning_curve.png", dpi=120)
    plt.close(figure)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", default="runs")
    parser.add_argument("--triage", default="eval/pack/triage.json")
    parser.add_argument("--out", default="eval")
    args = parser.parse_args(argv)

    triage, rules = load_triage(args.triage)
    rows = [score_run(args.runs_dir, spec, triage, rules) for spec in RUNS]
    table = summarize(rows)
    chain = learning_chain(rows)

    print(render_table(table))
    print()
    for point in chain:
        print("chain %d %s -> %d unique" % (point["order"], point["id"], point["unique"]))

    write_charts(args.out, rows, chain)
    pack = Path("eval/pack")
    pack.mkdir(parents=True, exist_ok=True)
    (pack / "results.md").write_text(
        "# Clean Target A v1 results\n\nCommit c7a914b. Mean (min–max) over n=3 runs.\n\n"
        + render_table(table)
        + "\n\nRecall is matched planted seeds out of 10. Seeds 05, 08, and 10 were "
        "never matched. The learning chain (cold_1, then warm_1 to warm_3 on its "
        "memory) reached %d unique seeds.\n" % chain[-1]["unique"],
        encoding="utf-8",
    )
    (pack / "scores.json").write_text(json.dumps({"rows": rows, "chain": chain}, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
