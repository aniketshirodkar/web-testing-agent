"""Execute a generated UI replay with a fresh working directory and environment."""

import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

# Only the explicit defect predicate in the generated replay returns this code.
REPRODUCED = 42


def replay_result(script_path, timeout=60):
    path = Path(script_path).resolve()
    if not path.is_file() or timeout <= 0:
        return "inconclusive"
    env = {key: os.environ[key] for key in (
        "SYSTEMROOT", "PLAYWRIGHT_BROWSERS_PATH", "LANG"
    ) if key in os.environ}
    if "PLAYWRIGHT_BROWSERS_PATH" not in env:
        cache = Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache")
        env["PLAYWRIGHT_BROWSERS_PATH"] = str(cache / "ms-playwright")
    with tempfile.TemporaryDirectory() as directory:
        env.update(HOME=directory, TMPDIR=directory, PATH=os.defpath)
        try:
            process = subprocess.Popen(
                [sys.executable, "-I", str(path)], cwd=directory, env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            try:
                status = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                return "inconclusive"
            finally:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
        except OSError:
            return "inconclusive"
    return {REPRODUCED: "reproduced", 0: "absent"}.get(status, "inconclusive")


def keep_if_replay_fails(script_path, timeout=60):
    return replay_result(script_path, timeout) == "reproduced"
