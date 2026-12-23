# R09: Test main completely and release only green commits

- **Model:** Opus, high. Reason: release path with write access and a key.
- **Branch:** `claude/refactor-r09-green-main-release` · **PR title:** `[R09] Test main completely and release only green commits` · **Label:** `release:none` · **PRs:** one
- **Depends on:** R08

## Goal and reason
Three gaps must be closed before the owner can switch off the rule that branches must be up to date: a quick second merge cancels the CI run of the first on `main`; `release.yml` tags a release on the push, before CI has a result; and `scripts/release.py` counts PRs by the time of the last tag, so a PR merged between building and merging the release PR would never appear in a changelog.

## Files
Only this package:
- `scripts/release.py`
- `backend/tests/test_release_script.py` (new)

Shared with other packages (never at the same time):
- `.github/workflows/ci.yml` (R08)
- `.github/workflows/release.yml`, `docs/releasing.md`, `scripts/release.py` and its test (R10)

## Steps
1. `ci.yml`: cancel older runs only for pull requests. On `main` each commit has its own group and always runs to the end.
2. `release.py`, new command `decide`: put every decision into one function without side effects. Input: the commit, the tip of `main`, the CI result of the commit, the versions and tags. Output: tag or not, rebuild the release PR or not, and the reason. The workflow only carries out the result. A commit that is not on `main` or has no completely green CI run from a **push** to `main` never gives a tag.
3. `release.yml`, automatic: start through `workflow_run` when `CI` has completed. Continue only for a successful run with `event == push` in this repository; check this explicitly, because a fork can also have a branch called `main`. Work on `head_sha` of that run.
4. Tag: only the tested commit. If the release commit was red, the next green commit with the same untagged version gets the tag. GitHub keeps only one waiting run per concurrency group, so with quick merges the run of a release commit can be dropped: each run therefore also looks for an earlier untagged release commit that is green and tags that one first.
5. Rebuild the release PR only if the tested commit is still the tip of `main`, and only if the version or the changelog section (without its date) changes, or the release branch no longer merges cleanly.
6. `release.py`: consider PRs merged since the tag before the last one and leave out those already named as `(PR #n)` in `CHANGELOG.md`.
7. Manual release for emergencies: `workflow_dispatch` with the inputs `commit` and `dry_run` (default: true). It uses the same `decide` and therefore also needs a completely green run for the commit. There is no input that skips this check.
8. Dry run: prints the decision, the version, the changelog section and every command it would run. It creates no tag, release, branch or PR, does not move `stable` and never loads the deploy key: put the writing steps into a job of their own that is skipped in a dry run, and give the dry-run job read permissions only.
9. Light check of the release PR: new command `release.py only-release <base> <head>`. It succeeds only if the difference consists of the version in the three version files, the version of the own package in the two lock files, and one new section in `CHANGELOG.md`. It compares the content of the lines, not just the file names. `ci.yml` runs it for PRs from `release/next` of this repository; if it succeeds, a small job runs (`release.py check`, `uv lock --check`, `test_version.py`, `test_docs.py`) and the others are skipped. For anything else, and if the check itself fails, the full suite runs. `ci-ok` stays the required check.
10. Tests in `test_release_script.py`, with a temporary git repository and fixed PR lists: normal release; late PR; only `release:none`; first release; **two merges in quick succession** (the first run finishes after the second: no rebuild from the old commit, a release commit among them is still tagged, also if its own run was dropped); **red run on `main`** (no tag, no rebuild; the next green commit gets the tag); cancelled and missing run; commit not on `main`; manual release of a red commit is refused. For `only-release`: a valid release PR, an extra file, another dependency version in a lock file, a changed old changelog entry.
11. Way back in `docs/releasing.md`, section "If a release goes wrong", with exact commands: a missing tag (manual release), a release PR that is not updated, a wrong release (`stable` never moves back; publish a corrected patch release), and returning to the old flow (first switch the up-to-date rule on again, then revert the PR). Also describe the new order and what to do when `main` is red: no merges until it is fixed or reverted.
12. Trial before the merge: `gh workflow run release.yml --ref claude/refactor-r09-green-main-release -f commit=<sha> -f dry_run=true`, once with the green tip of `main` and once with a commit of `main` whose run was cancelled. The first must print the full plan, the second must refuse. Compare tags, releases, `release/next` and `stable` before and after; nothing may have changed. Put both runs into the PR.
13. Describe the check after the merge in the PR. `workflow_run` works only once the file is on `main`, so the main session does this with the owner: a dry run on `main`, two PRs merged within a minute (both CI runs must finish and only the second rebuilds the release PR), then one real release. A red `main` is not created on purpose; the tests and the refused trial cover it.

## Acceptance
- `cd backend && uv run pytest tests/test_release_script.py tests/test_version.py tests/test_docs.py -q`
- `python scripts/release.py prepare --dry-run` prints the same version as the open release PR, or the report explains the difference.
- Both trials are linked in the PR, and tags, releases and branches are unchanged.
- No secret is available to a run that a pull request started, nor to a dry run.
- `scripts/check` is green.

## Risks and way back
Risk: a release is not tagged or `stable` is not moved. The dry run, the manual release and the described way back cover that. The owner changes the ruleset only after the check after the merge, including one complete release. Way back: section "If a release goes wrong"; it must work without this package's automatic part.

## Start prompt
> You implement package R09 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R09-green-main-release.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r09-green-main-release` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
