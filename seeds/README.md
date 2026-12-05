# Defect seeds

Ground truth for the black-box trial. The agent under test must not be given this directory. `seeds/` is dockerignored.

`catalog.yaml` lists **12** entries under `seeds`. seed-01 through seed-10 and the seed-12 decoy are `status: deployed` on the default live images. Catalog flags remain the source of truth for deploy status.

v1 is the default running target: `web` and `api` use `plane-frontend:defects-target-a` and `plane-backend:defects-target-a`. Worker, beat-worker, and migrator stay on `makeplane/plane-backend:v1.5.1`.

The Plane branch `defects/target-a-v2` is the v2 source. v2 images exist and can be swapped. A pilot `warm_v2` used those images (Cycles nav reads Sprints). Catalog entries for v2 extras stay `not_deployed`. Default live stack is v1.

## What is in v1

The Plane branch `defects/target-a` (from snapshot `7112bcca`) carries the v1 code defects: seed-01 through seed-10. seed-12 is a decoy. It is correct behavior already in v1.5.1, so it has no functional change. Do not count a report that a guest cannot create a work item. The guest defect is seed-09: the brief says the guest cannot save a title/state change, but they can. The live trial win is that bypass (`guest-detail-writes-persist` on `live_warm_7` and later warms), not a covered “Guest is denied a change” cell.

| Baseline | Should catch | Should miss |
| --- | --- | --- |
| Crawler | seed-01, seed-02, seed-03 | seed-06 through seed-10, which need a flow or a second role |
| Form fuzzer (axe on seed-04) | seed-04, seed-05 | seed-01, seed-08, seed-10 |
| Journey agent | seed-06, seed-07, seed-08, seed-09, seed-10 | seed-04 (no axe), seed-12 (not a bug) |

seed-02 and seed-05 are `fixed_in: v2`. The v2 source removes those two and keeps the other v1 defects. That fix is in the v2 images; the default live app is still v1 and still has both bugs.

Demonstrated kept and replayed on v1: seed-01, 02, 03, 07, 09 (`hunt_v1` plus warm runs). Remaining unkept / unattempted: seed-04, 05, 06, 08, 10.

## Oracle check on the running defect images

Scripts were run once against http://localhost:8080 after the v1 image swap, then the clean database snapshot was restored.

| Script | Exit | Meaning |
| --- | --- | --- |
| seed_01 through seed_03, seed_05, seed_07 through seed_10 | 1 | The defect was present. |
| seed_04_unlabeled_name.py | 2 | The create-project control was not found. The patch is in the image. The oracle did not prove it. |
| seed_06_double_submit.py | 1 | Playwright raised `Event loop is closed` after the create call. The API stored one work item, not two, so this exit is not a confirmed double-create. |
| seed_12_decoy_guest_create.py | 0 | A guest still cannot create a work item. |

## What the v2 source adds

These are in `defects/target-a-v2`. Catalog status is `not_deployed`. A pilot swapped v2 images for `warm_v2`; v1 remains the default live target.

- **seed-11** (`release: v2`, `status: not_deployed`). The success toast in `apps/web/components/issues/create-issue-toast-action-items.tsx` points the View action at `/{workspace}/settings` instead of the new work item.
- **seed-v2-01** (`v2_extra`, `release: v2`, `status: not_deployed`). `ProjectInvitationsViewset.create` in `apps/api/plane/app/views/project/invite.py` allows `ROLE.GUEST`, so a project guest can create an invitation.
- **UI string** (`status: not_deployed`). The English project navigation label `sidebar.cycles` in `packages/i18n/src/locales/en/navigation.json` changed from `Cycles` to `Sprints`. The `/cycles` route is unchanged. Auth forms were not changed. `warm_v2` observed this label.

seed-12 is unchanged. A guest still cannot create a work item.

## Oracles

`oracles/` has one script per v1 seed, including the decoy. There is no oracle for seed-11 or seed-v2-01.

Exit `1` while the defect is present. Exit `0` when the behavior is correct. Exit `2` when an account, a tool, or a setup step is missing. The decoy script exits `1` only if a guest is allowed to create a work item. That would mean the correct denial had been removed.

The table above records the original v1 check. The revised seed-04 oracle opens the project list and checks the browser-computed name. Seed-06 double-clicks the submit control and counts distinct persisted IDs while the request context is live. Both revised scripts exited 2 at Chromium startup in the restricted review workspace. Their defect status remains unconfirmed.

Accounts come from the environment, not from this repo. Do not commit them.

- `PLANE_BASE_URL` (default `http://localhost:8080`)
- `PLANE_WORKSPACE`
- `PLANE_EMAIL` and `PLANE_PASSWORD` for an admin who can create projects
- `PLANE_GUEST_EMAIL` and `PLANE_GUEST_PASSWORD` for a user who is already in that workspace and is not a workspace admin
- `PLANE_PROJECT_ID` for seed-02 and seed-06
- `PLANE_PROJECT_IDENTIFIER` and `PLANE_ISSUE_SEQUENCE` for seed-07

seed-04 and seed-06 need Playwright (`playwright` Python package and Chromium). The HTTP scripts use the standard library.

## Building and swapping images

Do not do this as part of seeding. Default live containers stay on v1 `defects-target-a`. v2 source is `defects/target-a-v2`; v2 images exist; a pilot `warm_v2` swapped them. Catalog `not_deployed` flags for v2 extras remain the source of truth.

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
