---
name: resolve-conflicts
description: Cheap, token-saving procedure for resolving git merge or rebase conflicts in BookForge (generated api.gen.ts, append-only lists, migration timestamps). Use whenever a rebase, merge or pull stops with conflicts, or a PR shows merge conflicts.
---

# Resolving merge conflicts

Keep conflict resolution cheap: never read whole files to resolve a conflict.

- List the conflicted files with `git diff --name-only --diff-filter=U` and look only at the conflicted hunks (`git diff <file>`).
- Generated files are never read or merged by hand. `frontend/src/api.gen.ts` is marked `merge=binary` in `.gitattributes`, so it has no conflict markers: resolve everything else first, then run `cd frontend && npm run gen:api` and `git add frontend/src/api.gen.ts`.
- Append-only lists (roadmap and module-map rows, new i18n sections) keep both sides. In numbered lists, keep the incoming side's numbers and renumber this branch's entries after them.
- Migrations: timestamped files (`YYYYMMDDHHMM_<name>.py`) never clash. Only if both sides added a file with the same timestamp in `backend/app/migrations/<db>_db/` (tests fail with "duplicate migration timestamp") change this branch's timestamp; for a legacy `NNNN_` file from an old branch, rename it to a timestamped name. Never rename a file that is already on `main`.
- After resolving: run the "Code" commands from the root `CLAUDE.md` for the affected side before pushing.
- Recommended once per clone: `git config rerere.enabled true`, so Git replays a conflict resolution it has already seen.
