# R06: Tests for restore, backup and start failures

- **Model:** Opus, high. Reason: the tests must catch the right failures without tying themselves to the implementation.
- **Branch:** `claude/refactor-r06-safety-net` · **PR title:** `[R06] Tests for restore, backup and start failures` · **Label:** `release:none` · **PRs:** one
- **Depends on:** R00

## Goal and reason
Some behaviour that protects user data has no test. These tests describe today's behaviour before the structure changes in phase 3.

## Files
Only this package:
- `backend/tests/test_safety_net.py` (new)

Shared with other packages (never at the same time):
- none

## Steps
1. Restore, swap fails: when moving the restored folder into place fails (`backend/app/backup/unpack.py`, `work.replace(destination)`), the old project is back and complete.
2. Restore, safety backup fails: when the backup before a replace fails, the restore stops and the project is unchanged.
3. Approval, automatic backup fails: with an unusable backup folder the approval still succeeds.
4. Start: an interrupted adoption of a plot variant is repaired when the app starts (`backend/app/main.py`, `lifespan` calls `recover`). Use `with TestClient(create_app())` and prevent the sync and retraining threads from doing real work.
5. Sync: one device deleted a rule, the other edited it later. Record what happens today. If the result loses data, stop and report instead of writing it down as correct.
6. Simulate errors at the file system or folder level, not by replacing private functions, where that is possible. Break each behaviour once by hand to see that its test fails; do not commit that.

## Acceptance
- `cd backend && uv run pytest tests/test_safety_net.py -q`, also three times in a row
- Only a test file is changed.
- `scripts/check` is green.

## Risks and way back
Risk: a test shows a real bug. Then report it; do not fix it here. Way back: revert the PR.

## Start prompt
> You implement package R06 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R06-safety-net.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r06-safety-net` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
