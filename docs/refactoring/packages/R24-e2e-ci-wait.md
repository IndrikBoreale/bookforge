# R24: Shorten the wait for end-to-end tests in CI

- **Model:** Sonnet, medium. Reason: configuration only, measured.
- **Branch:** `claude/refactor-r24-e2e-ci-wait` · **PR title:** `[R24] Shorten the wait for end-to-end tests in CI` · **Label:** `release:none` · **PRs:** one
- **Depends on:** R08, R09. Approved 2026-12-24.

## Goal and reason
A PR with end-to-end tests waits 199 s for CI, the target is 170 s. The tests of the slower half take 89 s of it, the installation of the browser 21 s. A third part in CI should save about 25 s, a lighter installation about 10 s.

## Files
Only this package:
- `.github/workflows/ci.yml`

Shared with other packages: none that is open. Locally (`scripts/check`) the tests stay in two halves.

## Steps
1. First commit: install only what the tests need (the browser without a window, `--only-shell`; no system packages if the runner already has them). If a system package is missing, keep `--with-deps` and report.
2. Second commit: three parts instead of two in the job `e2e`. `ci-ok` keeps its name and still fails if one part fails, is cancelled or is skipped by mistake.
3. Show with `--list` that the three parts together run all 64 tests, each exactly once.
4. Also correct the comment at the `docs` filter: the README's feature list is written by the release since R10.
5. Measure in CI, `main` and the branch in turn, three runs each: time to result, waiting for runners, setup and tests of the slowest part, runner minutes. Measure after the first commit and after the second, so that each measure has its own number.
6. **If the third part saves less than 15 s of the time to result, take it out again** and say so in the PR.

## Acceptance
- The numbers before and after are in the PR, for each measure.
- No retry in the measured runs.
- `scripts/check` is green.

## Risks and way back
Risk: more jobs wait for runners on a busy day; about one runner minute more per run. Way back: each measure is its own commit.

## Start prompt
> You implement package R24 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R24-e2e-ci-wait.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r24-e2e-ci-wait` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
