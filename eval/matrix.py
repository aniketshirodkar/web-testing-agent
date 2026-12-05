"""Collect a live matrix or score hand-triaged runs."""

from __future__ import annotations

import argparse

from pathlib import Path
import subprocess

def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__
    )
    parser.add_argument("--runs", help="JSON file of runs to score")
    parser.add_argument("--out", help="Directory for the harness table and charts")
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Collect a clean Plane v1 matrix on the localhost trial stack",
    )
    parser.add_argument("--reset-from", type=Path,
                        help="Restore this dump over the local trial database before every run")
    parser.add_argument("--collected", type=Path, help="Completed matrix with hand-reviewed triage files")
    parser.add_argument("--ground-truth", type=Path, help="JSON containing confirmed_seed_ids for this build")
    args = parser.parse_args(argv)
    if args.execute:
        if not args.out or not args.reset_from:
            print("NOT_RUN: supply --out and --reset-from to restore the disposable Plane database")
            return 2
        from eval.live import collect
        try:
            collect(Path(args.out).resolve(), args.reset_from.resolve())
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
            print(f"Matrix did not finish: {exc}")
            return 2
        print("Collection complete. Review each scored run's triage.json before scoring.")
        return 0
    if args.collected:
        if not args.out or not args.ground_truth:
            parser.error("--collected needs --out and --ground-truth")
        from eval.live import assemble, write_json
        records = assemble(args.collected, args.ground_truth)
        Path(args.out).mkdir(parents=True, exist_ok=True)
        args.runs = Path(args.out) / "scored-input.json"
        write_json(args.runs, records)
    if not args.runs or not args.out:
        parser.error("scoring requires --runs and --out")
    from eval.harness import evaluate

    result = evaluate(args.runs, args.out)
    print(f"wrote {len(result['rows'])} runs to {args.out} ({result['charts']} charts)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
