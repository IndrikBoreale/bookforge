"""Versions, tags, PR labels and the changelog for scripts/release.py."""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
RELEASE_BRANCH = "release/next"
FIRST_RELEASE = (1, 0, 0)
MARKER = "<!-- releases -->"

# (path, pattern); the first match's group 2 is the version. backend/app/__init__.py reads
# it from backend/pyproject.toml.
VERSION_FILES = [
    ("backend/pyproject.toml", r'^(version = ")([^"]+)(")'),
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
