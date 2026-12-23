# R02: Delete all data of a chapter with the chapter

- **Model:** Opus, high. Reason: a delete path for user data.
- **Branch:** `claude/refactor-r02-chapter-delete` · **PR title:** `[R02] Delete all data of a chapter with the chapter` · **Label:** `release:patch` · **PRs:** one
- **Depends on:** R00

## Goal and reason
`delete_chapter` (`backend/app/chapters/store.py:334`) leaves rows in `chapter_timeline` and `entity_states`. A new chapter with the same number shows old states, and an old confirmed time anchor blocks new proposals (`timeline/store.py`, `propose_entry`). `beta_reactions`, `beta_recaps` and `story_recaps` also have no delete hook.

## Files
Only this package:
- `backend/app/beta_readers/reading_store.py`
- `backend/app/generation/recap.py`
- the routers `backend/app/api/timeline.py` and `backend/app/api/beta_readers.py`, only if a hook module is not imported yet

Shared with other packages (never at the same time):
- `backend/app/timeline/store.py`, `backend/tests/test_chapter_delete.py` (R11)

## Steps
1. Extend `test_a_recreated_chapter_starts_clean` with a confirmed time anchor, an entity state, a beta recap and reaction, and a story recap. Also assert that versions and Bible entries proposed in the chapter are gone. Show that it fails.
2. Add `@on_chapter_deleted` hooks like the one in `clarify/store.py`: timeline and states of the chapter, beta recaps and reactions of the chapter, story recaps with `through` at or after the chapter.
3. Check whether findings (`chapter_issues`) that name only the deleted chapter stay visible. If so, report it; do not change it here.
4. Prove that nothing else changes. Create a second chapter and a second project, both with every kind of data this package deletes, also entity states and questions about the same Bible entry. Compare all rows of all tables of `project.db` and all files of the project folders before and after: only the data of the deleted chapter may be missing, and the second project must be identical.
5. No migration and no clean-up of existing data.

## Acceptance
- `cd backend && uv run pytest tests/test_chapter_delete.py tests/test_timeline.py tests/test_beta_reading.py -q`
- The report shows the failing run before the fix.
- `scripts/check` is green.

## Risks and way back
Risk: deleting data of another chapter or project. The full comparison before and after covers that. Way back: revert the PR; deleted rows only come back from a backup.

## Start prompt
> You implement package R02 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R02-chapter-delete.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r02-chapter-delete` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
