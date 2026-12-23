# R22: Keep typed spaces at the end of the chapter text

- **Model:** Sonnet, medium. Reason: one function, exact rule, reproduced fault.
- **Branch:** `claude/refactor-r22-keep-outer-whitespace` · **PR title:** `[R22] Keep typed spaces at the end of the chapter text` · **Label:** `release:patch` · **PRs:** one
- **Depends on:** R01 merged. Approved 2026-12-23. Before the next release.

## Goal and reason
`keepUnsaved` in `frontend/src/components/chapterContext.ts` (from R01) compares the chapter text without outer whitespace. If the chapter loads again while only a space was typed at the end, the text counts as unchanged and the space is thrown away; the next word then sticks to the sentence before. React's development mode loads the chapter twice, so `e2e/20-unsaved-text.spec.ts` ("typed text stays when a Bible proposal is rejected") fails whenever the second answer arrives right after the first typed space. It failed in all attempts of the release PR.

## Files
Only this package:
- `frontend/src/components/chapterContext.ts` (`keepUnsaved` only)
- `frontend/e2e/20-unsaved-text.spec.ts`

Shared with other packages: R13 (later).

## Rule for the chapter text (set by the owner)
1. If the text in the editor and the newly loaded text differ only in whitespace at the start or end, the text in the editor stays.
2. Otherwise the rule of today applies unchanged: the text in the editor stays only if it was really changed compared with the text loaded before. Whitespace alone does not count there. If it was not, the new text of the server appears.
3. Never count whitespace as unsaved input in general. After `ensureSaved` the old text could otherwise hide a new translation or the result of the autopilot, because both use `apply` without `replaceText`.
4. Approved chapters always show the server's text.

`dirtyState`, `ensureSaved` and the plan fields stay as they are.

## Steps
1. Write the tests first, in `20-unsaved-text.spec.ts`:
   - **Late second load:** hold back the second answer for the chapter with `page.route`, type one space at the end, let the answer through, wait until it has arrived (wait for the response, not for a fixed time), then type a word. The space is still there. It must fail before the fix. If the chapter is loaded only once, trigger the reload another way and say how.
   - **New translation:** type a space at the end of a translated chapter, then translate the chapter again. The new translation appears. The offline fake answers alike each time, so make sure the new text differs from the old one, for example by saving a different text for the chapter first.
   - **Autopilot:** the same with the autopilot, if it changes the text in an offline test. If it does not, say so in the report and leave this test out.
2. Change `keepUnsaved` as described. Keep its comment correct.
3. Show that the translation test would fail if whitespace counted as unsaved input in general (try it once, uncommitted).
4. Run `20-unsaved-text.spec.ts` five times in a row (`--repeat-each=5`), and also with a slowed-down browser if that is simple.

## Acceptance
- `cd frontend && npx playwright test e2e/20-unsaved-text.spec.ts --repeat-each=5`
- `cd frontend && npx playwright test e2e/02-chapters.spec.ts e2e/03-book.spec.ts e2e/04-series.spec.ts`
- The report shows the failing run before the fix.
- `scripts/check` is green.

## Risks and way back
Risk: an old text hides a new one; the translation test covers that. Way back: revert the PR.

## Start prompt
> You implement package R22 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R22-keep-outer-whitespace.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r22-keep-outer-whitespace` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
