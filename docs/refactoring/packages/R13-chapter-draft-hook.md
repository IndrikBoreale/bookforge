# R13: Move the chapter editing state into one hook

- **Model:** Opus, high. Reason: central component with state shared by many flows.
- **Branch:** `claude/refactor-r13-chapter-draft-hook` · **PR title:** `[R13] Move the chapter editing state into one hook` · **Label:** `release:none` · **PRs:** one
- **Depends on:** R01, R12

## Goal and reason
`ChapterView.tsx` (11.9 KB, 12 state values) loads the chapter, keeps five copies of its fields, starts actions and lays out the page. It was changed in 31 commits, more than any other component. `ChapterEditor` takes 28 props although `ChapterContext` already offers most of them.

## Files
Only this package:
- `frontend/src/components/useChapterDraft.ts` (new)
- `frontend/src/components/ChapterToolRail.tsx` (the context is provided there today)
- `frontend/src/components/VoiceCheck.tsx` (one comment)
- `frontend/CLAUDE.md`

Shared with other packages (never at the same time):
- `frontend/src/components/ChapterView.tsx`, `frontend/src/components/chapterContext.ts` (R01)
- `frontend/src/components/ChapterEditor.tsx` (R12)

## Steps
1. First commit, moving only: `useChapterDraft` holds the loaded chapter, the editable fields, `apply`, the unsaved state and saving. `dirtyState` and `ensureSaved` move there.
2. Second commit: provide `ChapterContext` in `ChapterView`, so the editor can use it too. `ChapterEditor` reads from the context what is already in it and keeps props only for what the editor alone needs. Do not add the state of a running stream to the context if every panel would then render with each piece of text.
3. Keep the behaviour from R01 and R22 and the three existing exceptions from the hook rule, unless one becomes unnecessary by itself.
4. `frontend/CLAUDE.md`: correct the sentence about `busy` state; `ChaptersTab` uses `useJob`. `VoiceCheck.tsx`: the comment that reloading replaces the editor text is outdated since R01.

## Acceptance
- `cd frontend && npm run lint && npm run build`
- `cd frontend && npx playwright test e2e/02-chapters.spec.ts e2e/03-book.spec.ts e2e/05-readers.spec.ts e2e/15-editor-import.spec.ts e2e/20-unsaved-text.spec.ts`
- `ChapterView.tsx` is 9 KB or less and `ChapterEditor` has 14 props or fewer. If that needs artificial splitting, report instead.
- `scripts/check` is green.

## Risks and way back
Risk: unsaved text or a running draft behaves differently. The listed specs cover both. Way back: revert the PR.

## Start prompt
> You implement package R13 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R13-chapter-draft-hook.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r13-chapter-draft-hook` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
