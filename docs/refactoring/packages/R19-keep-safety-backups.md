# R19: Never delete safety backups automatically

- **Model:** Opus, high. Reason: a delete path for the only way back.
- **Branch:** `claude/refactor-r19-keep-safety-backups` · **PR title:** `[R19] Never delete safety backups automatically` · **Label:** `release:patch` · **PRs:** one
- **Depends on:** approved 2026-12-23. Finished before R11.

## Goal and reason
R18 confirmed: `_prune` in `backend/app/backup/auto.py` counts all backups of a project alike. A backup made before a restore (`pre-restore`) or before adopting a plot variant (`pre-adopt`) is deleted by later automatic or manual backups, with the default setting by the tenth. The same happens to `pre-discard` when a new project gets the name of the deleted variant. These backups are the only way back from an action that replaces or deletes a book. Automatic and manual backups also push each other out: ten chapter approvals delete every manual backup.

## Files
Only this package:
- `backend/app/backup/auto.py`
- `backend/tests/test_backup_safety_copies.py` (new)
- `backend/tests/test_backup.py`, only where a test expects the common count of today
- `docs/features/backup.md`, `docs/guide/backup-and-sync.md`
- `frontend/src/i18n/{de,en}/backup.json` (text of `keep` only)

Shared with other packages: none.

## Steps
1. Write the tests first, with test data only, and show that they fail. Set the number to keep to 2:
   - after a restore over a project and three automatic and three manual backups, the `pre-restore` backup is still there and can be restored;
   - the same after adopting a variant for the `pre-adopt` backups of the original and of the variant;
   - the same for `pre-discard`, after discarding a variant and creating a project with the same slug;
   - **separate counts:** three automatic backups never remove a manual one, and three manual ones never remove an automatic one. In the end the newest two of each kind are left.
2. Smallest fix: a backup prunes only backups of its own kind. Only the reasons `manual` and `auto` are ever pruned; name them explicitly. Safety backups (`pre-restore`, `pre-adopt`, `pre-discard`) are never deleted automatically and do not count towards the number.
3. Existing files: put a mix of older backup files of all kinds into the folder, as a user of today's version has it, then make one automatic backup. Only automatic backups beyond the number go. No file may be deleted that today's version would keep.
4. A file whose reason is unknown (for example `pre-something` or `weekly`) and any other file in the folder is never deleted.
5. No limit for safety backups, no new setting, no change to stored settings.
6. Text of the setting `keep` in German and English and both docs: the number applies separately to automatic and to manual backups; safety backups stay until the author deletes the file in the backup folder. Say in the guide where that folder is.
7. **Report only, change nothing:** a new project gets the slug of a deleted or discarded one. Does its list show the backups of the old project? What happens with "Restore" (replace) there, which text does the author see before confirming, and could the new project be overwritten by mistake? Is there a way back? Check it with a temporary test and with the code in `backend/app/backup/` and `frontend/src/components/BackupCard.tsx`. Do not commit that test.

## Acceptance
- `cd backend && uv run pytest tests/test_backup_safety_copies.py tests/test_backup.py tests/test_variants_discard.py tests/test_variants_adopt.py tests/test_variants_restore.py tests/test_docs.py -q -n auto`
- The report shows the failing run before the fix and answers step 7.
- `scripts/check` is green.

## Risks and way back
Risk: the backup folder grows: up to twice the set number of normal backups, plus one or two files for every restore, adoption or discard, which the author starts. Way back: revert the PR; the next backup then prunes safety backups again.

## Start prompt
> You implement package R19 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R19-keep-safety-backups.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r19-keep-safety-backups` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
