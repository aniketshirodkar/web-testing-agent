"""Score a JSON run file with the eval harness.

``--runs`` and ``--out`` only score. ``--execute`` does not start the live
matrix and does not open a socket. Live runs wait until the entrypoint lands.
"""

from __future__ import annotations

import argparse
import os

_LIVE_MESSAGE = "Live execution is not run from this command until the entrypoint lands."


def _api_key_present():
    return bool(os.environ.get("XAI_API_KEY", "").strip())


def _execute():
    """Check the key and refuse live execution. No socket is opened."""
    print(_LIVE_MESSAGE)
    if not _api_key_present():
        return 2
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Score recorded runs. This command does not execute live runs."
    )
    parser.add_argument("--runs", help="JSON file of runs to score")
    parser.add_argument("--out", help="Directory for the harness table and charts")
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Live matrix execution is not available from this command",
    )
    args = parser.parse_args(argv)
    if args.execute:
        return _execute()
    if not args.runs or not args.out:
        parser.error("scoring requires --runs and --out")
    from eval.harness import evaluate

    result = evaluate(args.runs, args.out)
    print(f"wrote {len(result['rows'])} runs to {args.out} ({result['charts']} charts)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
