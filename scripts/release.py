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
import sys

from release_base import (
    add_section,
    changelog_section,
    current_version,
    file_versions,
    fmt,
    last_tag,
    merged_prs,
    next_version,
    notes,
    release_type,
    run,
    write_version,
)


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
