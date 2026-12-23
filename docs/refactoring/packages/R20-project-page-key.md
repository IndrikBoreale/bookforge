# R20: Never carry form input from one project to another

- **Model:** Opus, high. Reason: state shared by all project tabs, and data of the wrong project if it is wrong.
- **Branch:** `claude/refactor-r20-project-page-key` · **PR title:** `[R20] Never carry form input from one project to another` · **Label:** `release:patch` · **PRs:** one, closes #383
- **Depends on:** R01 merged

## Goal and reason
`frontend/src/pages/ProjectPage.tsx` stays mounted when the address changes from one project to another, and `useApiData` returns the old project until the new one is loaded. Tabs with form state keep the input of the first project. `SettingsTab` fills its fields once with `useState(project.title)` and saves to `project.slug`; after the change it can write the settings of project A into project B. R01 fixed the same cause for the chapter view only.

## Files
Only this package:
- `frontend/src/pages/ProjectPage.tsx`
- `frontend/e2e/21-project-change.spec.ts` (new)

Shared with other packages: none that is open at the same time (R01 is merged before).

## Steps
1. Write the end-to-end test first. Projects A and B with different title, description and naming rules. Move only inside the app (`page.goto` reloads the page): open the settings of B, go to the settings of A, then jump straight back to B with one `history.go(-n)`. The fields must show B's values. Save, then read both projects through the API: B has no value of A, and A is unchanged. **If the test does not fail on `main`, stop and report.**
2. Check this solution: a `key` with the slug of the **loaded** project (`project.slug`) around the content of the project page, not the slug from the address. Keep the chapter key from R01.
3. The key must not discard input: changing tabs, saving the settings (`setProject` with the updated project) and a reload of the same project must not remount the page. Test it: change the settings and save; the fields keep their values and the success note stays visible. Compare what happens to unsaved input on a normal tab change before and after; it must be the same.
4. Check the short time in which the address already names B and the loaded project is still A:
   - `tab.render` gets `slug` from the address and `project` from the loaded data. Can a tab show A's input and write to B?
   - A save in A that finishes after the change to B calls `setProject` with A. Can the page then stay on A under B's address?
   Fix it in `ProjectPage.tsx` if that is simple, for example by passing the slug of the loaded project. Otherwise stop and report.
5. Check every tab with its own state (`git grep -l "export const tab" -- frontend/src/components`): does it have the same fault, and does the key cover it? Put the result as a table into the PR. Add a test for one more tab with input that is not saved at once. Also check the parts above the tabs (header, banners).
6. If a tab needs a change of its own, do not make it; report it.

## Acceptance
- `cd frontend && npm run lint && npm run build`
- `cd frontend && npx playwright test e2e/21-project-change.spec.ts e2e/20-unsaved-text.spec.ts e2e/06-regressions.spec.ts e2e/09-navigation.spec.ts`
- The report shows the failing run before the fix.
- `scripts/check` is green.

## Risks and way back
Risk: the page is remounted too often and drops input or loads data twice; step 3 covers that. Way back: revert the PR; the chapter key from R01 stays.

## Start prompt
> You implement package R20 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R20-project-page-key.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r20-project-page-key` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
