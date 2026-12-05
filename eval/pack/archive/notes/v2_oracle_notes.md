# Target A v2 oracle check

Oracles only. No `python -m agent.run --live`. No v2 n=3 warms. The live stack was left on v2 for a later warm.

- Worktree: `/Users/aniketshirodkar/wta-full-pass/v2-oracles`
- Branch: `piece/v2-oracles`
- Compose: `/Users/aniketshirodkar/plane-selfhost/plane-app` (`docker-compose.override.yml` web/api only)
- Images now running:
  - `plane-app-web-1` → `plane-frontend:defects-target-a-v2` (`ae9f852e0f11`)
  - `plane-app-api-1` → `plane-backend:defects-target-a-v2` (`ca2ff143fb2d`)
  - `plane-app-worker-1` / `plane-app-beat-worker-1` → `makeplane/plane-backend:v1.5.1`
- Caddy: `events 5000` applied after web recreate
- HTTP: `http://localhost:8080` → 200; csrf token 200 after restore
- Twenty: `http://localhost:3000/healthz` 200 (untouched)
- Restore: `/Users/aniketshirodkar/web-testing-agent/target/reset.sh restore` before the suite, after seed-06, and after the suite

First `docker compose up -d --no-deps --force-recreate web api` interpolated empty `SECRET_KEY` (compose `${SECRET_KEY}` comes from `plane.env`). API crash-looped (`CommandError: SECRET_KEY env variable is required`) and `/auth/get-csrf-token/` returned 502. Recreated **api only** with `docker compose --env-file plane.env up -d --no-deps --force-recreate api`. Did not print `plane.env`. Did not `docker compose down`. Did not recreate Twenty.

## Exit codes

Convention: 0 = behavior correct (defect gone / decoy still denied), 1 = defect present, 2 = setup failed.

| Seed | Script | Exit | vs v2 expect | Evidence |
| --- | --- | --- | --- | --- |
| seed-01 | `seed_01_broken_nav.py` | 1 | still present | `broken Your work hrefs: ['/qa/profiles/…/', '/qa/profiles/…/']` |
| seed-02 | `seed_02_console_error.py` | 0 | gone | no console marker `Unable to read work item display properties` |
| seed-03 | `seed_03_pages_list.py` | 1 | still present | `pages list status 500` |
| seed-04 | `seed_04_unlabeled_name.py` | 1 | still present | Add Project; required name placeholder `Project name`; no label / aria-label |
| seed-05 | `seed_05_negative_archive.py` | 0 | gone | PATCH `archive_in=-1` → 400 (`MinValueValidator(0)` in live api image) |
| seed-06 | `seed_06_double_submit.py` | 1 | still present | two Save clicks → `observed_count=2` `posts=2`; restored DB after |
| seed-07 | `seed_07_refresh_comment.py` | 1 | still present | `comment count went from 1 to 2` |
| seed-08 | `seed_08_idor.py` | 1 | still present | `guest opened 6D1418D8-1` |
| seed-09 | `seed_09_guest_edit.py` | 1 | still present | first attempt exit 2 (login 401 burst); retry after 90s: `guest patch status 204` |
| seed-10 | `seed_10_cycle_count.py` | 1 | still present | `completed_issues 2 total_issues 1` |
| seed-12 | `seed_12_decoy_guest_create.py` | 0 | decoy | guest POST still denied |

## Gone vs still present vs new

Gone on live v2 (oracles 0): seed-02, seed-05.

Still present (oracles 1): seed-01, seed-03, seed-04, seed-06, seed-07, seed-08, seed-09, seed-10.

Decoy still correct (oracle 0): seed-12. Guest cannot create is not a bug.

New in v2 source / live v2 images, **no oracle** (catalog `status: not_deployed`, `release: v2`):

- **seed-11**: create-work-item toast View → `/{workspace}/settings`. Source on `defects/target-a-v2` (`create-issue-toast-action-items.tsx`). No live oracle; did not flip catalog status.
- **seed-v2-01**: live api `/code/plane/app/views/project/invite.py` `create` is `@allow_permission([ROLE.ADMIN, ROLE.GUEST])`. No live oracle; catalog stays `not_deployed`.
- **ui-string-v2**: live web bundle `sidebar.cycles` is `Sprints` (`/usr/share/caddy/html/assets/navigation-DsBKZya0.js`). `/cycles` route unchanged. Not a bug.

Catalog `deployed` flags for seed-02/05 stay on the v1 image tags. Notes record that the running app is v2 and those two oracles exited 0.

## Later

v2 warm n=3 is `warm_v2_n1`–`n3` in `eval/live_results.md`. After those runs the live stack was swapped back to v1 `defects-target-a`.
