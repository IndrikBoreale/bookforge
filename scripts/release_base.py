"""Versions, tags, PRs, CI results and the changelog for scripts/release.py, which holds the
rules and the commands."""

from __future__ import annotations

import datetime as dt
import functools
import importlib.util
import json
import re
import subprocess
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = "CHANGELOG.md"
README = "README.md"
# Next to this script, not in the commit that is checked: the light check runs main's.
GENERATOR = Path(__file__).resolve().parent.parent / "backend/scripts/readme_features.py"
RELEASE_BRANCH = "release/next"
FIRST_RELEASE = (1, 0, 0)
MARKER = "<!-- releases -->"

# Every place that holds our own version: path -> patterns. The first match's group 2 is the
# version. backend/app/__init__.py reads it from backend/pyproject.toml.
VERSION_FILES = {
    "backend/pyproject.toml": [r'^(version = ")([^"]+)(")'],
    "finetune/pyproject.toml": [r'^(version = ")([^"]+)(")'],
    "frontend/package.json": [r'^(  "version": ")([^"]+)(")'],
    "backend/uv.lock": [
        r'^(\[\[package\]\]\r?\nname = "bookforge-backend"\r?\nversion = ")([^"]+)'
        r'("\r?\nsource = \{ (?:virtual|editable) = "\." \})'
    ],
    "frontend/package-lock.json": [
        r'^(  "version": ")([^"]+)(")',
        r'^(    "": \{\r?\n      "name": "[^"]+",\r?\n      "version": ")([^"]+)(")',
    ],
}

LEVELS = {"none": 0, "patch": 1, "minor": 2, "major": 3}
SECTIONS = [
    ("major", "Breaking changes"),
    ("minor", "Features"),
    ("patch", "Fixes"),
    ("unlabeled", "Other changes"),
]

# CI results that are not final yet.
UNFINISHED = {"queued", "in_progress", "waiting", "pending", "requested"}

Version = tuple[int, int, int]


@dataclass(frozen=True)
class Tag:
    version: Version
    sha: str
    when: str  # ISO time of the commit

    @property
    def name(self) -> str:
        return f"v{fmt(self.version)}"


@dataclass(frozen=True)
class State:
    """Everything `decide` looks at."""

    commit: str
    main: list[str]  # commits of main, newest first
    ci: dict[str, str]  # commit -> the result of its CI (ci_state)
    tags: list[Tag]  # the last two, oldest first
    untagged: list[Tag]  # commits of main that hold a version without a tag, oldest first
    github_releases: set[str]
    prs: list[dict]
    changelog: str  # of the newest commit
    open_pr: dict | None  # the release PR
    branch: tuple[str, str]  # version and changelog on release/next
    merges_cleanly: bool
    stable: str
    features: str  # the README's Features list, generated for the newest commit
    branch_features: str  # the list on release/next


def run(*cmd: str) -> str:
    # Bytes, so that a changed line ending is not hidden from only-release.
    return subprocess.run(cmd, cwd=ROOT, check=True, stdout=subprocess.PIPE).stdout.decode("utf-8")


def succeeds(*cmd: str) -> bool:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True).returncode == 0


def execute(cmd: tuple[str, ...]) -> None:
    subprocess.run(cmd, cwd=ROOT, check=True)


def gh(*args: str) -> list[dict]:
    return json.loads(run("gh", *args))


def show(ref: str, path: str) -> str:
    return run("git", "show", f"{ref}:{path}")


def parse(text: str) -> Version:
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
    if not match:
        raise ValueError(f"not a version: {text!r}")
    major, minor, patch = (int(g) for g in match.groups())
    return major, minor, patch


def fmt(version: Version) -> str:
    return ".".join(str(n) for n in version)


def versions_in(path: str, text: str) -> list[str]:
    """Our own version at every place of a file."""
    matches = [re.search(pattern, text, re.MULTILINE) for pattern in VERSION_FILES[path]]
    return [match.group(2) if match else "missing" for match in matches]


def with_version(path: str, text: str, version: str) -> str:
    """The file with another version of our own; everything else stays as it is."""
    for pattern in VERSION_FILES[path]:
        text, count = re.subn(pattern, rf"\g<1>{version}\g<3>", text, count=1, flags=re.MULTILINE)
        if not count:
            raise ValueError(f"no version found in {path}")
    return text


def read_file(path: str) -> str:
    # Bytes, so that line endings stay as they are, also on Windows.
    return (ROOT / path).read_bytes().decode("utf-8")


def write_file(path: str, text: str) -> None:
    (ROOT / path).write_bytes(text.encode("utf-8"))


def version_at(ref: str) -> str:
    path = "backend/pyproject.toml"
    version = versions_in(path, show(ref, path))[0]
    return "0.0.0" if version == "missing" else version


def tag_at(version: Version, ref: str) -> Tag:
    return Tag(version, *run("git", "log", "-1", "--format=%H %cI", ref).split())


def last_tags() -> list[Tag]:
    """The two highest `vX.Y.Z` tags, oldest first."""
    names = re.findall(r"^v\d+\.\d+\.\d+$", run("git", "tag", "--list", "v*"), re.MULTILINE)
    return [tag_at(version, f"v{fmt(version)}") for version in sorted(map(parse, names))[-2:]]


def merged_prs() -> list[dict]:
    """PRs merged into main, oldest first, without release PRs."""
    prs = gh(
        "pr", "list", "--state", "merged", "--base", "main", "--limit", "1000",
        "--json", "number,title,labels,mergedAt,headRefName",
    )  # fmt: skip
    prs = [pr for pr in prs if pr["headRefName"] != RELEASE_BRANCH]
    return sorted(prs, key=lambda pr: pr["mergedAt"])


def open_release_pr() -> dict | None:
    fields = "number,title,isCrossRepository"
    prs = gh("pr", "list", "--head", RELEASE_BRANCH, "--state", "open", "--json", fields)
    # A fork can have a branch of the same name.
    return next((pr for pr in prs if not pr["isCrossRepository"]), None)


def github_releases() -> set[str]:
    """The tag names of the newest GitHub Releases."""
    query = "repos/{owner}/{repo}/releases?per_page=100"
    return {item["name"] for item in gh("api", query, "--jq", "map({name: .tag_name})")}


def ci_state(sha: str) -> str:
    """The result of all CI runs for a push of this commit to main: "success" only if each of
    them succeeded as a whole, one of UNFINISHED while one is running (also a re-run, which
    replaces the result), otherwise what went wrong, or "missing"."""
    states = [
        str(item["conclusion"] or item["status"])
        for item in gh(
            "api", "repos/{owner}/{repo}/actions/workflows/ci.yml/runs"
            f"?head_sha={sha}&event=push&per_page=100", "--jq", ".workflow_runs",
        )
        if (item["head_sha"], item["event"], item["head_branch"]) == (sha, "push", "main")
        and (item["head_repository"] or {}).get("full_name") == item["repository"]["full_name"]
    ]  # fmt: skip
    states.sort(key=lambda state: (state == "success", state not in UNFINISHED))
    return states[0] if states else "missing"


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


def next_release(tags: list[Tag], prs: list[dict], changelog: str) -> tuple[str, str] | None:
    """Version and changelog section of the release that is due after the last tag, or None."""
    # Since the tag before the last one: a PR merged after the last rebuild of a release PR
    # but before its merge is older than the last tag and still in no changelog.
    since = dt.datetime.fromisoformat(tags[-2].when) if len(tags) > 1 else None
    named = set(re.findall(r"\(PR #(\d+)\)$", changelog, re.MULTILINE))
    due = [
        pr
        for pr in prs
        if release_type(pr) != "none"
        and str(pr["number"]) not in named
        and (since is None or dt.datetime.fromisoformat(pr["mergedAt"]) > since)
    ]
    target = next_version(tags[-1].version if tags else None, [release_type(pr) for pr in due])
    if target is None:
        return None
    version = fmt(target)
    return version, changelog_section(version, due, dt.date.today().isoformat())


def write_release(version: str, section: str, features: str = "") -> None:
    """Writes the version to every file that holds it, the changelog section and, if given, the
    README's Features list."""
    if features:
        write_file(README, generator().insert(read_file(README), features))
    for path in VERSION_FILES:
        write_file(path, with_version(path, read_file(path), version))
    text = changelog()
    if MARKER not in text:
        raise SystemExit(f"{CHANGELOG} lacks the {MARKER} line")
    added = f"{MARKER}\n\n{section.rstrip()}"
    if "\r\n" in text:
        added = added.replace("\n", "\r\n")
    write_file(CHANGELOG, text.replace(MARKER, added, 1))


def changelog(ref: str = "") -> str:
    """CHANGELOG.md of a commit, by default of the working tree."""
    return show(ref, CHANGELOG) if ref else read_file(CHANGELOG)


def notes(version: str, changelog: str) -> str:
    """The body of a version's changelog section, without its heading (which has the date)."""
    pattern = rf"^## {re.escape(version)} \(.*?\)\n(.*?)(?=^## |\Z)"
    match = re.search(pattern, changelog, re.MULTILINE | re.DOTALL)
    return match.group(1).strip() if match else ""


@functools.cache
def generator() -> ModuleType:
    """backend/scripts/readme_features.py. It needs PyYAML, so it is loaded only when used."""
    spec = importlib.util.spec_from_file_location("readme_features", GENERATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def features_at(ref: str) -> str:
    """The README's Features list, generated from the guide pages of a commit."""
    names = run("git", "ls-tree", "--name-only", "-z", ref, "docs/guide/").split("\0")
    pages = {name.rsplit("/", 1)[1]: show(ref, name) for name in names if name.endswith(".md")}
    return generator().render(pages)


def listed_at(ref: str) -> str:
    """The list that the README of a commit holds, or "" without the markers."""
    try:
        return generator().current(show(ref, README))
    except ValueError:
        return ""


def possible_lists(base: str, head: str) -> Iterator[str]:
    """The lists a release from `base` to `head` may hold: generated for `base`, or for the
    commit of main that one of its own commits was built on (a release PR that is behind main,
    or has main merged into it)."""
    yield features_at(base)
    if run("git", "rev-parse", "--is-shallow-repository").strip() == "true":
        # CI checks out only the merge commit and its parents.
        execute(("git", "fetch", "--quiet", "--unshallow", "origin"))
    main = set(run("git", "rev-list", "--first-parent", base).split())
    for line in run("git", "rev-list", "--no-merges", "--parents", f"{base}..{head}").splitlines():
        yield from (features_at(parent) for parent in line.split()[1:] if parent in main)


def generated_list_only(
    path: str, base: str, head: str, version: str, lists: Iterable[str]
) -> bool:
    """A check for RELEASE_FILES: head is base, or base with a generated Features list."""
    return head == base or any(generator().insert(base, part) == head for part in lists)


def read_state(commit: str) -> State:
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        raise SystemExit(f"not a commit id: {commit!r}")
    run("git", "fetch", "--quiet", "--tags", "origin", "+refs/heads/*:refs/remotes/origin/*")
    commit = run("git", "rev-parse", "--verify", f"{commit}^{{commit}}").strip()
    tags = last_tags()
    last = tags[-1].version if tags else (0, 0, 0)
    untagged = []
    since = [f"^{tags[-1].sha}"] if tags else []
    main = run("git", "rev-list", "--first-parent", "origin/main").split()
    for sha in run("git", "rev-list", "--first-parent", "--reverse", main[0], *since).split():
        version = version_at(sha)
        # Only a higher version, so stable never moves back.
        if parse(version) > last and notes(version, changelog(sha)):
            untagged.append(tag_at(parse(version), sha))
    branch = f"origin/{RELEASE_BRANCH}"
    exists = succeeds("git", "rev-parse", "--verify", branch)
    stable = run("git", "for-each-ref", "--format=%(objectname)", "refs/remotes/origin/stable")
    ci = {sha: ci_state(sha) for sha in {commit, main[0], *(tag.sha for tag in untagged)}}
    # Only a green main is known to generate: a broken guide page must not stop the tags.
    features = features_at(main[0]) if ci[main[0]] == "success" else ""
    return State(
        commit=commit,
        main=main,
        ci=ci,
        tags=tags,
        untagged=untagged,
        github_releases=github_releases(),
        prs=merged_prs(),
        changelog=changelog(main[0]),
        open_pr=open_release_pr(),
        branch=(version_at(branch), changelog(branch)) if exists else ("", ""),
        merges_cleanly=succeeds("git", "merge-tree", "--write-tree", "origin/main", branch),
        stable=stable.strip(),
        features=features,
        branch_features=listed_at(branch) if exists and features else "",
    )
