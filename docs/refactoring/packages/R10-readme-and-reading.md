# R10: Build the README feature list at release time

- **Model:** Sonnet, medium. Reason: clearly described.
- **Branch:** `claude/refactor-r10-readme-and-reading` · **PR title:** `[R10] Build the README feature list at release time` · **Label:** `release:none` · **PRs:** one
- **Depends on:** R09

## Goal and reason
The feature list makes up 17.6 of 29.4 KB of the README and is generated from the guide pages, but every feature PR commits it. 23 of the last 60 PRs changed the README. Built with the release, it causes no conflicts and need not be read. Together with two reading rules the median of touched files drops from 96 to about 70 KB.

## Files
Only this package:
- `backend/scripts/readme_features.py`
- `backend/tests/test_docs.py`
- `backend/tests/test_release_readme.py` (new; `test_release_script.py` is at the 15 KB limit)
- `CLAUDE.md`
- `.claude/skills/new-feature/SKILL.md`

Shared with other packages (never at the same time):
- `.github/workflows/release.yml`, `docs/releasing.md`, `scripts/release.py`, `scripts/release_base.py`, `backend/tests/helpers/release_project.py` (R09)
- `scripts/check.py` (R05, R08)

## Steps
1. `release.py`: write the generated part of the README when the release PR is built, and rebuild the PR also when only this part changes. The release job installs nothing (R09): use the Python of the runner and check in a dry run that it has PyYAML. If it does not, stop and report; no package manager returns to that job.
2. `release.py only-release`: also allow the README, but only between the two markers of the feature list and only if that part equals what the script generates. Script and guide pages come from the commit of `main`, like the check itself (`RELEASE_FILES`), never from the PR. Every other change in the README runs the full suite. Test both cases.
3. `test_docs.py`: no longer compare the README with the generated list. Check instead that the list can be generated from the guide pages, that every entry has a guide link and that its links resolve.
4. `CLAUDE.md` and the skill: a feature PR edits only the `readme:` block of its guide page. Remove the step that runs the script.
5. `CLAUDE.md`, section Code, one new rule: read docs, guide pages and i18n files by section. Find the heading or key with Grep and read only that part.
6. `CLAUDE.md` must not grow. Shorten the rules about the README accordingly.
7. `scripts/check.py`: a change to `scripts/release*.py` also runs the release tests (only CI does so since R09).

## Acceptance
- `cd backend && uv run pytest tests/test_docs.py tests/test_release_script.py tests/test_release_readme.py -q`
- Change a guide page's `readme:` block without running the script: the test stays green. Break its format: the test fails.
- `CLAUDE.md` is at most as large as before (5187 bytes).
- `release.py` and `release_base.py` stay under 15 KB each.
- `scripts/check` is green.

## Risks and way back
Risk: the README on `main` shows the features of the last release until the next one. That matches what users install. Way back: revert the PR and run the script once.

## Start prompt
> You implement package R10 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R10-readme-and-reading.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r10-readme-and-reading` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
