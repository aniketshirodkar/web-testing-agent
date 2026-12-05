# Scripted crawler triage (Plane @ http://localhost:8080)

Hand labels for `runs/scripted_r1`, `r2`, and `r3`. Findings are byte-identical across the three runs (`issues.json` sha256 prefix `0e5e8cb94822`).

## How the runs were made

- Target: Plane Target A (`plane-frontend:defects-target-a` / `plane-backend:defects-target-a`) at http://localhost:8080. Not v2.
- CLI: `/Users/aniketshirodkar/web-testing-agent/.venv/bin/python -m baselines.scripted.crawl --browser http://localhost:8080`
- `--browser` was used (Playwright / Chromium). That is the live path; default URL fetch is urllib.
- Defaults: `--page-limit 8`, `--depth-limit 5`.
- No output-path flag exists. Stdout JSON is `crawler.log`, copied to `issues.json`.
- `crawl.py` has no sign-in flag. No login helper was added. The crawler never authenticated.

Each run: `./target/reset.sh restore`, then HTTP 200 on `/`, then the crawler.

## Pages seen (logged out)

The crawler never reached `/qa/` or any workspace. Rendered pages:

1. `http://localhost:8080/` — public sign-in / landing (visited twice: start URL plus a later same-origin link that landed on `/` again)
2. `http://localhost:8080/sign-up/` — public sign-up

No other pages were rendered. Failed-request evidence is only `GET /api/users/me/` returning 401, which is the unauthenticated session probe.

## Issue counts

| Run | Findings | console_error | failed_request | other |
| --- | ---: | ---: | ---: | ---: |
| scripted_r1 | 9 | 6 | 3 | 0 |
| scripted_r2 | 9 | 6 | 3 | 0 |
| scripted_r3 | 9 | 6 | 3 | 0 |

Unique issue classes after de-dupe: **2**. Accepted product bugs from this crawl: **0**.

## Labels (same index in every `issues.json`)

Verdicts: `real` / `duplicate` / `not a bug` / `cannot tell`.

| # | Page | Category | Actual (short) | Verdict | Why |
| --- | --- | --- | --- | --- | --- |
| 1 | `/` | console_error | `401 (Unauthorized)` | not a bug | Browser console echo of the logged-out `GET /api/users/me/`. Expected, not a product defect. Same event as #3. |
| 2 | `/` | console_error | Minified React error #418 | cannot tell | Hydration mismatch (`react.dev/errors/418`). Real console noise on the public page, but this crawl never showed a broken sign-in form, and the message is minified. Could be a production SSR quirk. Not confirmed as a user-facing bug. |
| 3 | `/` | failed_request | `/api/users/me/` → 401 | not a bug | Unauthenticated session check. 401 here is correct. |
| 4 | `/sign-up/` | console_error | `401 (Unauthorized)` | not a bug | Same session probe on another public page. Duplicate of the #1/#3 pattern. |
| 5 | `/sign-up/` | console_error | Minified React error #418 | duplicate | Same #418 as #2, different public URL. |
| 6 | `/sign-up/` | failed_request | `/api/users/me/` → 401 | not a bug | Same expected 401 as #3. |
| 7 | `/` (second visit) | console_error | `401 (Unauthorized)` | duplicate | Repeat of #1 after the crawler re-opened `/`. |
| 8 | `/` (second visit) | console_error | Minified React error #418 | duplicate | Repeat of #2. |
| 9 | `/` (second visit) | failed_request | `/api/users/me/` → 401 | duplicate | Repeat of #3. |

## Summary

- The scripted baseline with `--browser` and no login stays on the public auth pages. It cannot exercise workspace journeys, so it cannot find the seeded in-app defects.
- All 401 findings are expected logged-out API checks, not product bugs. The crawler over-reports them as major console errors plus minor failed requests.
- React #418 is the only non-401 signal. I am not calling it a real product bug from this evidence.
- r1, r2, and r3 did not diverge.

# Logged-in scripted crawls (scored n=3)

Hand labels for `eval/pack/scripted_logged_in_r1`–`r3`. These are the scored scripted cells. Member signed in and reached `/qa/`. Same target URL as the agent.

r1 and r2 `issues.json` are byte-identical (sha1 `14e1e01d4d5d30ffa8671b7435221cd5c3688330`). r3 differs only by a `base-ui-_r_7d_` vs `_r_7e_` hidden-input widget id.

No `run.json` and no seconds sidecar. Wall-clock is n/a (mtimes not used).

## Issue counts

| Run | Findings | console_error | accessibility | valid |
| --- | ---: | ---: | ---: | ---: |
| scripted_logged_in_r1 | 13 | 8 | 5 | 1 |
| scripted_logged_in_r2 | 13 | 8 | 5 | 1 |
| scripted_logged_in_r3 | 13 | 8 | 5 | 1 |

## Labels (same index in every `issues.json`)

| # | Page | Category | Actual (short) | Verdict | Why |
| --- | --- | --- | --- | --- | --- |
| 1 | `/qa/` | accessibility | unlabeled `base-ui-*-hidden-input` | not a bug | Library hidden widget, not a user-facing product bug. |
| 2 | `/qa/notifications/` | console_error | Minified React error #418 | not a bug | Same hydration noise as the logged-out crawls. Not accepted as a product bug. |
| 3 | `/qa/drafts/` | console_error | React #418 | duplicate | Same #418 as #2. |
| 4 | `/qa/profiles/…` | console_error | React #418 | duplicate | Same #418 as #2. |
| 5 | `/qa/stickies/` | console_error | React #418 | duplicate | Same #418 as #2. |
| 6 | `/qa/stickies/` | accessibility | unlabeled hidden input | duplicate | Same pattern as #1. |
| 7 | `/qa/projects/` | console_error | React #418 | duplicate | Same #418 as #2. |
| 8 | `/qa/projects/` | accessibility | unlabeled hidden input | duplicate | Same pattern as #1. |
| 9 | `/qa/projects/…/issues/` | console_error | `Unable to read work item display properties` / `JSON.parse` | real / seed-02 | Same console symptom as hunt_v1 F5 and cold_r1. One valid/seeded hit per run. |
| 10 | `/qa/projects/…/issues/` | console_error | React #418 | duplicate | Same #418 as #2. |
| 11 | `/qa/projects/…/issues/` | accessibility | unlabeled hidden input | duplicate | Same pattern as #1. |
| 12 | `/qa/workspace-views/all-issues/` | console_error | React #418 | duplicate | Same #418 as #2. |
| 13 | `/qa/workspace-views/all-issues/` | accessibility | unlabeled hidden input | duplicate | Same pattern as #1. |

## Summary

- Seed-02 counts. React #418 and unlabeled hidden inputs do not. No new true positives.
- Recall 1/10 per run (only seed-02). Precision 1/13. Duplicates of the same console error across r1–r3 are one seed match per run, not extra seeds.
- Logged-out `scripted_r1`–`r3` (9× 401s) stay extra evidence.
