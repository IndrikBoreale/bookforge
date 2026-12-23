# R01: Keep unsaved chapter text when the chapter reloads

- **Model:** Opus, high. Reason: state that several flows share, and data loss if it is wrong.
- **Branch:** `claude/refactor-r01-editor-text-loss` · **PR title:** `[R01] Keep unsaved chapter text when the chapter reloads` · **Label:** `release:patch` · **PRs:** one
- **Depends on:** R00

## Goal and reason
`apply` in `frontend/src/components/ChapterView.tsx:62` replaces title, notes, scene plan and text with the server's state. It also runs after actions that do not save first: dismissing a logic issue (`useChapterActions.ts`, `dismissIssue`), extracting, confirming or rejecting Bible proposals (`chapterPanels/proposals.tsx`) and adding beta findings (`chapterPanels/beta.tsx`, `reloadChapter`). Typed text is lost. On a translation, saving a changed title reverts typed text as well.

Keeping typed text makes a second problem dangerous. `ChapterRoute` in `frontend/src/pages/ProjectPage.tsx` uses only the chapter number as `key`. A direct change between two projects with the same chapter number therefore keeps `ChapterView` and its fields. Without a better key, text typed in project A would stay in the editor of project B and could be saved there. Both parts belong into this PR.

## Files
Only this package:
- `frontend/src/components/useChapterActions.ts`
- `frontend/src/pages/ProjectPage.tsx` (`ChapterRoute` only)
- `frontend/e2e/20-unsaved-text.spec.ts` (new)
- if needed `frontend/src/components/chapterPanels/{proposals,beta}.tsx`

Shared with other packages (never at the same time):
- `frontend/src/components/ChapterView.tsx`, `frontend/src/components/chapterContext.ts` (R13)

## Steps
1. Write the end-to-end test first, with its own project: write a chapter through the API helpers, type into the editor, then dismiss an issue and, in a second test, reject a Bible proposal. The typed text must still be there. Show that it fails.
2. Write the test for changing the project: projects A and B, each with a written chapter 1 and clearly different texts. Move only inside the app, because `page.goto` reloads the page and hides the problem: open chapter 1 of B, go to chapter 1 of A through links, type text there without saving, then jump straight back to chapter 1 of B with one `history.go(-n)`, so that no other page is shown in between. The editor shows only B's text. Type something in B and save: the stored text of B (read through the API) contains nothing from A, neither in the text nor in title, notes or scene plan, and the stored chapter of A is unchanged. Also change from chapter 1 to chapter 2 inside one project.
3. Fix the key first, as its own commit: it contains the project and the chapter number. Use `project.slug`, not the slug from the address: while the new project loads, `useApiData` still returns the old project, so a key from the address would change too early and `ChapterView` would then switch projects without a new key. Typed text never moves to another project or chapter. What happens to unsaved text when the author leaves a chapter stays as it is today.
4. Make the smallest fix for the reload: it keeps each field that is dirty compared with the chapter loaded before, and updates the others. Compare with the previous `chapter`, not with the new one.
5. Text that was really replaced (draft, fix, expand, accepted passage, restored version, stop of a stream) must still appear. Check every caller of `apply` and list them in the PR.
6. Saving afterwards must store the kept text; the save button must show unsaved changes.

## Acceptance
- `cd frontend && npx playwright test e2e/20-unsaved-text.spec.ts e2e/02-chapters.spec.ts e2e/03-book.spec.ts` is green.
- The report shows the failing runs before the fix. The project test may pass before the fix, because the reload still replaces the fields. Then show that it fails with the reload fix and the old key.
- Issue #383 (settings of another project) is not fixed here; `SettingsTab` and the other tabs stay unchanged.
- `scripts/check` is green.

## Risks and way back
Risk: text reaches another project or chapter; the project test covers that. Risk: a new draft does not appear because the old text counts as dirty. The specs 02 and 03 cover that. Way back: revert the PR.

## Start prompt
> You implement package R01 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R01-editor-text-loss.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r01-editor-text-loss` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
