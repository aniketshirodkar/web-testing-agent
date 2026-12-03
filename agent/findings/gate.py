"""Keep a finding only when its replay script fails on a restored app."""

import os
import shlex
import subprocess
import sys


def keep_if_replay_fails(script_path: str) -> bool:
    """Run script_path. Return True only when the process exits non-zero.

    Exit 0 means the script did not reproduce the bug, so the finding is
    not kept. A missing script raises FileNotFoundError. Tests pass a tiny
    local script; this does not start Plane.
    """
    path = os.path.abspath(os.fspath(script_path))
    if not os.path.isfile(path):
        raise FileNotFoundError(f"replay script not found: {path}")
    completed = subprocess.run(
        _command(path),
        cwd=os.path.dirname(path) or None,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    return completed.returncode != 0


def _command(path: str) -> list[str]:
    with open(path, "rb") as handle:
        first = handle.readline(256)
    if first.startswith(b"#!"):
        interpreter = first[2:].decode("utf-8", "replace").strip()
        if interpreter:
            return [*shlex.split(interpreter), path]
    if path.endswith(".py"):
        return [sys.executable, path]
    return ["/bin/bash", path]
