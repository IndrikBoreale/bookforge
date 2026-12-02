# Work that needs several pull requests

Read this only when a task needs more than one PR. The announcement rule is in `CLAUDE.md`.

## 1. Plan first (docs-only PR)
- A planning session writes or updates `docs/features/<area>.md` with a "Slices" section (template below) and the milestone row in `docs/ROADMAP.md`. No code. This is slice 0, its own PR.
- Every later slice runs in a fresh session that reads only `CLAUDE.md`, the spec and the files it touches. It updates its row in the Slices table in the same PR.

## 2. Vertical slices
- Cut by sub-feature, not by layer: each slice carries its own migration, service, route, `api.gen.ts`, UI and i18n, and works on its own once merged.
- Mechanical preparation (rename, move, extraction) that later slices need is its own slice before them.

## 3. Slices section template

    ## Slices
    Merge strictly in this order. A slice starts from `main` only after its predecessor is merged.

    | # | Slice | Contains | Depends on | Branch | PR | Status |
    |---|---|---|---|---|---|---|
    | 0 | Spec | this file, ROADMAP row | – | claude/<area>-0-spec | PR #.. | merged |
    | 1 | <sub-feature A> | migration, service, route, UI | 0 | claude/<area>-1-<name> | | open |
    | 2 | <sub-feature B> | service, route, UI | 1 | claude/<area>-2-<name> | | planned |

    Status: planned → in progress → open → merged.

## 4. Branches and merge order
- Start slice N+1 only after slice N is merged, branching from the current `main`. Nothing can then be merged in the wrong order.
- Exception, only when the owner asks for slices in parallel: branch slice N+1 from slice N's branch and open its PR as a **draft** with base = slice N's branch. A draft cannot be merged, so the order is enforced. After slice N is merged: rebase onto `main`, set the base to `main`, regenerate `api.gen.ts`, run the "Code" commands, then mark it ready for review.
- Title `[n/m] <what changes>`; description: "Depends on PR #N, merge after it. Next: [n+1/m] <slice>".

## 5. Migrations (`backend/app/migrations/<db>_db/`)
- Naming rules: step 3 of "Adding a feature" in `CLAUDE.md`. New files are `YYYYMMDDHHMM_<name>.py` and are tracked by name in `schema_migrations`, so any number of open slices may add migrations to the same database.
- A step runs once per database even if a file with a newer timestamp was merged first, so slices may merge in any order as far as migrations are concerned.
- Do not run an unmerged migration against your real `data/` projects: it stays recorded as applied, and if the file changes before merging, the database never sees the final version. Use test data.

## 6. Generated API types
- Run `npm run gen:api` in every slice that changes backend models or routes, and again after each rebase.
- Never hand-merge a conflict in `api.gen.ts`: take either side, then regenerate.
