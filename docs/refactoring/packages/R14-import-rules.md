# R14: Protect the structure with import rules and a complexity limit

- **Model:** Sonnet, medium. Reason: tests and configuration, the rules are described exactly.
- **Branch:** `claude/refactor-r14-import-rules` · **PR title:** `[R14] Protect the structure with import rules and a complexity limit` · **Label:** `release:none` · **PRs:** one
- **Depends on:** phase 2. Made smaller on 2026-12-24: rules only, no change to app code.

## Goal and reason
Base packages import no features and only one function in `backend/app` is above complexity 15, but nothing keeps it that way. A test and a limit do.

## Files
Only this package:
- `backend/tests/test_import_rules.py` (new)
- `backend/pyproject.toml` (ruff only)
- `backend/app/craft/metrics.py`, only if the exception for `compute` cannot be set in `pyproject.toml`; then nothing but the comment

Shared with other packages: none. R11 runs at the same time and adds `backend/app/story_data.py`.

## Steps
1. First rule: the base packages (`errors`, `clock`, `config`, `db`, `table`, `jsonfile`, `migrations`, `prompts`, `hooks`, `busy`, `story_data`, `llm`, `costs`, `jobs`, `projects`; check the list against `backend/app`) import no features. Count imports inside functions too. List today's exceptions with a reason. An exception that is no longer needed must fail too.
2. The test works with and without `story_data.py`: a base module that does not exist (yet) is no failure. Show both, the second one with a temporary file.
3. Second rule: the packages that depend on each other in a cycle are a subset of a fixed list. The list may only get shorter. Read the code with `ast`, without a new dependency; aim for 80 lines or fewer in the whole file.
4. Ruff: add `C901` with `max-complexity = 15` for `backend`. `compute` in `craft/metrics.py` (25) is the only exception, with a reason. Report other places outside `backend/app` that ruff then finds, do not change them.

## Acceptance
- `cd backend && uv run ruff check . && uv run pytest tests/test_import_rules.py -q`
- In a trial, an import of a feature in `app/table.py` and a new package in the cycle make the test fail.
- `git diff origin/main -- backend/app` shows at most one comment.
- The test takes at most 2 s.
- `scripts/check` is green.

## Risks and way back
Risk: none for users. Way back: revert the PR.

## Start prompt
> You implement package R14 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R14-import-rules.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r14-import-rules` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
