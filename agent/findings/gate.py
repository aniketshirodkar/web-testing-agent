"""Execute a generated UI replay with a fresh working directory and environment."""

import os
import re
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

# Only the explicit defect predicate in the generated replay returns this code.
REPRODUCED = 42


def replay_diagnostic(script_path, timeout=60, credentials=None):
    path = Path(script_path).resolve()
    if not path.is_file() or timeout <= 0:
        return "inconclusive", "missing_script_or_deadline"
    env = {key: os.environ[key] for key in (
        "SYSTEMROOT", "PLAYWRIGHT_BROWSERS_PATH", "LANG"
    ) if key in os.environ}
    if "PLAYWRIGHT_BROWSERS_PATH" not in env:
        cache = Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache")
        env["PLAYWRIGHT_BROWSERS_PATH"] = str(cache / "ms-playwright")
    for key, value in (credentials or {}).items():
        if re.fullmatch(r"WTA_PASSWORD_[A-Z0-9_]+", key):
            env[key] = value
    with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryFile() as errors:
        env.update(HOME=directory, TMPDIR=directory, PATH=os.defpath)
        try:
            process = subprocess.Popen(
                [sys.executable, "-I", str(path)], cwd=directory, env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors,
                start_new_session=True,
            )
            try:
                status = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                return "inconclusive", "replay_timeout"
            finally:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
        except OSError as exc:
            return "inconclusive", type(exc).__name__
        errors.seek(0)
        diagnostic = re.search(rb"(?m)^WTA_INCONCLUSIVE ([a-z_0-9]+) ([A-Za-z]+)$", errors.read(8192))
        if diagnostic:
            return "inconclusive", " ".join(item.decode("ascii") for item in diagnostic.groups())
    return {REPRODUCED: "reproduced", 0: "absent"}.get(status, "inconclusive"), f"exit_{status}"


def replay_result(script_path, timeout=60):
    return replay_diagnostic(script_path, timeout)[0]


def keep_if_replay_fails(script_path, timeout=60):
    return replay_result(script_path, timeout) == "reproduced"
