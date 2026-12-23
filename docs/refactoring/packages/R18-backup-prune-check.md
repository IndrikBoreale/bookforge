# R18: Reproduce the loss of a safety backup

- **Model:** Sonnet, medium. Reason: one clear question.
- **Branch:** `claude/refactor-r18-backup-prune-check` (local only) · **PRs:** none
- **Depends on:** R00

## Goal and reason
Suspicion from reading the code: before a restore, a deletion or an adoption, `create_backup(..., prune=False)` in `backend/app/backup/auto.py` writes a safety backup and deletes no older one. The next automatic backup calls `_prune`, which counts all backups alike. After enough approvals it could delete the safety backup, the only way back. This package only finds out whether that is true.

## Files
Only this package:
- `backend/tests/test_tmp_backup_prune.py` (temporary, never committed)

Shared with other packages (never at the same time):
- none

## Steps
1. Use test data only: the fixtures of `backend/tests/conftest.py` with their temporary data folder. Never open or write the real `data/` folder or a real backup folder.
2. Write a test: set the number of backups to keep to 2, restore a project over an existing one, then make three automatic backups. Is the file with the reason `pre-restore` still there?
3. Do the same for the other places that use `prune=False` (`git grep -n "prune=False" -- backend/app`).
4. Check what the author is told: do `docs/features/backup.md` and `docs/guide/backup-and-sync.md` or the UI promise that safety backups are kept?
5. Do not change any code and open no PR. Report: confirmed or not, for each place; the test as text; the smallest fix; what should happen to old safety backups, so that the folder does not grow without limit.

## Acceptance
- `cd backend && uv run pytest tests/test_tmp_backup_prune.py -q` ran and its result is in the report.
- `git status` shows no changed tracked file.

## Risks and way back
None: nothing is merged. If confirmed, the main session proposes package R19 for the fix. R19 needs its own approval and is finished before R11.

## Start prompt
> You implement package R18 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R18-backup-prune-check.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r18-backup-prune-check` from the latest `origin/main`. Do not commit, push or open a PR; the result is your report. `scripts/check` is not needed. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
