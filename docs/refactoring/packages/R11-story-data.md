# R11: Declare chapter and entry data in one place

- **Model:** Opus, high. Reason: several packages, user data.
- **Branch:** `claude/refactor-r11-story-data` · **PR title:** `[R11] Declare chapter and entry data in one place` · **Label:** `release:none` · **PRs:** one
- **Depends on:** R02, R06, and R19 if it exists

## Goal and reason
Which tables belong to a chapter and which columns hold IDs of Bible entries is listed by hand in `variants/reset.py`, `variants/transfer.py`, `backup/series_ids.py`, in delete hooks and in the remap functions of `timeline`, `relations` and `clarify`. Bug R02 came from a forgotten place. One declaration and a test against the real schema prevent the next one.

## Files
Only this package:
- `backend/app/story_data.py` (new)
- `backend/tests/test_story_data.py` (new)
- `backend/app/variants/{reset,transfer}.py`
- `backend/app/backup/series_ids.py`
- `backend/app/series/{bible,store}.py`
- `backend/app/relations/{store,service}.py`
- `backend/app/clarify/store.py`
- `backend/CLAUDE.md`

Shared with other packages (never at the same time):
- `backend/app/timeline/store.py`, `backend/app/beta_readers/reading_store.py`, `backend/app/generation/recap.py`, `backend/tests/test_chapter_delete.py` (R02)
- `backend/app/chapters/store.py` (`delete_chapter` only; R04)

## Steps
1. First commit: create `story_data.py` with today's constants (tables with their chapter column, files per chapter, entry columns with the rule for an unknown entry: drop the row or clear the column) and use them in `variants` and `backup`. No change in behaviour.
2. Second commit: three small functions there that take an open connection: delete the rows of a chapter, change an entry ID, forget the entries of a former series. They replace the SQL in the features' own functions and table hooks. Hooks that delete files stay.
3. Differences that must stay: `chapter_questions` keeps its row and loses only the entry; `story_recaps` uses `through`; the appendix and the glossary keep their own functions.
4. Test: build the current schema in memory. Every column of `project.db` that holds a chapter number or an entry ID must be declared or listed as an exception with a reason. The error message says what to do.
5. `backend/CLAUDE.md`: one line that a new per-chapter table or entry column goes into `story_data.py`. Do not repeat it elsewhere.
6. The test `test_cleanup_hooks_are_registered` checks internals that disappear; remove it. The recreated-chapter test protects the behaviour.

## Acceptance
- `cd backend && uv run pytest tests/test_story_data.py tests/test_chapter_delete.py tests/test_relations.py tests/test_clarify.py tests/test_timeline.py tests/test_backup_series_ids.py tests/test_backup_standalone_ids.py -q -n auto`
- `cd backend && uv run pytest tests/test_variants_*.py tests/test_series*.py -q -n auto`
- Adding a table with a `chapter` column in a trial makes the new test fail.
- Fewer lines in `backend/app` than before, without the new module's comments.
- `scripts/check` is green.

## Risks and way back
Risk: data of variants or restored volumes ends at the wrong entry. The variant and backup tests cover that. Way back: revert the PR; no data format changes.

## Start prompt
> You implement package R11 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R11-story-data.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r11-story-data` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
