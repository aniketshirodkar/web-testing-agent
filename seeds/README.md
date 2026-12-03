# Defect seeds

Ground truth for the black-box trial. The agent under test must not be given this directory.

`catalog.yaml` lists **12** entries under `seeds`. Every entry has `status: not_deployed`. Nothing in this step was loaded into the running app at http://localhost:8080. That stack is still the official v1.5.1 images.

## What is in v1

The Plane branch `defects/target-a` (from snapshot `7112bcca`) carries the v1 code defects: seed-01 through seed-10. seed-12 is a decoy. It is correct behavior already in v1.5.1, so it has no functional change. Do not count a report that a guest cannot create a work item. The guest defect is seed-09.

| Baseline | Should catch | Should miss |
| --- | --- | --- |
| Crawler | seed-01, seed-02, seed-03 | seed-06 through seed-10, which need a flow or a second role |
| Form fuzzer (axe on seed-04) | seed-04, seed-05 | seed-01, seed-08, seed-10 |
| Journey agent | seed-06, seed-07, seed-08, seed-09, seed-10 | seed-04 (no axe), seed-12 (not a bug) |

seed-02 and seed-05 are `fixed_in: v2`. A later v2 image would remove those two and keep the other v1 defects.

## Held for v2

These are not in `defects/target-a`:

- **seed-11** (`release: v2`). The underlying bug is the success toast in `apps/web/components/issues/create-issue-toast-action-items.tsx`. v2 points the View action at `/{workspace}/settings` instead of the new work item.
- **seed-v2-01** (`v2_extra`, `release: v2`). A guest can invite someone to the project. v2 would add the guest role to `ProjectInvitationsViewset.create` in `apps/api/plane/app/views/project/invite.py`.

## Oracles

`oracles/` has one script per v1 seed, including the decoy. There is no oracle for seed-11 or seed-v2-01.

Exit `1` while the defect is present. Exit `0` when the behavior is correct. Exit `2` when an account, a tool, or a setup step is missing. The decoy script exits `1` only if a guest is allowed to create a work item. That would mean the correct denial had been removed.

They are **unverified**. They were not run against localhost:8080, because several of them create or change projects, work items, and comments. The check that was run is `python3 -m py_compile` on the oracle files and on the patched API modules.

Accounts come from the environment, not from this repo. Do not commit them.

- `PLANE_BASE_URL` (default `http://localhost:8080`)
- `PLANE_WORKSPACE`
- `PLANE_EMAIL` and `PLANE_PASSWORD` for an admin who can create projects
- `PLANE_GUEST_EMAIL` and `PLANE_GUEST_PASSWORD` for a user who is already in that workspace and is not a workspace admin
- `PLANE_PROJECT_ID` for seed-02 and seed-06
- `PLANE_PROJECT_IDENTIFIER` and `PLANE_ISSUE_SEQUENCE` for seed-07

seed-04 and seed-06 need Playwright (`playwright` Python package and Chromium). The HTTP scripts use the standard library.

## Building images later

Do not do this as part of seeding. The running containers stay on the official images until a later step swaps them.

Patches are only in the web app and the API. There is no migration. `archive_in` lost a Python validator, not a database constraint. Leave proxy, space, admin, live, Postgres, Redis, RabbitMQ, and MinIO alone. Leave `worker`, `beat-worker`, and `migrator` on `makeplane/plane-backend:v1.5.1`. They do not serve these bugs.

From a checkout of `defects/target-a` in the Plane repo:

```bash
docker build -f apps/web/Dockerfile.web -t plane-frontend:defects-target-a .
docker build -f apps/api/Dockerfile.api -t plane-backend:defects-target-a apps/api
```

The web build context is the repo root. The API build context is `apps/api`. That matches `docker-compose.yml` in the Plane repo.

The self-host stack in `~/plane-selfhost/plane-app` runs `makeplane/plane-frontend` as `web` and `makeplane/plane-backend` as `api`. A later swap overrides only those two service images, then recreates those two containers without rebuilding the rest:

```bash
# from ~/plane-selfhost/plane-app, after the tags above exist
# do not change the committed compose file; override the two images
docker compose up -d --no-deps --force-recreate web api
```

Point `web.image` at `plane-frontend:defects-target-a` and `api.image` at `plane-backend:defects-target-a` for that command only. Do not point `worker`, `beat-worker`, or `migrator` at the new backend tag. Do not print or commit `plane.env`.
