"""Run the no-model crawler through each trial account and save its evidence."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

from agent.browser import BrowserSession
from agent.credentials import account_rows, passwords, redact
from agent.loop.coverage import covered_journeys
from agent.loop.shape import blank_model_call, trace_step, BUDGET_CAP_USD, TIME_CAP_S
from agent.loop.trace import TraceWriter
from agent.run import BRIEF_PATH, JOURNEYS, source_commit
from baselines.scripted.crawl import _crawl_rendered


def execute(dest, url):
    dest.mkdir(parents=True, exist_ok=False)
    for name in ("memory", "memory-start"):
        (dest / name).mkdir()
    writer = TraceWriter(str(dest / "trace.jsonl"))
    brief = BRIEF_PATH.read_text()
    secrets = passwords(brief)
    history, findings = [], []
    started = time.monotonic()
    session = BrowserSession(dest, base_url=url)
    session.screenshot_secrets = tuple(secrets.values())

    def log(action, intent, observation):
        row = trace_step(run_id=dest.name, step=len(history) + 1, ts=datetime.now(timezone.utc).isoformat(),
                         phase="explore", intent=intent, action=action, role=session.role,
                         observation=observation, model_call=blank_model_call("scripted"),
                         budget_remaining_usd=BUDGET_CAP_USD, outcome="ok", finding_ids=[])
        row = redact(row, secrets)
        history.append(row)
        writer.append(row)

    def record(page, kind, target, value, intent, status, errors, failed):
        obs = session.observe()
        obs.update(status=status, console_errors=list(dict.fromkeys(obs["console_errors"] + list(errors))))
        obs["failed_requests"].extend(dict(url=u, status=s) for u, s in failed)
        log(dict(type=kind, target=target, value=value), intent, obs)

    try:
        for label, email, _, password in account_rows(brief):
            role = label.lower().split()[-1]
            session.start(role)
            for kind, target, value in (("navigate", url, ""), ("type", "Email", email),
                                        ("click", "Continue", ""), ("type", "Password", password),
                                        ("click", "Go to workspace", "")):
                action = dict(type=kind, target=target, value=value)
                obs = session.do(action)
                log(action, "Sign in through the trial account", obs)
            page = session.page
            page.wait_for_url("**/qa/**", timeout=15000)
            for finding in _crawl_rendered(page, page.url, page_limit=8, depth_limit=5, record=record):
                finding.update(id=f"S-{len(findings)+1:03d}", role=role, account_email=email)
                findings.append(redact(finding, secrets))
    finally:
        session.stop()
    pages = sorted({row["observation"]["url"] for row in history if row["observation"]["url"]})
    covered = covered_journeys(JOURNEYS, history, url, brief)
    metadata = dict(run_id=dest.name, cost=0, seconds=time.monotonic() - started, pages_visited=pages,
                    journeys_defined=JOURNEYS, journeys_completed=covered, budget_usd=BUDGET_CAP_USD,
                    time_cap_s=TIME_CAP_S, stop_reason="completed", mode="scripted",
                    git_commit=source_commit())
    for name, data in (("findings", findings), ("run", metadata)):
        (dest / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")
    titles = [f"- {f['severity']}: {f['title']}" for f in findings[:5]]
    (dest / "summary.md").write_text("\n".join([
        "# Scripted QA summary", "", f"Visited {len(pages)} pages in {len(history)} steps. Model cost $0.",
        "Verified journeys: " + (", ".join(covered) or "none"),
        f"Reported {len(findings)} findings. Reproduction awaits independent review.", "", *titles]) + "\n")


if __name__ == "__main__":
    execute(Path(sys.argv[1]), sys.argv[2])
