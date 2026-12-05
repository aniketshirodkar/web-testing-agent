"""Create a credential-redacted, local evidence archive for one run."""

import argparse
import ast
import json
import os
from pathlib import Path
import tempfile
import zipfile

from agent.credentials import passwords, redact
from agent.findings.replay import render_script
from agent.run import BRIEF_PATH, ROOT

FILES = {"trace.jsonl", "summary.md", "findings.json", "replay-results.json",
         "memory.diff", "run.json", "triage.json"}


def export_run(source, destination, brief, reviewed_shots=False):
    source, destination = Path(source), Path(destination)
    secrets = passwords(Path(brief).read_text())
    if not (source / "trace.jsonl").is_file() or not secrets:
        raise ValueError("A run trace and its populated account brief are required")
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    withheld = []
    with tempfile.NamedTemporaryFile(dir=destination.parent) as temp:
        with zipfile.ZipFile(temp.name, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(source.rglob("*")):
                if path.is_symlink() or not path.is_file():
                    continue
                rel = path.relative_to(source)
                if rel.parts[0] == "shots" and path.suffix == ".png":
                    if reviewed_shots:
                        archive.write(path, rel.as_posix())
                    else:
                        withheld.append(rel.as_posix())
                    continue
                if rel.parts[0] == "replays" and path.suffix == ".py":
                    module = ast.parse(path.read_text())
                    specs = [ast.literal_eval(node.value) for node in module.body if isinstance(node, ast.Assign)
                             and any(isinstance(target, ast.Name) and target.id == "SPEC" for target in node.targets)]
                    if len(specs) != 1:
                        raise ValueError(f"Unrecognized replay format in {rel}")
                    data = render_script(redact(specs[0], secrets))
                elif rel.as_posix() in FILES or (rel.parts[0] in ("memory", "memory-start") and path.suffix == ".md"):
                    raw = path.read_text()
                    if path.suffix == ".jsonl":
                        data = "".join(json.dumps(redact(json.loads(line), secrets)) + "\n"
                                       for line in raw.splitlines() if line.strip())
                    elif path.suffix == ".json":
                        data = json.dumps(redact(json.loads(raw), secrets), indent=2) + "\n"
                    else:
                        data = redact(raw, secrets)
                else:
                    continue
                if any(secret in data or secret in rel.as_posix() for secret in secrets.values()):
                    raise ValueError(f"Unresolved credential in {rel.name}")
                archive.writestr(rel.as_posix(), data)
            archive.write(ROOT / "viewer/index.html", "viewer.html")
            archive.writestr("export.json", json.dumps({"withheld_screenshots": withheld}, indent=2))
        # Link atomically, preserving any destination created by another process.
        os.link(temp.name, destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--brief", type=Path, default=BRIEF_PATH)
    parser.add_argument("--reviewed-shots", action="store_true",
                        help="Include PNGs after visually checking them for credentials")
    args = parser.parse_args()
    export_run(args.run, args.output, args.brief, args.reviewed_shots)
