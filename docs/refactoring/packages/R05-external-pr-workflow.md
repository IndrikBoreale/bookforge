# R05: Remove the workflow for external pull requests

- **Model:** Sonnet, medium. Reason: clearly described, no logic.
- **Branch:** `claude/refactor-r05-external-pr-workflow` · **PR title:** `[R05] Remove the workflow for external pull requests` · **Label:** `release:none` · **PRs:** one
- **Depends on:** R00

## Goal and reason
`.github/workflows/close-external-prs.yml` has failed at every start since 2026-12-04, 103 times. The run page says: "GitHub restricts `pull_request_target` on public repositories by default." It is also no longer needed: the repository setting `pull_request_creation_policy` is `collaborators_only`, so nobody else can open a PR, and the owner is the only collaborator. Removing it is safer than allowing `pull_request_target`, which runs with a write token.

## Files
Only this package:
- `.github/workflows/close-external-prs.yml` (delete)
- `CONTRIBUTING.md`

Shared with other packages (never at the same time):
- `scripts/check.py` (one entry in `DOC_HINTS`; R08)

## Steps
1. Check the setting: `gh api repos/IndrikBoreale/bookforge --jq .pull_request_creation_policy` must print `collaborators_only`. If not, stop and report.
2. Delete the workflow and its path in `DOC_HINTS` of `scripts/check.py`; keep the hint for issue templates.
3. Change the sentence in `CONTRIBUTING.md`: pull requests can only be opened by the owner. Keep the reason.
4. Search for other mentions with `git grep -n "close-external"`.
5. Name the setting in the PR summary so that the owner can check it before merging: repository **Settings, General, Features, Pull requests: "Collaborators only"** (API field `pull_request_creation_policy`), with the value read in step 1.

## Acceptance
- `git grep -n "close-external" -- .` finds only `docs/refactoring/`.
- `cd backend && uv run pytest tests/test_docs.py -q`
- No run "Close external pull requests" appears for this PR.
- `scripts/check` is green.

## Risks and way back
Risk: if the setting is ever changed, external PRs stay open until closed by hand; they still cannot be merged by others, and their CI needs approval. Way back: revert the PR and allow the trigger in an Actions policy.

## Start prompt
> You implement package R05 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R05-external-pr-workflow.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r05-external-pr-workflow` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
