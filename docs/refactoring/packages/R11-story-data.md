# R11: Declare chapter and entry data in one place

- **Model:** Opus, high. Reason: several packages, user data.
- **Branch:** `claude/refactor-r11-story-data` · **PR title:** `[R11] Declare chapter and entry data in one place` · **Label:** `release:none` · **PRs:** one
- **Depends on:** R02, R06, R19, R21, R23. Made smaller on 2026-12-24. The owner has the PR reviewed before the merge.

## Goal and reason
Which tables belong to a chapter and which columns hold IDs of Bible entries is listed by hand in `variants/reset.py`, `variants/transfer.py` and `backup/series_ids.py`, and handled again in delete hooks and remap functions of the features. Six fixes in December came from a forgotten place. One declaration, checked against the real schema and against the behaviour, prevents the next one.

## Files
Only this package:
- `backend/app/story_data.py` (new)
- `backend/tests/test_story_data.py` (new; a second new file `test_story_data_moves.py` if it gets close to 15 KB)
- `backend/app/variants/reset.py`, `backend/app/variants/transfer.py`
- `backend/app/backup/series_ids.py`
- `backend/CLAUDE.md`

Shared with other packages: none. The SQL, delete hooks and remap functions of the features stay as they are.

## Steps
1. `story_data.py` classifies **every** table of `project.db`: belongs to chapters, points to Bible entries, both, or neither with a reason. For the first three it names the columns and their form: plain column, or JSON column and where in it the chapter numbers or entry IDs are, e.g. `chapter_issues.chapters`. It has no imports from features.
2. `variants` and `backup` take their lists from it. What they do with it does not change; exceptions they have today stay visible (`story_recaps` uses `through`, `chapter_questions` keeps its row and loses only the entry).
3. Test against the schema, built from the migrations in memory: a table that is not classified, a declared table or column that does not exist, and a column of a classified table that looks like a chapter number or an entry ID (by its name) and is not declared make it fail. The message says what to do. A JSON column cannot be recognised by its name alone; so list the JSON columns of each table too, and fail for a new `TEXT` column with a JSON default that is not listed, if that is possible with little code. Say in the report what the test cannot see.
4. Test against the behaviour: for every declared table, fill it with test data for two chapters and two entries, then delete the last chapter, change an entry ID, and forget the entries of a former series, through the public functions. Nothing of the deleted chapter or the old ID may be left, everything else stays. The test runs over the declaration, so a new table is covered as soon as it is declared.
5. Show that variants and restored series volumes give the same data as before: run creating, updating, adopting and discarding a variant and restoring a volume of a series once with the code of `origin/main` and once with the branch on the same filled test project, and compare complete dumps of the databases and files. This is a comparison for the report, not a permanent test, unless it is small.
6. If a test finds a place that is forgotten **today**, do not fix it here: mark it in the test as a known gap with a reason, report it with file, line and consequence, and go on.
7. `backend/CLAUDE.md`: one line that a new table, or a column with chapter numbers or entry IDs, goes into `story_data.py`.

## Acceptance
- `cd backend && uv run pytest tests/test_story_data*.py tests/test_chapter_delete.py tests/test_relations.py tests/test_clarify.py tests/test_timeline.py tests/test_backup_series_ids.py tests/test_backup_standalone_ids.py -q -n auto`
- `cd backend && uv run pytest tests/test_variants_*.py tests/test_series*.py -q -n auto`
- In a trial, each of these makes the test fail: a new table that is not classified, a new column `chapter` in a classified table, an entry removed from the declaration.
- The comparison of step 5 shows no difference.
- The new tests take at most 5 s in one process.
- `scripts/check` is green.

## Risks and way back
Risk: data of variants or restored volumes ends at the wrong entry. The comparison and the existing variant and backup tests cover that. Way back: revert the PR; no data format changes.

## Start prompt
> You implement package R11 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R11-story-data.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r11-story-data` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
