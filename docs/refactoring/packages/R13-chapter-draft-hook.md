# R13: Move the chapter editing state into one hook

- **Model:** Opus, high. Reason: central component with state shared by many flows.
- **Branch:** `claude/refactor-r13-chapter-draft-hook` · **PR title:** `[R13] Move the chapter editing state into one hook` · **Label:** `release:none` · **PRs:** one
- **Depends on:** R01, R22. Made smaller on 2026-12-24. The owner has the PR reviewed before the merge.

## Goal and reason
`ChapterView.tsx` (12.5 of at most 15 KB, 12 state values) loads the chapter, keeps five copies of its fields, starts actions and lays out the page. It is the most changed component and would have to be split before the next feature. This package only moves code; the props of `ChapterEditor` stay as they are.

## Files
Only this package:
- `frontend/src/components/useChapterDraft.ts` (new)
- `frontend/src/components/ChapterView.tsx`
- `frontend/src/components/chapterContext.ts`
- `frontend/src/components/VoiceCheck.tsx` (one comment)
- `frontend/CLAUDE.md`

Shared with other packages: none.

## Steps
1. `useChapterDraft` holds the loaded chapter, the editable fields, `apply`, the unsaved state and saving. `dirtyState` and `ensureSaved` move there. Move the code as it is: same order of effects, same dependencies, same moment of every state update. No clean-up on the way; report what you would improve.
2. Keep the behaviour from R01 and R22 and their comments, and the three existing exceptions from the hook rule.
3. `frontend/CLAUDE.md`: name the hook in the section about the chapter view, and correct the sentence about `busy` state (`ChaptersTab` uses `useJob`). `VoiceCheck.tsx`: the comment that reloading replaces the editor text is outdated since R01.
4. In the report, list every line that is not moved unchanged, with the reason.

## Acceptance
- `cd frontend && npm run lint && npm run build`
- `cd frontend && npx playwright test e2e/02-chapters.spec.ts e2e/03-book.spec.ts e2e/05-readers.spec.ts e2e/15-editor-import.spec.ts e2e/16-voices.spec.ts`
- `cd frontend && npx playwright test e2e/20-unsaved-text.spec.ts e2e/21-project-change.spec.ts --repeat-each=5`: all green, no retry
- `ChapterView.tsx` is clearly smaller, about 9 KB. If that needs artificial splitting, report instead.
- `scripts/check` is green.

## Risks and way back
Risk: unsaved text or a running draft behaves differently. The listed specs cover both. Way back: revert the PR.

## Start prompt
> You implement package R13 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R13-chapter-draft-hook.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r13-chapter-draft-hook` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
