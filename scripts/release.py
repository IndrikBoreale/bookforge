#!/usr/bin/env python3
"""Versioning and releases for BookForge. Rules and way back: docs/releasing.md.

Every PR carries one `release:*` label (major, minor, patch, none). The next version is the
last `v*` tag, bumped by the highest label merged since. The release workflow
(.github/workflows/release.yml) keeps it on `release/next` as a release PR. Once that is
merged and CI on `main` is green, the workflow tags the version.

Usage:
  release.py decide <commit>       print what a release run would do; changes nothing
  release.py draft <commit>        prepare the release PR's files (release workflow only)
  release.py publish <commit>      write to GitHub (release workflow only)
  release.py only-release <base> <head>
                                   fail unless head adds nothing but a release to base
  release.py prepare [--dry-run]   write (or print) the next version and changelog section
  release.py notes <version>       print the changelog section of a version
  release.py check                 fail unless all version files agree

Needs `git` and, for `decide`, `publish` and `prepare`, an authenticated `gh` (GH_TOKEN in
Actions). Stdlib only.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from release_base import (
    CHANGELOG,
    MARKER,
    RELEASE_BRANCH,
    SECTIONS,
    VERSION_FILES,
    State,
    Tag,
    changelog,
    current_version,
    execute,
    file_versions,
    last_tags,
    merged_prs,
    next_release,
    notes,
    parse,
    read_state,
    run,
    show,
    version_at,
    write_release,
)

# The version of our own package in the lock files, same pattern form.
LOCK_FILES = {
    "backend/uv.lock": [
        r'^(\[\[package\]\]\nname = "bookforge-backend"\nversion = ")([^"]+)'
        r'("\nsource = \{ (?:virtual|editable) = "\." \})'
    ],
    "frontend/package-lock.json": [
        r'^(  "version": ")([^"]+)(")',
        r'^(    "": \{\n      "name": "[^"]+",\n      "version": ")([^"]+)(")',
    ],
}


@dataclass
class Plan:
    refused: str = ""
    tags: list[Tag] = field(default_factory=list)
    github_releases: list[Tag] = field(default_factory=list)
    release: tuple[str, str] | None = None  # next version and its changelog section
    pr: str = "keep"  # or "rebuild", "close"
    why: str = ""  # reason for `pr`
    stable: str = ""  # the commit stable moves to


def decide(state: State) -> Plan:
    """What a release run does. Every rule is here; it reads and changes nothing."""
    if state.commit not in state.main:
        return Plan(refused="the commit is not on main")
    if state.ci[state.commit] != "success":
        return Plan(refused=f"CI for the push of this commit to main: {state.ci[state.commit]}")
    plan = Plan()
    # The first green commit of every untagged version, not just the tested commit: the CI or
    # the release run of the release commit itself may have failed or been dropped.
    for tag in state.untagged:
        if state.ci[tag.sha] == "success" and tag.version not in [t.version for t in plan.tags]:
            plan.tags.append(tag)
    tags = [*state.tags, *plan.tags]
    # Also for a tag from an earlier run that failed before it created the GitHub Release.
    recent = [*state.tags[-1:], *plan.tags]
    plan.github_releases = [tag for tag in recent if tag.name not in state.github_releases]
    if tags and tags[-1].sha != state.stable:
        plan.stable = tags[-1].sha
    if state.commit != state.main[0]:
        plan.why = "main has a newer commit, whose own run looks after it"
        return plan
    plan.release = next_release(tags, state.prs, state.changelog)
    if plan.release is None:
        plan.pr, plan.why = "close" if state.open_pr else "keep", "nothing to release"
        return plan
    version, section = plan.release
    plan.pr = "rebuild"
    if not state.open_pr:
        plan.why = "there is none"
    elif state.branch[0] != version or state.open_pr["title"] != f"Release v{version}":
        plan.why = "the version changes"
    elif notes(*state.branch) != notes(version, section):
        plan.why = "the changelog section changes"
    elif not state.merges_cleanly:
        plan.why = "it no longer merges cleanly"
    else:
        plan.pr, plan.why = "keep", "up to date"
    return plan


def perform(dry_run: bool, *cmd: str, cwd: str = ".") -> None:
    """Runs a command that changes something. A dry run only prints it."""
    print(f"+ {shlex.join(cmd)}" + (f"  (in {cwd})" if cwd != "." else ""), flush=True)
    if not dry_run:
        execute(cmd, cwd)


def text_file(name: str, text: str) -> str:
    path = Path(tempfile.gettempdir()) / name
    path.write_text(text, "utf-8", newline="\n")
    return path.as_posix()


def draft(commit: str, version: str, section: str, dry_run: bool) -> None:
    """Prepares the files of the release PR. Needs no token and no deploy key."""
    perform(dry_run, "git", "switch", "--detach", commit)
    print(f"  (write version {version} and its changelog section)", flush=True)
    if not dry_run:
        write_release(version, section)
    perform(dry_run, "uv", "lock", cwd="backend")
    npm = ["--package-lock-only", "--ignore-scripts", "--no-audit", "--no-fund"]
    perform(dry_run, "npm", "install", *npm, cwd="frontend")


def is_drafted(commit: str, version: str, section: str) -> bool:
    """Whether the working tree holds the draft of exactly this release on this commit."""
    return (
        run("git", "rev-parse", "HEAD").strip() == commit
        and current_version() == version
        and notes(version, changelog()) == notes(version, section)
    )


def push_release_pr(plan: Plan, state: State, key: str, dry_run: bool) -> bool:
    assert plan.release
    version, section = plan.release
    title = f"Release v{version}"

    def push() -> bool:
        print("  (check that the commit adds nothing but the release)", flush=True)
        if not dry_run and cmd_only_release(state.commit, "HEAD") != 0:
            print("::error::Release PR not pushed: it would change more than the release.")
            return False
        target = f"HEAD:refs/heads/{RELEASE_BRANCH}"
        perform(dry_run, "git", "push", "--force", key or "origin", target)
        return True

    if not dry_run and not is_drafted(state.commit, version, section):
        print("::error::Release PR not pushed: the plan changed meanwhile. Run this again.")
        return False
    mail = "41898282+github-actions[bot]@users.noreply.github.com"
    bot = ["-c", "user.name=github-actions[bot]", "-c", f"user.email={mail}"]
    perform(dry_run, "git", *bot, "commit", "-m", title, "--", *RELEASE_FILES)
    if not push():
        return False
    merging = (
        f"Merging this PR tags `v{version}` and publishes a GitHub Release once CI on `main` is "
        "green. Only the owner merges it."
    )
    body = text_file("body.md", f"{notes(version, section)}\n\n---\n{merging}\n")
    if state.open_pr:
        number = str(state.open_pr["number"])
        perform(dry_run, "gh", "pr", "edit", number, "--title", title, "--body-file", body)
        return True
    new = ["--base", "main", "--head", RELEASE_BRANCH, "--label", "release:none"]
    perform(dry_run, "gh", "pr", "create", *new, "--title", title, "--body-file", body)
    if not key:
        return True
    # GitHub holds back the checks of a PR that the workflow's token opened ("Approve and
    # run"), but not those of a push with the deploy key: replace the commit by an equal one.
    why = "Pushed again after opening the PR, so that its checks start."
    perform(dry_run, "git", *bot, "commit", "--amend", "--only", "-m", title, "-m", why)
    return push()


def carry_out(plan: Plan, state: State, dry_run: bool) -> bool:
    """Writes to GitHub what the plan says. A dry run only prints the commands."""
    # Without the deploy key (docs/releasing.md, One-time setup) the workflow's token pushes.
    key = "$DEPLOY_REMOTE" if dry_run else os.environ.get("DEPLOY_REMOTE", "")
    # The token may not tag a commit whose workflow files differ from the newest ones.
    for tag in plan.tags if key else []:
        perform(dry_run, "git", "push", key, f"{tag.sha}:refs/tags/{tag.name}")
    for tag in plan.github_releases:
        target = ["--target", tag.sha] if tag in plan.tags and not key else ["--verify-tag"]
        body = text_file("notes.md", notes(tag.name[1:], changelog(tag.sha)))
        options = [*target, "--title", tag.name, "--notes-file", body]
        perform(dry_run, "gh", "release", "create", tag.name, *options)

    done = True
    if plan.pr == "close" and state.open_pr:
        options = ["--delete-branch", "--comment", "Nothing left to release."]
        perform(dry_run, "gh", "pr", "close", str(state.open_pr["number"]), *options)
    elif plan.pr == "rebuild":
        done = push_release_pr(plan, state, key, dry_run)

    # Last, so a missing key never blocks the release PR. No --force: if stable ever diverges
    # from the tags, this fails loudly instead of overwriting it.
    if plan.stable and not key:
        print(
            "::error::Secret STABLE_DEPLOY_KEY is missing, so stable was not moved. "
            "See docs/releasing.md (One-time setup)."
        )
        return False
    if plan.stable:
        perform(dry_run, "git", "push", key, f"{plan.stable}:refs/heads/stable")
    return done


def cmd_release(commit: str, dry_run: bool) -> int:
    state = read_state(commit)
    plan = decide(state)
    print(f"commit {state.commit}, CI {state.ci[state.commit]}, main at {state.main[0]}")
    if plan.refused:
        print(f"::error::Refused: {plan.refused}")
        return 1
    for tag in plan.tags:
        print(f"tag: {tag.name} at {tag.sha}")
    if not plan.tags:
        print("tag: none, no untagged release")
    print(f"release PR: {plan.pr} ({plan.why})")
    if plan.release:
        print(f"next version: {plan.release[0]}\n\n{plan.release[1]}")
    act = bool(plan.tags or plan.github_releases or plan.stable or plan.pr != "keep")
    print("Commands" + (" (dry run, not executed)" if dry_run else "") + ("" if act else ": none"))
    rebuild = plan.release if plan.pr == "rebuild" else None
    if dry_run and rebuild:
        draft(state.commit, *rebuild, dry_run=True)
    done = carry_out(plan, state, dry_run)
    if dry_run and "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"act={json.dumps(act)}\n")
            output.write(f"release={json.dumps(rebuild) if rebuild else ''}\n")
    return 0 if done else 1


def new_version_only(*patterns: str) -> Callable[[str, str, str], bool]:
    """A check for RELEASE_FILES: head is base with the new version at every pattern."""

    def check(base: str, head: str, version: str) -> bool:
        for pattern in patterns:
            base, count = re.subn(
                pattern, rf"\g<1>{version}\g<3>", base, count=1, flags=re.MULTILINE
            )
            if not count:
                return False
        return base == head

    return check


def new_section_only(base: str, head: str, version: str) -> bool:
    """A check for RELEASE_FILES: head is base with one new section right after the marker."""
    before, marker, after = base.partition(MARKER)
    before += marker
    if not marker or not head.startswith(before) or not head[len(before) :].endswith(after):
        return False
    section = head[len(before) : len(head) - len(after)]
    headings = "|".join(heading for _, heading in SECTIONS)
    title = rf"\n\n## {re.escape(version)} \(\d{{4}}-\d\d-\d\d\)\n"
    lines = rf"(?:\n(?:### (?:{headings})|- [^\r\n]+ \(PR #\d+\))?)+"
    return bool(re.fullmatch(title + lines, section))


# What a release changes: path -> check(base text, head text, new version).
RELEASE_FILES = {
    **{path: new_version_only(pattern) for path, pattern in VERSION_FILES},
    **{path: new_version_only(*patterns) for path, patterns in LOCK_FILES.items()},
    CHANGELOG: new_section_only,
}


def cmd_only_release(base: str, head: str) -> int:
    # From the merge base: a release PR may be behind main or have main merged into it.
    base = run("git", "merge-base", base, head).strip()
    raw = run("git", "diff", "--raw", "--no-renames", "-z", base, head).split("\0")
    # ":<old mode> <new mode> <old id> <new id> <status>", then the path.
    for meta, path in zip(raw[::2], raw[1::2], strict=False):
        if path not in RELEASE_FILES or not re.fullmatch(r":(\d+) \1 \S+ \S+ M", meta):
            print(f"not only a release: {path}")
            return 1
    version = version_at(head)
    if parse(version) <= parse(version_at(base)):
        print("not only a release: the version is not higher")
        return 1
    for path, check in RELEASE_FILES.items():
        if not check(show(base, path), show(head, path), version):
            print(f"not only a release: {path}")
            return 1
    print(f"only the release {version}")
    return 0


def cmd_prepare(dry_run: bool) -> int:
    release = next_release(last_tags(), merged_prs(), changelog())
    print(release[0] if release else "none")
    if release and dry_run:
        print(f"\n{release[1]}")
    elif release:
        write_release(*release)
    return 0


def cmd_check() -> int:
    found = file_versions()
    if len(set(found.values())) != 1:
        for path, version in found.items():
            print(f"{version:>10}  {path}")
        print("version files disagree")
        return 1
    print(f"all version files at {current_version()}")
    return 0


def main(argv: list[str]) -> int:
    if not argv or argv[0] in {"-h", "--help"}:
        print(__doc__)
        return 0
    command, rest = argv[0], argv[1:]
    if command == "prepare":
        return cmd_prepare(dry_run="--dry-run" in rest)
    if command in {"decide", "publish"} and len(rest) == 1:
        return cmd_release(rest[0], dry_run=command == "decide")
    if command == "draft" and len(rest) == 1:
        # [version, section] as `decide` printed them to GITHUB_OUTPUT.
        draft(rest[0], *json.loads(os.environ["RELEASE"]), dry_run=False)
        return 0
    if command == "only-release" and len(rest) == 2:
        return cmd_only_release(*rest)
    if command == "notes" and len(rest) == 1:
        print(notes(rest[0], changelog()))
        return 0
    if command == "check":
        return cmd_check()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
