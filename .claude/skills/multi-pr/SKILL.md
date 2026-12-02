---
name: multi-pr
description: How BookForge work that needs several pull requests is planned, sliced, branched and merged (slice table, [n/m] titles, draft PRs for parallel slices, migrations and api.gen.ts across slices). Use when a task needs more than one PR, when planning a milestone, or when working on one slice of a planned series.
---

# Work that needs several pull requests

## 1. Announce and plan first
- Before any code: list each slice (content, dependencies) and the required merge order in chat, and wait for the owner's approval.
- The plan goes into `docs/features/<area>.md` as a "Slices" section (template below) plus the milestone row in `docs/ROADMAP.md`. No code. This is slice 0, its own PR.
- Every later slice runs in a fresh session that reads only `CLAUDE.md`, the spec and the files it touches.

## 2. Vertical slices
- Cut by sub-feature, not by layer: each slice carries its own migration, service, route, `api.gen.ts`, UI and i18n, and works on its own once merged.
- Mechanical preparation (rename, move, extraction) that later slices need is its own slice before them.

## 3. Slices section template

    ## Slices
    Merge strictly in this order. A slice starts from `main` only after its predecessor is merged.

    | # | Slice | Contains | Depends on | Branch |
    |---|---|---|---|---|
    | 0 | Spec | this file, ROADMAP row | – | claude/<area>-0-spec |
    | 1 | <sub-feature A> | migration, service, route, UI | 0 | claude/<area>-1-<name> |
    | 2 | <sub-feature B> | service, route, UI | 1 | claude/<area>-2-<name> |

- The table has no PR or status column, so a slice never needs an extra "record PR #N" commit. Status comes from GitHub: `gh pr list --state all --search "head:claude/<area>-"`.
- `docs/ROADMAP.md` changes only when the milestone starts and when it is done, not per slice.

## 4. Branches and merge order
- Start slice N+1 only after slice N is merged, branching from the current `main`. Nothing can then be merged in the wrong order.
- Exception, only when the owner asks for slices in parallel: branch slice N+1 from slice N's branch and open its PR as a **draft** with base = slice N's branch. A draft cannot be merged, so the order is enforced. After slice N is merged: rebase onto `main`, set the base to `main`, regenerate `api.gen.ts`, run the "Code" commands, then mark it ready for review.
- Title `[n/m] <what changes>`; description: "Depends on PR #N, merge after it. Next: [n+1/m] <slice>".

## 5. Migrations (`backend/app/migrations/<db>_db/`)
- Naming rules: step 3 of the `new-feature` skill. New files are `YYYYMMDDHHMM_<name>.py` and are tracked by name in `schema_migrations`, so any number of open slices may add migrations to the same database.
- A step runs once per database even if a file with a newer timestamp was merged first, so slices may merge in any order as far as migrations are concerned.
- Do not run an unmerged migration against your real `data/` projects: it stays recorded as applied, and if the file changes before merging, the database never sees the final version. Use test data.

## 6. Generated API types
- Run `npm run gen:api` in every slice that changes backend models or routes, and again after each rebase.
- Never hand-merge a conflict in `api.gen.ts`: take either side, then regenerate (see the `resolve-conflicts` skill).
