# R03: Keep marketing edits made while Claude writes

- **Model:** Sonnet, medium. Reason: small, with an example in the same package.
- **Branch:** `claude/refactor-r03-marketing-overwrite` · **PR title:** `[R03] Keep marketing edits made while Claude writes` · **Label:** `release:patch` · **PRs:** one
- **Depends on:** R00

## Goal and reason
`generate` in `backend/app/marketing/service.py:332` reads the stored texts, calls Claude and saves that old copy at line 367. Everything edited or renamed during the call is lost. `marketing/creative.py` already reads the texts again after its call.

## Files
Only this package:
- `backend/app/marketing/service.py`
- `backend/tests/test_marketing.py`

Shared with other packages (never at the same time):
- none

## Steps
1. Write a test whose fake Claude changes another field (for example the author bio) during the call. After `generate` both the edit and the generated field must be stored. Show that it fails.
2. Read the stored texts again after the call and set only the generated fields on them. Keep the first copy only for the prompt.
3. If the author edited exactly the requested field meanwhile, the generated text wins, as today. Say so in the PR.

## Acceptance
- `cd backend && uv run pytest tests/test_marketing.py tests/test_marketing_creative.py -q`
- The report shows the failing run before the fix.
- `scripts/check` is green.

## Risks and way back
Risk: low, one function. Way back: revert the PR.

## Start prompt
> You implement package R03 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R03-marketing-overwrite.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r03-marketing-overwrite` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
