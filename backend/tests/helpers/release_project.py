"""Help for test_release_script.py: a made-up state of the repository for the rules, and a small
real one with a fake of GitHub for the parts that need git."""

import importlib
import json
import re
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS))
release = importlib.import_module("release")
base = importlib.import_module("release_base")

START = {
    "backend/pyproject.toml": '[project]\nname = "bookforge-backend"\nversion = "1.0.0"\n',
    "finetune/pyproject.toml": '[project]\nname = "bookforge-finetune"\nversion = "1.0.0"\n',
    "frontend/package.json": '{\n  "name": "bookforge-frontend",\n  "version": "1.0.0"\n}\n',
    "backend/uv.lock": 'version = 1\n\n[[package]]\nname = "anyio"\nversion = "1.0.0"\n\n'
    '[[package]]\nname = "bookforge-backend"\nversion = "1.0.0"\n'
    'source = { virtual = "." }\n',
    "frontend/package-lock.json": '{\n  "name": "bookforge-frontend",\n  "version": "1.0.0",\n'
    '  "packages": {\n    "": {\n      "name": "bookforge-frontend",\n      "version": "1.0.0"\n'
    '    },\n    "node_modules/react": {\n      "version": "1.0.0"\n    }\n  }\n}\n',
    "CHANGELOG.md": "# Changelog\n\n<!-- releases -->\n\n"
    "## 1.0.0 (2026-01-01)\n\n### Features\n\n- Start (PR #1)\n",
    "README.md": f"# BookForge\n\n{base.generator().START}\n{base.generator().END}\n",
}


def pull(number: int, label: str, day: int = 3) -> dict:
    """A PR merged on a day of January; v0.9.0 is from the 1st, v1.0.0 from the 2nd."""
    labels = [{"name": f"release:{label}"}] if label else []
    merged = f"2026-01-{day:02}T12:00:00Z"
    return {"number": number, "title": f"Change {number}", "labels": labels, "mergedAt": merged}


def make_state(*commits: tuple[str, str], tested: str = "", **change) -> base.State:
    """main after v1.0.0, oldest first, as (name, CI result). From a commit called "release" on,
    main holds the untagged version 1.0.1. `tested` is the last commit by default."""
    names = [name for name, _ in commits]
    first = names.index("release") if "release" in names else len(names)
    old = base.Tag((0, 9, 0), "old", "2026-01-01T00:00:00+00:00")
    last = base.Tag((1, 0, 0), "last", "2026-01-02T00:00:00+00:00")
    facts = {
        "commit": tested or names[-1],
        "main": [*reversed(names), "last", "old"],
        "ci": dict(commits),
        "tags": [old, last],
        "untagged": [base.Tag((1, 0, 1), n, "2026-01-04T00:00:00+00:00") for n in names[first:]],
        "github_releases": {"v0.9.0", "v1.0.0"},
        "prs": [],
        "changelog": START["CHANGELOG.md"],
        "open_pr": None,
        "branch": ("", ""),
        "merges_cleanly": True,
        "stable": "last",
        "features": "",
        "branch_features": "",
    }
    return base.State(**(facts | change))


def run_plan(monkeypatch, state, key: str = "key", problem: int = 0, command: str = "publish"):
    """Exit code and commands of a run, with everything that needs git replaced."""
    commands: list[str] = []
    monkeypatch.setenv("DEPLOY_REMOTE", key)
    monkeypatch.setattr(release, "read_state", lambda commit: state)
    monkeypatch.setattr(release, "execute", lambda cmd, *cwd: commands.append(" ".join(cmd)))
    monkeypatch.setattr(release, "changelog", lambda ref="": START["CHANGELOG.md"])
    monkeypatch.setattr(release, "write_release", lambda *args: commands.append("write"))
    monkeypatch.setattr(release, "cmd_only_release", lambda *args: problem)
    return release.main([command, "abc1234"]), [cmd.split(" --")[0] for cmd in commands]


def released_files() -> dict[str, str]:
    """START with the release 1.0.1, as the script writes it."""
    section = "## 1.0.1 (2026-01-03)\n\n### Fixes\n\n- Change 2 (PR #2)"
    marker = base.MARKER
    new = {path: base.with_version(path, START[path], "1.0.1") for path in base.VERSION_FILES}
    text = START["CHANGELOG.md"].replace(marker, f"{marker}\n\n{section}")
    return new | {"CHANGELOG.md": text, "README.md": START["README.md"]}


class Project:
    """A clone with its origin, the merged PRs and what GitHub would answer."""

    def __init__(self, tmp_path: Path, monkeypatch):
        self.root, self.origin, self.env = tmp_path / "clone", tmp_path / "origin.git", monkeypatch
        self.day, self.prs, self.open_pr = 2, [], None
        self.ci: dict[str, str] = {}
        self.github_releases = {"v1.0.0": ""}  # tag -> notes
        self.commands: list[str] = []
        for name in ("GIT_AUTHOR", "GIT_COMMITTER"):
            monkeypatch.setenv(f"{name}_NAME", "Test")
            monkeypatch.setenv(f"{name}_EMAIL", "test@example.com")
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "none"))
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        # Not the address of "origin", as in the workflow: git then does not update origin/*.
        monkeypatch.setenv("DEPLOY_REMOTE", f"{self.origin.as_posix()}/.")
        monkeypatch.setattr(base, "ROOT", self.root)
        monkeypatch.setattr(base, "gh", self.gh)
        monkeypatch.setattr(release, "execute", self.execute)
        self.root.mkdir()
        subprocess.run(["git", "init", "-q", "--bare", str(self.origin)], check=True)
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", str(self.origin))
        self.commit("Release v1.0.0", START)
        self.git("tag", "v1.0.0")
        self.git("push", "-q", "origin", "main", "v1.0.0", "main:refs/heads/stable")

    def git(self, *args: str) -> str:
        out = subprocess.run(
            ["git", *args], cwd=self.root, check=True, capture_output=True, encoding="utf-8"
        )
        return out.stdout.strip()

    def commit(self, message: str, files: dict[str, str]) -> str:
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text, "utf-8", newline="\n")
        self.env.setenv("GIT_COMMITTER_DATE", f"2026-01-{self.day:02}T12:00:00+00:00")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def merge(self, number: int, label: str, ci: str = "success") -> str:
        """Merges a PR into main."""
        self.day += 1
        self.git("switch", "-q", "main")
        sha = self.commit(f"Change {number}", {f"file{number}.txt": "x\n"})
        self.git("push", "-q", "origin", "main")
        self.prs.append(pull(number, label, self.day) | {"headRefName": "topic"})
        self.ci[sha] = ci
        return sha

    def merge_release(self, ci: str = "success") -> str:
        self.day += 1
        self.git("fetch", "-q", "origin")
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--squash", "origin/release/next")
        sha = self.commit(self.open_pr["title"], {})
        self.git("push", "-q", "origin", "main", ":release/next")
        self.open_pr, self.ci[sha] = None, ci
        return sha

    def gh(self, *args: str) -> list[dict]:
        if "/releases?" in args[1]:
            return [{"name": name} for name in self.github_releases]
        if args[0] == "api":
            sha = re.search(r"head_sha=(\w+)", args[1]).group(1)
            return [ci_run(sha, self.ci[sha])] if sha in self.ci else []
        if "merged" in args:
            return self.prs
        fork = {"number": 99, "title": "Release v9.9.9", "isCrossRepository": True}
        return [fork] + ([self.open_pr] if self.open_pr else [])

    def execute(self, cmd: tuple[str, ...], cwd: str = ".") -> None:
        self.commands.append(" ".join(cmd))
        if cmd[0] == "git":
            self.git(*cmd[1:])
        elif cmd[1] == "release":
            self.github_releases[cmd[3]] = Path(cmd[-1]).read_text("utf-8")
        else:  # pr create, pr edit
            title = cmd[cmd.index("--title") + 1]
            self.open_pr = {"number": 50, "title": title, "isCrossRepository": False}

    def remote(self) -> dict[str, str]:
        lines = self.git("ls-remote", "origin").splitlines()
        return {name.split("/", 1)[-1]: sha for sha, name in map(str.split, lines)}


def ci_run(sha: str, result: str, **change) -> dict:
    """A run of the CI workflow for a push to main, as GitHub lists it."""
    done = result in {"success", "failure", "cancelled", "timed_out"}
    repo = {"full_name": "owner/bookforge"}
    run = {"head_sha": sha, "event": "push", "head_branch": "main"}
    run |= {"status": "completed" if done else result, "conclusion": result if done else None}
    return json.loads(json.dumps(run | {"head_repository": repo, "repository": repo} | change))
