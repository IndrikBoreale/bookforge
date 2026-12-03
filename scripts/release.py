#!/usr/bin/env python3
"""Versioning for BookForge: computes the next version from PR labels and writes it.

Every PR carries one `release:*` label (major, minor, patch, none). This script reads the
labels of the PRs merged into `main` since the last `v*` tag, bumps the version by the
highest one and writes it to every version file plus a new section in CHANGELOG.md.
The release workflow (.github/workflows/release.yml) puts that on the `release/next` branch
as a release PR; merging it makes the workflow tag the version. Rules: docs/releasing.md.

Usage:
  release.py prepare [--dry-run]   write the next version and changelog section
  release.py status                print "tag <version>" if the files hold an untagged release
  release.py notes <version>       print the changelog section of a version
  release.py check                 fail unless all version files agree

Needs `git` and, for `prepare`, an authenticated `gh` (GH_TOKEN in Actions). Stdlib only.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
RELEASE_BRANCH = "release/next"
FIRST_RELEASE = (1, 0, 0)
MARKER = "<!-- releases -->"

# (path, pattern); the first match's group 2 is the version.
VERSION_FILES = [
    ("backend/pyproject.toml", r'^(version = ")([^"]+)(")'),
    ("backend/app/__init__.py", r'^(__version__ = ")([^"]+)(")'),
    ("finetune/pyproject.toml", r'^(version = ")([^"]+)(")'),
    ("frontend/package.json", r'^(  "version": ")([^"]+)(")'),
]

LEVELS = {"none": 0, "patch": 1, "minor": 2, "major": 3}
SECTIONS = [
    ("major", "Breaking changes"),
    ("minor", "Features"),
    ("patch", "Fixes"),
    ("unlabeled", "Other changes"),
]

Version = tuple[int, int, int]


def run(*cmd: str) -> str:
    return subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True).stdout


def parse(text: str) -> Version:
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
    if not match:
        raise ValueError(f"not a version: {text!r}")
    major, minor, patch = (int(g) for g in match.groups())
    return major, minor, patch


def fmt(version: Version) -> str:
    return ".".join(str(n) for n in version)


def file_versions() -> dict[str, str]:
    found = {}
    for path, pattern in VERSION_FILES:
        match = re.search(pattern, (ROOT / path).read_text("utf-8"), re.MULTILINE)
        if not match:
            raise SystemExit(f"no version found in {path}")
        found[path] = match.group(2)
    return found


def current_version() -> str:
    versions = set(file_versions().values())
    if len(versions) != 1:
        raise SystemExit(f"version files disagree: {file_versions()}")
    return versions.pop()


def write_version(version: str) -> None:
    for path, pattern in VERSION_FILES:
        file = ROOT / path
        text = file.read_text("utf-8")
        new = re.sub(pattern, rf"\g<1>{version}\g<3>", text, count=1, flags=re.MULTILINE)
        file.write_text(new, "utf-8", newline="\n")


def last_tag() -> tuple[Version, str] | None:
    """The highest `vX.Y.Z` tag and the ISO time of its commit, or None."""
    tags = []
    for line in run("git", "tag", "--list", "v*").split():
        try:
            tags.append((parse(line), line))
        except ValueError:
            continue
    if not tags:
        return None
    version, name = max(tags)
    when = run("git", "log", "-1", "--format=%cI", name).strip()
    return version, when


def merged_prs(since: str | None) -> list[dict]:
    """PRs merged into main after `since` (ISO time), oldest first, without release PRs."""
    out = run(
        "gh", "pr", "list", "--state", "merged", "--base", "main", "--limit", "1000",
        "--json", "number,title,labels,mergedAt,headRefName",
    )  # fmt: skip
    cutoff = dt.datetime.fromisoformat(since) if since else None
    prs = []
    for pr in json.loads(out):
        if pr["headRefName"] == RELEASE_BRANCH:
            continue
        if cutoff and dt.datetime.fromisoformat(pr["mergedAt"]) <= cutoff:
            continue
        prs.append(pr)
    return sorted(prs, key=lambda pr: pr["mergedAt"])


def release_type(pr: dict) -> str:
    """The PR's release type; 'unlabeled' for PRs from before labels existed."""
    names = [label["name"] for label in pr["labels"]]
    kinds = [n[len("release:") :] for n in names if n.startswith("release:")]
    kinds = [kind for kind in kinds if kind in LEVELS]
    return max(kinds, key=LEVELS.__getitem__) if kinds else "unlabeled"


def next_version(base: Version | None, kinds: list[str]) -> Version | None:
    """Bumps `base` by the highest release type; None when nothing is to be released."""
    # An unlabeled PR is released as a patch, so it is never lost.
    level = max((LEVELS.get(kind, 1) for kind in kinds), default=0)
    if level == 0:
        return None
    if base is None or base < FIRST_RELEASE:
        return FIRST_RELEASE
    major, minor, patch = base
    if level == 3:
        return major + 1, 0, 0
    if level == 2:
        return major, minor + 1, 0
    return major, minor, patch + 1


def changelog_section(version: str, prs: list[dict], today: str) -> str:
    lines = [f"## {version} ({today})", ""]
    for kind, heading in SECTIONS:
        entries = [pr for pr in prs if release_type(pr) == kind]
        if not entries:
            continue
        lines += [f"### {heading}", ""]
        lines += [f"- {pr['title']} (PR #{pr['number']})" for pr in entries]
        lines.append("")
    return "\n".join(lines)


def add_section(section: str) -> None:
    text = CHANGELOG.read_text("utf-8")
    if MARKER not in text:
        raise SystemExit(f"{CHANGELOG.name} lacks the {MARKER} line")
    text = text.replace(MARKER, f"{MARKER}\n\n{section.rstrip()}", 1)
    CHANGELOG.write_text(text, "utf-8", newline="\n")


def notes(version: str) -> str:
    """The body of a version's changelog section, without its heading."""
    text = CHANGELOG.read_text("utf-8")
    match = re.search(
        rf"^## {re.escape(version)} \(.*?\)\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL
    )
    return match.group(1).strip() if match else ""


def cmd_prepare(dry_run: bool) -> int:
    tag = last_tag()
    base, since = (tag[0], tag[1]) if tag else (None, None)
    prs = merged_prs(since)
    target = next_version(base, [release_type(pr) for pr in prs])
    if target is None:
        print("none")
        return 0
    version = fmt(target)
    released = [pr for pr in prs if release_type(pr) != "none"]
    section = changelog_section(version, released, dt.date.today().isoformat())
    if dry_run:
        print(f"version {version} (from {fmt(base) if base else 'no tag'}, {len(prs)} PRs)\n")
        print(section)
        return 0
    write_version(version)
    add_section(section)
    print(version)
    return 0


def cmd_status() -> int:
    version = current_version()
    tagged = run("git", "tag", "--list", f"v{version}").strip()
    if not tagged and notes(version):
        print(f"tag {version}")
    else:
        print("none")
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
    if command == "status":
        return cmd_status()
    if command == "notes" and len(rest) == 1:
        print(notes(rest[0]))
        return 0
    if command == "check":
        return cmd_check()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
