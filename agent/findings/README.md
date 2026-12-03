# Findings

A finding is a single defect written so someone else can replay it from a fresh session. The loop may propose findings during review. A finding is kept only after its replay script exits non-zero on a restored app.

`keep_if_replay_fails(script_path)` runs that script and returns true only when the exit code is non-zero. Exit 0 means the bug did not reproduce, so the finding is dropped. The gate does not start Plane. Tests pass a tiny local script.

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

The QA summary can list proposed findings before the gate runs. Treat those as unconfirmed until `keep_if_replay_fails` returns true.
