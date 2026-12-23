# R12: Remove small frontend duplicates and dead code

- **Model:** Sonnet, medium. Reason: listed one by one, checked by the compiler.
- **Branch:** `claude/refactor-r12-frontend-duplicates` · **PR title:** `[R12] Remove small frontend duplicates and dead code` · **Label:** `release:none` · **PRs:** one
- **Depends on:** phase 2

## Goal and reason
The same rule exists several times: counting words (three times), saving a download (three times), turning a job error into a message (five times). Four API methods, one text and one style block are unused.

## Files
Only this package:
- `frontend/src/api.ts` (new `jobError`)
- `frontend/src/text.ts` (new, `countWords`)
- `frontend/src/components/{DraftProgress,BookTab,PrintCard,AutopilotPanel,BookReviewSection,ChaptersTab,ContentNotesCard,CraftBatchSection}.tsx`
- `frontend/src/{bookApi,outlineApi,syncApi}.ts`
- `frontend/src/i18n/{de,en}/editorInsight.json`
- `frontend/src/styles/betaReaders.css`

Shared with other packages (never at the same time):
- `frontend/src/components/{ChapterEditor,PassageRewrite}.tsx` (R13)

## Steps
1. Keep one `countWords`; the three functions are identical today.
2. Use `saveBlob` from `api.ts` in `BookTab.tsx` and `PrintCard.tsx` instead of their own copies.
3. Add `jobError(error)` next to `ApiError` and use it for the five places that build it from `job.error` with type casts.
4. Remove `runBookReview`, `getPlanStatus`, `trackChapter`, `deleteTemplate`, the text `editorInsight.legend` and the styles `.beta-phases`. Search `frontend/` for each name first, also for keys built from parts. The backend routes stay.

## Acceptance
- `cd frontend && npm run lint && npm run build`
- `cd frontend && npx playwright test e2e/02-chapters.spec.ts e2e/03-book.spec.ts e2e/12-content-notes.spec.ts e2e/14-print.spec.ts`
- Fewer lines in `frontend/src` than before.
- `scripts/check` is green.

## Risks and way back
Risk: low. Way back: revert the PR.

## Start prompt
> You implement package R12 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R12-frontend-duplicates.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r12-frontend-duplicates` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
