---
name: resolve-conflicts
description: Cheap, token-saving procedure for resolving git merge or rebase conflicts in BookForge (append-only lists, migration timestamps). Use whenever a rebase, merge or pull stops with conflicts, or a PR shows merge conflicts.
---

# Resolving merge conflicts

Keep conflict resolution cheap: never read whole files to resolve a conflict.

- List the conflicted files with `git diff --name-only --diff-filter=U` and look only at the conflicted hunks (`git diff <file>`).
- Generated files are never read or merged by hand. `frontend/src/api.gen.ts` is not committed, so it never conflicts; run `cd frontend && npm run gen:api` after the rebase if you need fresh types.
- Lock files (`backend/uv.lock`, `frontend/package-lock.json`): never merge by hand. Take the incoming side, i.e. `main`'s (rebase: `git checkout --ours <file>`; merge: `--theirs`), resolve `pyproject.toml`/`package.json` normally, then regenerate with `cd backend && uv lock` / `cd frontend && npm install`. Version numbers: keep `main`'s; PRs never change them. `CHANGELOG.md` merges by union (`.gitattributes`).
- Append-only lists (module-map rows, new i18n sections) keep both sides. In numbered lists, keep the incoming side's numbers and renumber this branch's entries after them.
- Migrations: timestamped files (`YYYYMMDDHHMM_<name>.py`) never clash. Only if both sides added a file with the same timestamp in `backend/app/migrations/<db>_db/` (tests fail with "duplicate migration timestamp") change this branch's timestamp; for a legacy `NNNN_` file from an old branch, rename it to a timestamped name. Never rename a file that is already on `main`.
- After resolving: run `scripts/check.ps1` (Windows) or `scripts/check.sh` before pushing.
- `rerere` is on (the SessionStart hook sets `git config rerere.enabled true`), so Git replays a conflict resolution it has already seen.
