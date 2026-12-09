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
- Deploy key for `stable` and `release/next`. GitHub does not let the workflow's own token
  move a branch to a commit with changed `.github/workflows/` files, and a push with that
  token starts CI on the release PR only after a manual "Approve and run". So the workflow
  pushes `stable` and `release/next` with a deploy key. Without it, the release PR is still
  pushed with the workflow's token (a warning in the run), and the last step "Move stable
  to the latest release" fails.
  1. Create a key pair without passphrase, in a folder outside the repository:
     `ssh-keygen -t ed25519 -N "" -C "bookforge stable" -f stable_deploy_key`
  2. Settings › Deploy keys › Add deploy key: title `stable`, paste `stable_deploy_key.pub`,
     tick **Allow write access**.
  3. Settings › Secrets and variables › Actions › New repository secret: name
     `STABLE_DEPLOY_KEY`, paste the whole content of `stable_deploy_key` (private key).
  4. Delete both files. Actions › Release › Run workflow; the last step should be green.
- Branch `stable` has no branch protection or ruleset that blocks the deploy key.
- Because `release/next` is pushed with the deploy key, CI and the "Release label" check
  run on every update of the release PR without "Approve and run". A new release PR is
  opened with the workflow's token after its first push, so the checks of that first
  version may still wait for "Approve and run"; every later update runs them on its own.
