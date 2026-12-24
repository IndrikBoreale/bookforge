#!/usr/bin/env python3
"""Versioning and releases for BookForge. Rules and way back: docs/releasing.md.

Every PR carries one `release:*` label (major, minor, patch, none). The next version is the
last `v*` tag, bumped by the highest label merged since. The release workflow
(.github/workflows/release.yml) keeps it on `release/next` as a release PR. Once that is
merged and CI on `main` is green, the workflow tags the version.

Usage:
  release.py decide <commit>       print what a release run would do; changes nothing
  release.py publish <commit>      do it (release workflow only)
  release.py only-release <base> <head>
                                   fail unless head adds nothing but a release to base
  release.py prepare [--dry-run]   write (or print) the next version and changelog section
  release.py notes <version>       print the changelog section of a version
  release.py check                 fail unless all version and lock files agree

Needs `git` and, for `decide`, `publish` and `prepare`, an authenticated `gh` (GH_TOKEN in
Actions). Stdlib only.
"""

from __future__ import annotations

import os
import re
import shlex
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from release_base import (
    CHANGELOG,
    MARKER,
    RELEASE_BRANCH,
    SECTIONS,
    UNFINISHED,
    VERSION_FILES,
    State,
    Tag,
    changelog,
    execute,
    features_at,
    generated_list_only,
    last_tags,
    merged_prs,
    next_release,
    notes,
    parse,
    read_file,
    read_state,
    run,
    show,
    version_at,
    versions_in,
    with_version,
    write_release,
)


@dataclass
class Plan:
    refused: str = ""
    tags: list[Tag] = field(default_factory=list)
    github_releases: list[Tag] = field(default_factory=list)
    release: tuple[str, str] | None = None  # next version and its changelog section
    pr: str = "keep"  # or "rebuild", "close"
    why: str = ""  # reason for `pr`
    stable: str = ""  # the commit stable moves to


def next_tags(state: State) -> list[Tag]:
    """The first green commit of every untagged version, up to the tested commit. Not just the
    tested one: CI or the release run of the release commit itself may have failed or been
    dropped. A commit whose CI is still running is not passed over: its own run comes later."""
    reached = state.main[state.main.index(state.commit) :]
    tags: list[Tag] = []
    for tag in state.untagged:
        if tag.version in [done.version for done in tags]:
            continue
        if tag.sha not in reached or state.ci[tag.sha] in UNFINISHED:
            break
        if state.ci[tag.sha] == "success":
            tags.append(tag)
    return tags


def decide(state: State) -> Plan:
    """What a release run does. Every rule is here; it reads and changes nothing."""
    if state.commit not in state.main:
        return Plan(refused="the commit is not on main")
    if state.ci[state.commit] != "success":
        return Plan(refused=f"CI for the push of this commit to main: {state.ci[state.commit]}")
    plan = Plan()
    plan.tags = next_tags(state)
    tags = [*state.tags, *plan.tags]
    # Also for a tag from an earlier run that failed before it created the GitHub Release.
    recent = [*state.tags[-1:], *plan.tags]
    plan.github_releases = [tag for tag in recent if tag.name not in state.github_releases]
    if tags and tags[-1].sha != state.stable:
        plan.stable = tags[-1].sha
    # The release PR is always built from the newest commit, whichever commit started this run:
    # the run of the newest one may have been too early, while a version waited for its tag.
    waiting = [tag for tag in state.untagged if not tags or tag.version > tags[-1].version]
    if waiting:
        plan.why = f"{waiting[0].name} has no tag yet, so the next version is not known"
        return plan
    if state.ci[state.main[0]] != "success":
        plan.why = f"CI of the newest commit on main: {state.ci[state.main[0]]}"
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
    elif state.branch_features != state.features:
        plan.why = "the README Features list changes"
    elif not state.merges_cleanly:
        plan.why = "it no longer merges cleanly"
    else:
        plan.pr, plan.why = "keep", "up to date"
    return plan


def perform(dry_run: bool, *cmd: str) -> None:
    """Runs a command that changes something. A dry run only prints it."""
    print(f"+ {shlex.join(cmd)}", flush=True)
    if not dry_run:
        execute(cmd)


def text_file(name: str, text: str) -> str:
    path = Path(tempfile.gettempdir()) / name
    path.write_text(text, "utf-8", newline="\n")
    return path.as_posix()


def push_release_pr(plan: Plan, state: State, key: str, dry_run: bool) -> bool:
    assert plan.release
    version, section = plan.release
    title = f"Release v{version}"

    def push() -> bool:
        print("  (check that the commit adds nothing but the release)", flush=True)
        if not dry_run and cmd_only_release(state.main[0], "HEAD") != 0:
            print("::error::Release PR not pushed: it would change more than the release.")
            return False
        target = f"HEAD:refs/heads/{RELEASE_BRANCH}"
        perform(dry_run, "git", "push", "--force", key or "origin", target)
        return True

    perform(dry_run, "git", "switch", "--detach", state.main[0])
    print(f"  (write version {version} and its changelog section)", flush=True)
    if not dry_run:
        write_release(version, section, state.features)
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
    done = carry_out(plan, state, dry_run)
    if dry_run and "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"act={str(act).lower()}\n")
    return 0 if done else 1


def new_version_only(path: str, base: str, head: str, version: str, *_: object) -> bool:
    """A check for RELEASE_FILES: head is base with the new version."""
    return with_version(path, base, version) == head


def new_section_only(path: str, base: str, head: str, version: str, *_: object) -> bool:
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


# What a release changes: path -> check(path, base text, head text, new version, Features list).
RELEASE_FILES = {
    **dict.fromkeys(VERSION_FILES, new_version_only),
    CHANGELOG: new_section_only,
    "README.md": generated_list_only,
}


def release_problem(old: dict[str, str], new: dict[str, str], features: str = "") -> str:
    """What the new texts of RELEASE_FILES change besides adding a release, or ""."""
    path = next(iter(VERSION_FILES))
    before, version = (versions_in(path, texts[path])[0] for texts in (old, new))
    if "missing" in (before, version) or parse(version) <= parse(before):
        return "the version is not higher"
    for path, check in RELEASE_FILES.items():
        if not check(path, old[path], new[path], version, features):
            return path
    return ""


def foreign_path(diff: str) -> str:
    """The first path of `git diff --raw -z` that is no modified file of a release, or ""."""
    fields = diff.split("\0")
    # ":<old mode> <new mode> <old id> <new id> <status>", then the path.
    for meta, path in zip(fields[::2], fields[1::2], strict=False):
        if path not in RELEASE_FILES or not re.fullmatch(r":(\d+) \1 \S+ \S+ M", meta):
            return path
    return ""


def cmd_only_release(base: str, head: str) -> int:
    # From the merge base: a release PR may be behind main or have main merged into it.
    # The Features list, though, is that of `base` itself: CI passes the commit of main.
    features = features_at(base)
    base = run("git", "merge-base", base, head).strip()
    diff = run("git", "diff", "--raw", "--no-renames", "-z", base, head)
    if path := foreign_path(diff):
        print(f"not only a release: {path}")
        return 1
    old, new = ({path: show(ref, path) for path in RELEASE_FILES} for ref in (base, head))
    if problem := release_problem(old, new, features):
        print(f"not only a release: {problem}")
        return 1
    print(f"only the release {version_at(head)}")
    return 0


def cmd_prepare(dry_run: bool) -> int:
    release = next_release(last_tags(), merged_prs(), changelog())
    print(release[0] if release else "none")
    if release and dry_run:
        print(f"\n{release[1]}")
    elif release:
        write_release(*release, features_at("HEAD"))
    return 0


def cmd_check() -> int:
    found = [
        (version, path) for path in VERSION_FILES for version in versions_in(path, read_file(path))
    ]
    if len({version for version, _ in found}) != 1:
        for version, path in found:
            print(f"{version:>10}  {path}")
        print("version files disagree")
        return 1
    print(f"all version and lock files at {found[0][0]}")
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
