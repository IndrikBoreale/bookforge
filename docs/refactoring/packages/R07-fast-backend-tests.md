# R07: Speed up the backend test setup

- **Model:** Sonnet, medium. Reason: small changes, already tried out, with clear measurements.
- **Branch:** `claude/refactor-r07-fast-backend-tests` · **PR title:** `[R07] Speed up the backend test setup` · **Label:** `release:none` · **PRs:** one
- **Depends on:** phase 1

## Goal and reason
In a trial with a third of the suite (16 cores, Windows) three changes cut the time from 43.7 s to 19.8 s: C-based YAML parser (-6 s), one app for all tests (-5 s), SQLite without disk sync (-13 s). All tests stayed green. The trial also used the C-based YAML writer; this package does not, because written files must stay byte for byte the same.

## Files
Only this package:
- `backend/app/jsonfile.py` (new function `load_yaml`)
- its callers: `backend/app/{prompts/__init__,projects/store,series/store,genres/service,backup/unpack}.py`
- `backend/tests/conftest.py`

Shared with other packages (never at the same time):
- none

## Steps
1. Add `load_yaml(text)` next to `write_yaml`: `yaml.load` with `CSafeLoader`, falling back to `SafeLoader` if the C part is missing. Use it for all seven `yaml.safe_load` calls in `backend/app`. If an import from `prompts` or `genres` creates a cycle, stop and report.
2. Compare both loaders once over all YAML files in `backend/app` and report that the results are equal.
3. `client` fixture: build the app once per test process and give every test a new `TestClient`. Create the data folder per test, as `create_app` does today. Tests that call `create_app` themselves stay unchanged.
4. Turn off disk sync (`PRAGMA synchronous=OFF`) in `conftest.py` only, never in `backend/app`.
5. Show that nothing leaks between tests: check that `dependency_overrides` and `app.state` are unchanged after each test, and run the full suite with three different random orders: `uv run --with pytest-randomly pytest -q -n auto --randomly-seed=N` with N = 1, 2 and 3. Do not add pytest-randomly as a dependency. If the order already matters on `main`, report which tests.
6. Measuring: local runs are never timed at the same time as those of R08, nor next to other test runs; the main session gives the go-ahead. In CI, runs of `main` and of the branch alternate. Compare with the values measured again in PLAN.md section 9, not with the first baseline.
7. Measure on Linux: open the PR as a draft, take the pytest step of three CI runs of the branch and three of `main`, in turn (re-run the job). Put both medians into the PR, then mark it ready.

## Acceptance
- `cd backend && uv run pytest -q -n auto`: median of three runs 50 s or less, before and after in the PR
- pytest step in CI: 60 s or less
- If a target is narrowly missed, report the value and do not add further changes
- `git grep -n "synchronous" -- backend/app` finds nothing
- `scripts/check` is green.

## Risks and way back
Risk: hidden state in the shared app. The random orders check for it. Way back: each of the three changes is its own commit and can be reverted alone.

## Start prompt
> You implement package R07 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R07-fast-backend-tests.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r07-fast-backend-tests` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
