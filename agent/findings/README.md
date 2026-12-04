# Findings

The runner saves every confirmed report in `findings.json` and the verdict for each candidate in `replay-results.json`. Replay plans select successful action step IDs from the trace and one observed symptom in the final step. The runner builds a standalone Python script using the same Playwright adapter. Each replay starts in a fresh browser context against the configured instance and shares its current database state.

Run an exported script with `python -I replays/<id>.py` from the run directory with Playwright and Chromium installed. Exit 42 confirms the recorded symptom, exit 0 indicates absence, and exit 2 indicates an inconclusive run. The gate treats other exits, crashes and timeouts as inconclusive. A human determines whether the symptom constitutes a valid defect.

Fields:

| Field | Meaning |
| --- | --- |
| id | Stable id inside the run |
| title | One line |
| severity | `critical`, `major`, `minor`, or `cosmetic` |
| category | Group such as access control or persistence |
| role | `admin`, `member`, or `guest` when the bug depends on one |
| account_email | Account the steps sign in as, if any |
| steps | Numbered actions that start from a fresh session, not from the middle of the agent run |
| expected | What should have happened |
| actual | What happened |
| evidence | Screenshot paths, console lines, network failures, and trace step ids |
| replay_script | Path of the script the gate runs |
| confidence | Number from 0 to 1 |
