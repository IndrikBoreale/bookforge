# Versioning and releases

BookForge uses semantic versioning (`MAJOR.MINOR.PATCH`). The version is the same in
`backend/pyproject.toml`, `finetune/pyproject.toml` and `frontend/package.json` (checked by
`backend/tests/test_version.py`); `backend/app/__init__.py` reads it from
`backend/pyproject.toml` instead of holding a copy. The backend reports it
at `/api/health`, and every backup records it as `app_version`.

## Release labels
Every PR declares how it changes the version with exactly one label. Set it when creating
the PR (`gh pr create --label ...`). The `Release label` workflow
(`.github/workflows/release-label.yml`) checks it but never fails, because a red run would
wake Auto-fix for a PR without any code fault:
- A PR without a label that only changes docs, tests, CI, check scripts or `.claude/` gets
  `release:none` automatically.
- Any other PR without exactly one label gets a comment and a **pending** commit status
  "Release label"; it turns green once the label is set. A label added within two minutes
  of opening counts, and a re-run reads the current labels.
- An unlabeled PR merged anyway counts as a patch and is listed under "Other changes".

| Label | When | Examples |
|---|---|---|
| `release:major` | The user has to act or loses something: backups or data from older versions no longer load, a migration cannot be undone, setup or start scripts change, a feature is removed. | New backup format without import of the old one; new required `.env` setting |
| `release:minor` | New feature, milestone or setting that works without the user doing anything. | A new tab, a new export option |
| `release:patch` | Bug fix or small correction of existing behaviour. | Wrong word count, broken button, UI text fix |
| `release:none` | Nothing the user notices: docs, CI, tests, refactors, mechanical PRs. Not listed in the changelog. | Splitting a file, README update |

When in doubt between two labels, take the higher one. A PR never edits the version files or
`CHANGELOG.md` itself; parallel PRs would conflict, and the merge order decides the number.

Dependabot PRs (`.github/dependabot.yml`: backend, frontend, GitHub Actions; weekly) open
with `release:none`. Before merging, switch to `release:patch` if the update fixes a security
alert or changes something users notice.

## Review gate
The `Review gate` workflow (`.github/workflows/review-gate.yml`) sets the commit status
"Review". It stays **pending**, never red, while a PR that needs an independent review does not
have the label `reviewed`. `scripts/review_gate.py` decides what needs one: new features
(`release:minor`, `release:major`), migrations, the release flow and the gate itself, and, unless
the PR has `release:none`, the paths for backups, deleting, chapter texts and approval, settings,
paid Claude calls and unsaved input. It is a safety net, not the rule: `CLAUDE.md` also asks for a
review where no path shows it. A Dependabot PR that updates an action in the release or review
workflows waits, too; the owner checks it and sets the label. The label is set once the review and its corrections are done; it stays when more
is pushed. The owner can set it to waive a review.

The status blocks a merge only while the ruleset requires it (see "One-time setup").

## From a merge to a release
1. **CI on `main`:** every push to `main` runs the full suite to the end. Runs on `main` are
   never cancelled; only pull requests cancel their older runs.
2. **Release run:** when that run is completely green, `.github/workflows/release.yml` starts
   for its commit. After a red, cancelled or missing run it does nothing.
3. **Tag:** if the commit holds a version that has no tag yet (a merged release PR), the run
   tags it and publishes a GitHub Release with the changelog section as notes. While CI of an
   earlier commit with the same version is still running, it waits for that commit's own run.
   If CI of the release commit ended red or cancelled, the next green commit gets the tag.
4. **Release PR:** the run updates the PR **"Release vX.Y.Z"** on branch `release/next`,
   always from the newest commit of `main` and only if that one is green. It rebuilds the PR
   only if the version, the changelog section or the README's Features list changes, or if
   the PR no longer merges cleanly. While a version still waits for its tag, it leaves the PR alone, because the next
   version depends on the last tag.
5. **`stable`** moves to the latest tag.

The next version is the last `v*` tag, bumped by the highest label of the PRs merged since
(major: `2.0.0`, minor: `1.3.0`, patch: `1.2.1`). A PR merged between the last update and the
merge of a release PR is in the next release: the script leaves out only PRs that
`CHANGELOG.md` already names as `(PR #n)`. If only `release:none` PRs were merged, there is
no release PR.

To release, the owner merges the release PR; like every PR it is never merged automatically.
The tag and the GitHub Release follow about five minutes later, once CI on `main` is green.

All decisions are in one function, `decide` in `scripts/release.py`; the workflow only
carries them out. The result does not depend on the order in which release runs work: a tag or
GitHub Release that exists is not made again, the release PR always comes from the newest
commit, and `stable` only moves to a higher version.

The script writes the version into the version files and into both lock files itself, and
the README's Features list from the `readme:` comments at the top of the guide pages
(`backend/scripts/readme_features.py`, needs PyYAML). So the list on `main` shows the
features of the last release. A change of a guide page alone makes no release PR. Before it
pushes the release PR, it compares the commit with `main` and stops if it contains anything
but the release.

### Checks of the release PR
CI compares the release PR with `main` by content, using the scripts from `main`. If nothing
but the version in the version and lock files, one new changelog section and the README's
Features list differs, only the small job `release` runs. A changed list must be the one the
script of `main` generates from the guide pages of the current `main`; a changed list from an
older `main` runs the full suite until the release run has rebuilt the PR. So does any other
difference, or an error in the comparison. After the merge, the full suite runs on `main` in
any case.

A PR that leaves `README.md` alone passes the light check even if a `readme:` comment changed on
`main` after the PR was built. The next release run rebuilds it with the new list. If it is
merged before that, the README keeps the old list until the next release.

GitHub holds back the checks of a PR that was opened with the workflow's token until someone
presses "Approve and run". The workflow therefore pushes a new release PR a second time with
the deploy key, which should start the checks without the click. If a release PR still shows
"Approve and run", press it, or press "Update branch" if the PR is behind `main`.

### When `main` is red
Merge nothing else until the cause is fixed or its PR is reverted. No release is made in the
meantime. The fix or the revert is a normal PR; once CI on `main` is green again, the release
run catches up with everything that was left out, including the tag of a merged release PR.
If the failure was not caused by the code (e.g. a network error), re-run the failed jobs of
that CI run instead.

If the release commit turns red only after a later commit was already green, no run is left to
tag the version. The next green merge does it, or the manual release for the later commit
(below).

## What users get
Users install and update from releases only: `git clone -b stable` plus `git pull`, or the
**Source code (zip)** of the latest GitHub Release ([setup.md](setup.md)). A merge into
`main` reaches nobody until the next release PR is merged and tagged. So `main` may hold half of a
feature built in several PRs (`multi-pr` skill); merge the release PR only when no such series
is half-merged.

`stable` is moved only by the release workflow, never by hand or by a PR. It only
fast-forwards; if it ever diverges from the tags, the workflow step fails instead of
overwriting it.

The first release is `1.0.0`; PRs merged before labels existed are listed under "Other
changes".

## Hotfix
1. Fix in a normal PR with `release:patch` and merge it.
2. The release PR updates to the next patch version (or a higher one if features were merged
   since the last release). Merge it.

There are no release branches; `main` is always the next release, and `stable` always the
last one. A hotfix therefore also ships everything else merged since the last release: if a
series is half-merged, finish the series before merging the release PR.

## If a release goes wrong
First look at the plan. This changes nothing and needs `gh` signed in:
```sh
git fetch origin
gh run list --branch main --workflow CI --event push --limit 5
python scripts/release.py decide "$(git rev-parse origin/main)"
```

**Manual release.** Actions › Release › Run workflow, from `main`, or:
```sh
gh workflow run release.yml --ref main -f commit=<sha> -f dry_run=true    # shows the plan
gh workflow run release.yml --ref main -f commit=<sha> -f dry_run=false   # carries it out
```
It follows the same rules as the automatic one: without a completely green CI run for the push
of that commit to `main` it refuses, and no input skips this. `dry_run` is on by default.

- **A tag is missing:** run the manual release for the release commit or any later green
  commit. If CI of that commit was cancelled or failed for no fault of the code, re-run it
  first: `gh run rerun <run id>`.
- **The run fails because the Features list cannot be generated** (for example PyYAML is
  missing on the runner): nothing was written, so fix the generator or the guide page in a
  normal PR, and the run for the next green `main` catches up with the tag and the release PR.
- **The tag exists, but the GitHub Release does not:** every release run adds a missing GitHub
  Release of the latest tag. Run the manual release for the newest commit of `main`.
- **The release PR is not updated:** run the manual release for the newest commit of `main`
  (`git rev-parse origin/main`). Do not repair `release/next` by hand.
- **`stable` was not moved:** the manual release for the newest commit moves it too. If the run
  reports the missing secret, see "One-time setup".
- **A wrong release is out:** never delete or move its tag and never move `stable` back; users
  who already updated could not follow. Undo the cause in a normal PR with `release:patch` and
  merge the next release PR. `-m 1` is right for a merge commit and for a squashed one:
  ```sh
  git fetch origin && git switch -c revert-cause origin/main
  git log --first-parent --oneline -20     # find the commit of the PR
  git revert -m 1 <sha>
  ```
- **The new flow itself is broken** and you want the old one back, which released on every push
  to `main` without waiting for CI:
  1. Settings › Rules › Rulesets › `main-protection` › Require status checks to pass: tick
     **Require branches to be up to date before merging**. This comes first, because the old
     flow does not wait for a green `main`.
  2. Revert the PR that introduced this flow and merge the revert:
     ```sh
     git fetch origin && git switch -c revert-green-releases origin/main
     git revert -m 1 "$(git log origin/main --first-parent --format=%H --fixed-strings --grep='[R09] Test main completely' -n 1)"
     git push -u origin revert-green-releases
     gh pr create --title "Revert to releases on every push" --label release:none
     ```
  3. The merge starts the old workflow, which updates the release PR and `stable`.

## Commands
- `python scripts/release.py decide <commit>`: shows what a release run would do for a commit
  of `main`, with the next version, its changelog section and every command. Changes nothing
  on GitHub (needs `gh` signed in).
- `python scripts/release.py prepare --dry-run`: shows only the next version and its
  changelog section (needs `gh` signed in).
- `python scripts/release.py only-release <base> <head>`: checks that `<head>` adds nothing
  but a release to `<base>`.
- `python scripts/release.py check`: verifies that all version files and lock files agree.
- `python scripts/release.py notes 1.0.0`: prints a version's changelog section.

## One-time setup
- Labels `release:major`, `release:minor`, `release:patch`, `release:none` exist in the
  repository.
- Settings › Actions › General › Workflow permissions: "Allow GitHub Actions to create and
  approve pull requests" is on, otherwise the workflow cannot open the release PR.
- Deploy key for `stable` and `release/next`. GitHub does not let the workflow's own token
  move a branch to a commit with changed `.github/workflows/` files, and a push with that
  token starts CI on the release PR only after a manual "Approve and run". So the workflow
  pushes `stable`, `release/next` and the version tags with a deploy key. Without it, the
  tags and the release PR are still written with the workflow's token (a warning in the run),
  and the run fails at the end, because it cannot move `stable`.
  1. Create a key pair without passphrase, in a folder outside the repository:
     `ssh-keygen -t ed25519 -N "" -C "bookforge stable" -f stable_deploy_key`
  2. Settings › Deploy keys › Add deploy key: title `stable`, paste `stable_deploy_key.pub`,
     tick **Allow write access**.
  3. Settings › Secrets and variables › Actions › New repository secret: name
     `STABLE_DEPLOY_KEY`, paste the whole content of `stable_deploy_key` (private key).
  4. Delete both files. The next release run should be green, without the warning about the
     missing secret.
- Label `reviewed` exists, and Settings › Rules › Rulesets › `main-protection` › Require status
  checks to pass lists `Review` (source: GitHub Actions). It can be picked once the workflow has
  run on a PR. A PR opened before the workflow existed gets the status with its next push or label.
- Branch `stable` has no branch protection or ruleset that blocks the deploy key.
- Because `release/next` is pushed with the deploy key, CI and the "Release label" check
  run on every update of the release PR without "Approve and run". For a newly opened one see
  "Checks of the release PR".
