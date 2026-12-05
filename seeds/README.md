# Defect seeds

Ground truth for the black-box trial. The agent under test must not be given this directory. `seeds/` is dockerignored.

`catalog.yaml` lists **12** entries under `seeds`. seed-01 through seed-10 and the seed-12 decoy are `status: deployed` on the v1 image tags. Catalog flags remain the source of truth for deploy status on those tags.

Live `web` and `api` currently use `plane-frontend:defects-target-a-v2` and `plane-backend:defects-target-a-v2` after the Wave 3 oracle swap. Worker, beat-worker, and migrator stay on `makeplane/plane-backend:v1.5.1`.

The Plane branch `defects/target-a-v2` is the v2 source. v2 extras (seed-11, seed-v2-01, Cycles→Sprints) stay `not_deployed` in the catalog because they have no oracles. The running v2 images include those patches. Cycles nav reads Sprints; that is not a bug.

## What is in v1

The Plane branch `defects/target-a` (from snapshot `7112bcca`) carries the v1 code defects: seed-01 through seed-10. seed-12 is a decoy. It is correct behavior already in v1.5.1, so it has no functional change. Do not count a report that a guest cannot create a work item. The guest defect is seed-09: the brief says the guest cannot save a title/state change, but they can. The live trial win is that bypass (`guest-detail-writes-persist` on `live_warm_7` and later warms), not a covered “Guest is denied a change” cell.

| Baseline | Should catch | Should miss |
| --- | --- | --- |
| Crawler | seed-01, seed-02, seed-03 | seed-06 through seed-10, which need a flow or a second role |
| Form fuzzer (axe on seed-04) | seed-04, seed-05 | seed-01, seed-08, seed-10 |
| Journey agent | seed-06, seed-07, seed-08, seed-09, seed-10 | seed-04 (no axe), seed-12 (not a bug) |

seed-02 and seed-05 are `fixed_in: v2`. The v2 source removes those two and keeps the other v1 defects. Live v2 oracles for those two exited 0. Catalog status stays `deployed` because the v1 image tags still have both bugs.

Demonstrated kept and replayed on v1: seed-01, 02, 03, 07, 09 (`hunt_v1` plus warm runs). Remaining unkept / unattempted: seed-04, 05, 06, 08, 10.

## Oracle check on the running defect images

Scripts were run once against http://localhost:8080 after the v1 image swap, then the clean database snapshot was restored.

| Script | Exit | Meaning |
| --- | --- | --- |
| seed_01 through seed_03, seed_05, seed_07 through seed_10 | 1 | The defect was present. |
| seed_04_unlabeled_name.py | 1 | Add Project opens the create dialog. The required name input has placeholder "Project name" and no explicit label, aria-label, or labelledby. |
| seed_06_double_submit.py | 1 | Two Save clicks in the create-work-item modal persisted two work items with the same title (two POST /issues/ while the browser context was still live). |
| seed_12_decoy_guest_create.py | 0 | A guest still cannot create a work item. |

### v2 check (`defects-target-a-v2`)

Scripts were run against http://localhost:8080 after swapping live `web`/`api` to `plane-frontend:defects-target-a-v2` / `plane-backend:defects-target-a-v2`. The clean snapshot was restored before the suite, after seed-06, and after the suite. This is oracles only; there is no v2 n=3 warm in this check. Full table: `eval/pack/notes/v2_oracle_notes.md`.

| Script | Exit | Meaning |
| --- | --- | --- |
| seed_02_console_error.py | 0 | Gone. No "Unable to read work item display properties" console error. |
| seed_05_negative_archive.py | 0 | Gone. PATCH archive_in=-1 returned 400. |
| seed_01, seed_03, seed_04, seed_06, seed_07, seed_08, seed_09, seed_10 | 1 | Still present on v2. seed-09 first login was a 401 burst (exit 2); retry after 90s exited 1 (`guest patch status 204`). |
| seed_12_decoy_guest_create.py | 0 | A guest still cannot create a work item. |
| seed-11, seed-v2-01 | n/a | No oracle. Catalog `release: v2`, status `not_deployed`. Live v2 images include those patches. |
| Cycles → Sprints | n/a | Live English `sidebar.cycles` is Sprints. Not a bug. |

## What the v2 source adds

These are in `defects/target-a-v2`. Catalog status is `not_deployed` (no oracles). Live web/api are currently the v2 image tags, so the patches are in the running containers.

- **seed-11** (`release: v2`, `status: not_deployed`). The success toast in `apps/web/components/issues/create-issue-toast-action-items.tsx` points the View action at `/{workspace}/settings` instead of the new work item.
- **seed-v2-01** (`v2_extra`, `release: v2`, `status: not_deployed`). `ProjectInvitationsViewset.create` in `apps/api/plane/app/views/project/invite.py` allows `ROLE.GUEST`, so a project guest can create an invitation.
- **UI string** (`status: not_deployed`). The English project navigation label `sidebar.cycles` in `packages/i18n/src/locales/en/navigation.json` changed from `Cycles` to `Sprints`. The `/cycles` route is unchanged. Auth forms were not changed. `warm_v2` observed this label.

seed-12 is unchanged. A guest still cannot create a work item.

## Oracles

`oracles/` has one script per v1 seed, including the decoy. There is no oracle for seed-11 or seed-v2-01.

Exit `1` while the defect is present. Exit `0` when the behavior is correct. Exit `2` when an account, a tool, or a setup step is missing. The decoy script exits `1` only if a guest is allowed to create a work item. That would mean the correct denial had been removed.

The first table is the live v1 check on `plane-frontend:defects-target-a` / `plane-backend:defects-target-a`. The second table is the live v2 check. seed-04 judges explicit labeling (not Playwright's placeholder-derived accessible name). seed-06 fires two DOM clicks on Save and counts distinct persisted IDs before the Playwright context closes.

Accounts come from the environment, not from this repo. Do not commit them.

- `PLANE_BASE_URL` (default `http://localhost:8080`)
- `PLANE_WORKSPACE`
- `PLANE_EMAIL` and `PLANE_PASSWORD` for an admin who can create projects
- `PLANE_GUEST_EMAIL` and `PLANE_GUEST_PASSWORD` for a user who is already in that workspace and is not a workspace admin
- `PLANE_PROJECT_ID` for seed-02 and seed-06
- `PLANE_PROJECT_IDENTIFIER` and `PLANE_ISSUE_SEQUENCE` for seed-07

seed-04 and seed-06 need Playwright (`playwright` Python package and Chromium). The HTTP scripts use the standard library.

## Building and swapping images

Do not do this as part of seeding. Live containers are currently on v2 `defects-target-a-v2` after the Wave 3 oracle swap. v1 tags remain `defects-target-a`. Catalog `not_deployed` flags for v2 extras remain the source of truth (no oracles). Leave the stack on v2 for a later warm; do not swap back here.

Patches are only in the web app and the API. There is no migration. `archive_in` lost a Python validator, not a database constraint. Leave proxy, space, admin, live, Postgres, Redis, RabbitMQ, and MinIO alone. Leave `worker`, `beat-worker`, and `migrator` on `makeplane/plane-backend:v1.5.1`. They do not serve these bugs.

From a checkout of `defects/target-a` in the Plane repo:

```bash
docker build -f apps/web/Dockerfile.web -t plane-frontend:defects-target-a .
docker build -f apps/api/Dockerfile.api -t plane-backend:defects-target-a apps/api
```

The web build context is the repo root. The API build context is `apps/api`. That matches `docker-compose.yml` in the Plane repo. v2 uses the same Dockerfiles from `defects/target-a-v2` with tags `plane-frontend:defects-target-a-v2` and `plane-backend:defects-target-a-v2`.

The self-host stack in `~/plane-selfhost/plane-app` runs `makeplane/plane-frontend` as `web` and `makeplane/plane-backend` as `api`. A swap overrides only those two service images, then recreates those two containers without rebuilding the rest:

```bash
# from ~/plane-selfhost/plane-app, after the tags above exist
# do not change the committed compose file; override the two images
docker compose up -d --no-deps --force-recreate web api
```

Point `web.image` and `api.image` at the v1 or v2 tags for that command only. Recreating `web` restores Caddy 300 events/min; raise it to 5000 (`target/README.md`). Restore `target-a-clean.dump` after a swap. Do not point `worker`, `beat-worker`, or `migrator` at the defect backend tag. Do not print or commit `plane.env`.
