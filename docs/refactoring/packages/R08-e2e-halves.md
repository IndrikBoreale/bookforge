# R08: Run the end-to-end tests in two halves

- **Model:** Sonnet, medium. Reason: known result, configuration only.
- **Branch:** `claude/refactor-r08-e2e-halves` · **PR title:** `[R08] Run the end-to-end tests in two halves` · **Label:** `release:none` · **PRs:** one
- **Depends on:** phase 1

## Goal and reason
The 47 end-to-end tests run one after another and are the slowest CI job (median 174 s, of which 127 s tests). Both halves were run alone on fresh data and passed (103 s and 102 s locally). Splitting needs no change to the tests, because each half has its own server and data folder.

## Files
Only this package:
- `frontend/playwright.config.ts`

Shared with other packages (never at the same time):
- `.github/workflows/ci.yml` (R09)
- `scripts/check.py` (R05)

## Steps
1. `playwright.config.ts`: read both ports from environment variables, with today's values as default.
2. CI: a matrix of two for the job `e2e` with `--shard=N/2` and `fail-fast: false`; name the report artifact after the shard. The job `ci-ok` must fail if one half fails.
3. `scripts/check.py`: start both halves at the same time with different ports and separate output folders (`--output`). On success print one line, on failure the end of the failed half's output. The lines of both halves must not mix.
4. Make one test fail on purpose in a scratch commit to see that `CI` turns red and `scripts/check` names the test. Remove the commit before the review.
5. Measure three CI runs and three local runs. Measuring: local runs are never timed at the same time as those of R07, nor next to other test runs; the main session gives the go-ahead. In CI, runs of `main` and of the branch alternate. Compare with the values measured again in PLAN.md section 9, not with the first baseline.
6. Report the time of each half on its own. If they differ by more than 20 %, propose a simple way to divide them; do not build it.

## Acceptance
- Both halves together run all 64 tests, each exactly once. Show it by comparing `--list` of both halves with the full list.
- e2e job in CI: median 120 s or less. Local step: 120 s or less. If a target is narrowly missed, report the value and do not add further changes.
- `cd backend && uv run pytest tests/test_docs.py -q`
- `scripts/check` is green.

## Risks and way back
Risk: about 0.8 more runner minutes per run (free for public repositories), and more load on the local machine. Way back: revert the PR.

## Start prompt
> You implement package R08 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R08-e2e-halves.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r08-e2e-halves` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
