# R01: Keep unsaved chapter text when the chapter reloads

- **Model:** Opus, high. Reason: state that several flows share, and data loss if it is wrong.
- **Branch:** `claude/refactor-r01-editor-text-loss` · **PR title:** `[R01] Keep unsaved chapter text when the chapter reloads` · **Label:** `release:patch` · **PRs:** one
- **Depends on:** R00

## Goal and reason
`apply` in `frontend/src/components/ChapterView.tsx:62` replaces title, notes, scene plan and text with the server's state. It also runs after actions that do not save first: dismissing a logic issue (`useChapterActions.ts`, `dismissIssue`), extracting, confirming or rejecting Bible proposals (`chapterPanels/proposals.tsx`) and adding beta findings (`chapterPanels/beta.tsx`, `reloadChapter`). Typed text is lost. On a translation, saving a changed title reverts typed text as well.

## Files
Only this package:
- `frontend/src/components/useChapterActions.ts`
- `frontend/e2e/20-unsaved-text.spec.ts` (new)
- if needed `frontend/src/components/chapterPanels/{proposals,beta}.tsx`

Shared with other packages (never at the same time):
- `frontend/src/components/ChapterView.tsx`, `frontend/src/components/chapterContext.ts` (R13)

## Steps
1. Write the end-to-end test first, with its own project: write a chapter through the API helpers, type into the editor, then dismiss an issue and, in a second test, reject a Bible proposal. The typed text must still be there. Show that it fails.
2. Make the smallest fix: a reload keeps each field that is dirty compared with the chapter loaded before, and updates the others. Compare with the previous `chapter`, not with the new one.
3. Text that was really replaced (draft, fix, expand, accepted passage, restored version, stop of a stream) must still appear. Check every caller of `apply` and list them in the PR.
4. Saving afterwards must store the kept text; the save button must show unsaved changes.

## Acceptance
- `cd frontend && npx playwright test e2e/20-unsaved-text.spec.ts e2e/02-chapters.spec.ts e2e/03-book.spec.ts` is green.
- The report shows the failing run before the fix.
- `scripts/check` is green.

## Risks and way back
Risk: a new draft does not appear because the old text counts as dirty. The specs 02 and 03 cover that. Way back: revert the PR.

## Start prompt
> You implement package R01 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R01-editor-text-loss.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r01-editor-text-loss` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
