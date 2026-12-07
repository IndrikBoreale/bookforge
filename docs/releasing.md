# Versioning and releases

BookForge uses semantic versioning (`MAJOR.MINOR.PATCH`). The version is the same in
`backend/pyproject.toml`, `backend/app/__init__.py`, `finetune/pyproject.toml` and
`frontend/package.json` (checked by `backend/tests/test_version.py`). The backend reports it
at `/api/health`, and every backup records it as `app_version`.

## Release labels
Every PR declares how it changes the version with exactly one label. The `Release label`
check fails without one. Set it when creating the PR (`gh pr create --label ...`); a label
added within two minutes of opening still passes, and a re-run reads the current labels.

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

## The release PR
`.github/workflows/release.yml` runs after every merge into `main`. It calls
`scripts/release.py prepare`, which reads the labels of all PRs merged since the last `v*`
tag, takes the highest one and bumps the version (major: `2.0.0`, minor: `1.3.0`, patch:
`1.2.1`). It writes the version files, the lock files and a new `CHANGELOG.md` section, and
keeps one open PR **"Release vX.Y.Z"** on branch `release/next` up to date. If only
`release:none` PRs were merged, there is no release PR.

To release, the owner merges the release PR. The workflow then tags `vX.Y.Z` on `main`,
publishes a GitHub Release with the changelog section as notes and moves branch `stable` to
the tag. Like every PR, only the owner merges it; it is never merged automatically.

## What users get
Users install and update from releases only: `git clone -b stable` plus `git pull`, or the
**Source code (zip)** of the latest GitHub Release ([setup.md](setup.md)). A merge into
`main` reaches nobody until the next release PR is merged. So `main` may hold half of a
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

## Commands
- `python scripts/release.py prepare --dry-run`: shows the next version and its changelog
  section without writing anything (needs `gh` signed in).
- `python scripts/release.py check`: verifies that all version files agree.
- `python scripts/release.py notes 1.0.0`: prints a version's changelog section.

## One-time setup
- Labels `release:major`, `release:minor`, `release:patch`, `release:none` exist in the
  repository.
- Settings › Actions › General › Workflow permissions: "Allow GitHub Actions to create and
  approve pull requests" is on, otherwise the workflow cannot open the release PR.
- Branch `stable` has no branch protection or ruleset that blocks GitHub Actions, otherwise
  the workflow cannot move it. The first workflow run after this setup creates it at the
  latest `v*` tag (or run the workflow by hand: Actions › Release › Run workflow).
- The release PR is opened with the workflow's token, so CI does not run on it. It only
  changes version numbers, lock files and `CHANGELOG.md`; the merge into `main` runs CI.
