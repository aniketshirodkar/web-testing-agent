"""Collect comparable Plane runs. Human verdicts are a separate scoring input."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen

from agent.loop.coverage import covered_journeys
from agent.loop.model import MODEL_FOR_PURPOSE
from agent.loop.shape import BUDGET_CAP_USD, TIME_CAP_S
from agent.run import ROOT, BRIEF_PATH, JOURNEYS
from eval.metrics import same_origin_paths

URL = "http://localhost:8080"


def schedule():
    yield "bootstrap", "warm", 0
    for number in range(1, 4):
        for mode in ("warm", "cold", "naive", "scripted"):
            yield f"{mode}-{number}", mode, number


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def build_fingerprint(dump):
    def output(*args):
        return subprocess.check_output(args, cwd=ROOT, text=True).strip()
    containers = ("plane-app-web-1", "plane-app-api-1")
    sources = hashlib.sha256()
    for folder in ("agent", "baselines", "eval"):
        for path in sorted((ROOT / folder).rglob("*.py")):
            sources.update(str(path.relative_to(ROOT)).encode() + b"\0")
            sources.update(hashlib.sha256(path.read_bytes()).digest())
    for name in ("target/reset.sh", "requirements.txt", "Dockerfile", "baselines/naive/prompt.txt"):
        sources.update((ROOT / name).read_bytes())
    with dump.open("rb") as handle:
        snapshot = hashlib.file_digest(handle, "sha256").hexdigest()
    return {"images": dict(zip(containers, output("docker", "inspect", "-f", "{{.Image}}", *containers).splitlines())),
            "snapshot_sha256": snapshot, "source_sha256": sources.hexdigest(), "commit": output("git", "rev-parse", "HEAD"),
            "brief_sha256": hashlib.sha256(BRIEF_PATH.read_bytes()).hexdigest(),
            "models": MODEL_FOR_PURPOSE, "dollar_cap": BUDGET_CAP_USD, "seconds_cap": TIME_CAP_S}


def wait_for_app():
    deadline = time.monotonic() + 30
    while True:
        try:
            with urlopen(URL, timeout=3) as response:
                if response.status == 200:
                    return
        except OSError:
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("Plane did not become ready on localhost:8080")
        time.sleep(1)


def collect(directory, dump):
    from playwright.sync_api import sync_playwright
    if not os.environ.get("XAI_API_KEY") or not dump.is_file():
        raise ValueError("Live collection needs XAI_API_KEY and a readable clean Plane dump")
    if directory.exists():
        raise ValueError("Select a new output directory for this matrix")
    version = build_fingerprint(dump)
    wait_for_app()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        browser.close()
    directory.mkdir(parents=True)
    manifest = {"version": version, "runs": [], "status": "collecting"}
    write_json(directory / "matrix.json", manifest)
    brief = BRIEF_PATH.read_text()
    try:
        for run_id, mode, number in schedule():
            if build_fingerprint(dump) != version:
                raise RuntimeError("Runner, target images, snapshot or brief changed during the matrix")
            subprocess.run([str(ROOT / "target/reset.sh"), "restore"], cwd=ROOT, check=True,
                           env=dict(os.environ, DUMP=str(dump), DB_CONTAINER="plane-app-plane-db-1"))
            wait_for_app()
            dest = directory / run_id
            if mode == "scripted":
                command = [sys.executable, "-m", "eval.scripted_run", str(dest), URL]
            else:
                command = [sys.executable, "-m", "agent.run", "--mode", mode, "--live",
                           "--url", URL, "--out", str(dest), "--run-id", run_id,
                           "--memory-dir", str(directory / "warm-store")]
            start = time.monotonic()
            # The process cap includes browser startup and replay cleanup.
            with subprocess.Popen(command, cwd=ROOT, start_new_session=True) as child:
                try:
                    code = child.wait(timeout=TIME_CAP_S)
                except BaseException:
                    import signal
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    raise
                if code:
                    raise RuntimeError(f"{run_id} exited {code}")
            seconds = time.monotonic() - start
            metadata = json.loads((dest / "run.json").read_text())
            trace = [json.loads(s) for s in (dest / "trace.jsonl").read_text().splitlines()]
            metadata.update(config=mode, run=number, seconds=seconds, journeys_defined=list(JOURNEYS),
                            journeys_completed=covered_journeys(JOURNEYS, trace, URL, brief))
            write_json(dest / "run.json", metadata)
            if seconds > TIME_CAP_S:
                raise RuntimeError(f"{run_id} exceeded wall-clock cap; excluded from scoring")
            if run_id == "bootstrap" and not any((directory / "warm-store").glob("*/*.md")):
                raise RuntimeError("Bootstrap produced no retained notes")
            ids = [item["id"] for item in json.loads((dest / "findings.json").read_text())]
            write_json(dest / "triage.json", {"reviewed": False, "items": [
                {"finding_id": i, "verdict": None, "seed_id": None, "reproduced": None} for i in ids]})
            manifest["runs"].append(run_id)
            write_json(directory / "matrix.json", manifest)
    except BaseException:
        manifest["status"] = "partial"
        write_json(directory / "matrix.json", manifest)
        raise
    manifest["status"] = "awaiting_triage"
    write_json(directory / "matrix.json", manifest)


def assemble(directory, ground_truth):
    manifest = json.loads((directory / "matrix.json").read_text())
    expected = [run_id for run_id, _, _ in schedule()]
    if manifest["status"] != "awaiting_triage" or manifest["runs"] != expected:
        raise ValueError("Matrix is incomplete")
    seeds = json.loads(ground_truth.read_text())["confirmed_seed_ids"]
    if not isinstance(seeds, list) or not seeds or not all(isinstance(s, str) and s for s in seeds) or len(set(seeds)) != len(seeds):
        raise ValueError("Supply a version-specific list of unique confirmed seed IDs")
    runs = []
    for run_id in expected[1:]:
        dest = directory / run_id
        record = json.loads((dest / "run.json").read_text())
        ids = [f["id"] for f in json.loads((dest / "findings.json").read_text())]
        triage = json.loads((dest / "triage.json").read_text())
        items = triage["items"]
        if (triage["reviewed"] is not True or sorted(i["finding_id"] for i in items) != sorted(ids)
                or len(ids) != len(set(ids))):
            raise ValueError(f"{run_id} needs hand triage for every finding")
        hits, valid, replayed = set(), [], []
        for item in items:
            verdict, fid = item["verdict"], item["finding_id"]
            if verdict not in ("seeded", "unseeded", "duplicate", "false_positive"):
                raise ValueError(f"{run_id}/{fid}: missing verdict")
            if verdict == "seeded":
                seed = item["seed_id"]
                if seed not in seeds or seed in hits:
                    raise ValueError(f"{run_id}/{fid}: unconfirmed or duplicate seed")
                hits.add(seed)
            if verdict in ("seeded", "unseeded"):
                valid.append(fid)
            if item["reproduced"] is True:
                replayed.append(fid)
        record.update(finding_ids=ids, valid_finding_ids=valid, matched_seed_ids=sorted(hits))
        if all(type(item.get("reproduced")) is bool for item in items):
            record["replay_reproduced"] = replayed
        record["pages_visited"] = same_origin_paths(record.get("pages_visited") or [], URL)
        runs.append(record)
    observed_pages = sorted({path for row in runs for path in row.get("pages_visited") or []})
    return {"seed_ids": seeds, "pages_discovered": observed_pages, "runs": runs}
