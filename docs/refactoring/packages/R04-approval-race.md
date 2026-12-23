# R04: Never approve text that changed during the approval

- **Model:** Opus, high. Reason: timing between two requests at a central place.
- **Branch:** `claude/refactor-r04-approval-race` · **PR title:** `[R04] Never approve text that changed during the approval` · **Label:** `release:patch` · **PRs:** one
- **Depends on:** R00

## Goal and reason
`approve` in `backend/app/generation/pipeline.py:254` checks the status, then waits for Claude's summary, then calls `mark_approved` without another check. `save_content` (`backend/app/api/chapters.py`) and `accept_passage` do not take the chapter guard. A save from a second tab during the call produces an approved chapter whose text was never checked or summarised.

## Files
Only this package:
- `backend/app/chapters/store.py` (`mark_approved` only)
- `backend/tests/test_approval_race.py` (new)

Shared with other packages (never at the same time):
- `backend/app/generation/pipeline.py` (`approve` only)

## Steps
1. Write a test whose fake Claude saves a new text during the approval call. Expected: the approval is refused with `chapter.auto_check_missing` (status 409), the new text is stored, the chapter waits for review and no proposed Bible entry was confirmed. Show that it fails.
2. Make `mark_approved` conditional for originals: it updates only while the status is still `auto_checked` and raises the existing conflict otherwise. `add_version` already resets the status, so no new column, code or text is needed.
3. Confirm proposed Bible entries only after the chapter was approved. Translations have no automatic check; compare their latest version number before and after instead, or explain why no check is needed.
4. Do not block saving during an approval: the author must never lose text.

## Acceptance
- `cd backend && uv run pytest tests/test_approval_race.py tests/test_approval_call.py tests/test_chapter_workflow.py tests/test_chapters.py tests/test_translation.py -q`
- The report shows the failing run before the fix.
- `scripts/check` is green.

## Risks and way back
Risk: a normal approval is refused. The workflow tests cover it. Way back: revert the PR.

## Start prompt
> You implement package R04 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R04-approval-race.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r04-approval-race` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
