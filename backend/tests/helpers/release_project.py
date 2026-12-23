"""A temporary project with its origin and a fake of GitHub, for test_release_script.py."""

import importlib
import json
import re
import subprocess
from collections.abc import Callable
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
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
}


class Project:
    """A clone with its origin, the merged PRs and what GitHub would answer."""

    def __init__(self, tmp_path: Path, monkeypatch):
        self.root, self.origin, self.env = tmp_path / "clone", tmp_path / "origin.git", monkeypatch
        self.output = tmp_path / "output"
        monkeypatch.syspath_prepend(str(SCRIPTS))
        self.script = importlib.import_module("release")
        base = importlib.import_module("release_base")
        monkeypatch.setattr(base, "ROOT", self.root)
        monkeypatch.setattr(base, "gh", self.gh)
        monkeypatch.setattr(self.script, "execute", self.execute)
        self.minute, self.number = 0, 1
        self.prs: list[dict] = []
        self.ci: dict[str, list[dict]] = {}
        self.open_pr: dict | None = None
        self.github_releases: dict[str, str] = {"v1.0.0": ""}  # tag -> notes
        self.commands: list[str] = []
        self.fail_on = ""  # the command that fails
        self.after_draft: Callable[[], object] = lambda: None

    def git(self, *args: str) -> str:
        out = subprocess.run(
            ["git", *args], cwd=self.root, check=True, capture_output=True, encoding="utf-8"
        )
        return out.stdout.strip()

    def write(self, files: dict[str, str]) -> None:
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text, "utf-8", newline="\n")

    def replace(self, path: str, old: str, new: str) -> None:
        text = (self.root / path).read_text("utf-8")
        if old not in text:
            raise ValueError(f"{path} lacks {old!r}")
        self.write({path: text.replace(old, new, 1)})

    def commit(self, message: str) -> str:
        self.minute += 1
        self.now = f"2026-01-02T{self.minute // 60:02}:{self.minute % 60:02}:00+00:00"
        self.env.setenv("GIT_COMMITTER_DATE", self.now)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def run_ci(self, sha: str, conclusion: str | None = "success", **change) -> None:
        repo = {"full_name": "owner/bookforge"}
        run = {"head_sha": sha, "event": "push", "head_branch": "main", "status": "completed"}
        run |= {"conclusion": conclusion, "head_repository": repo, "repository": repo}
        self.ci.setdefault(sha, []).append(run | change)

    def merge(self, *labels: str, ci: str | None = "success", files=None) -> str:
        """Merges a PR into main; `ci=None` means no CI run at all."""
        self.number += 1
        self.git("switch", "-q", "main")
        self.write(files or {f"file{self.number}.txt": "x\n"})
        sha = self.commit(f"Change {self.number}")
        self.git("push", "-q", "origin", "main")
        self.prs.append({"number": self.number, "title": f"Change {self.number}",
                         "labels": [{"name": name} for name in labels],
                         "mergedAt": self.now, "headRefName": "topic"})  # fmt: skip
        if ci:
            self.run_ci(sha, ci)
        return sha

    def merge_release(self, ci: str | None = "success") -> str:
        self.git("switch", "-q", "main")
        self.git("fetch", "-q", "origin")
        self.git("merge", "-q", "--squash", "origin/release/next")
        sha = self.commit(self.open_pr["title"])
        self.git("push", "-q", "origin", "main", ":release/next")
        self.git("fetch", "-q", "--prune", "origin")
        self.open_pr = None
        if ci:
            self.run_ci(sha, ci)
        return sha

    def gh(self, *args: str) -> list[dict]:
        if "/releases?" in args[1]:
            return [{"name": name} for name in self.github_releases]
        if args[0] == "api":
            return self.ci.get(re.search(r"head_sha=(\w+)", args[1]).group(1), [])
        if "merged" in args:
            return self.prs
        fork = {"number": 99, "title": "Release v9.9.9", "isCrossRepository": True}
        return [fork] + ([self.open_pr] if self.open_pr else [])

    def execute(self, cmd: tuple[str, ...], cwd: str) -> None:
        text = " ".join(cmd)
        self.commands.append(text)
        if self.fail_on and self.fail_on in text:
            raise subprocess.CalledProcessError(1, cmd)
        if cmd[0] == "git":
            self.git(*cmd[1:])
        elif cmd[0] in {"uv", "npm"}:
            self.update_lock_files()
        elif cmd[1:3] == ("release", "create"):
            if "--target" in cmd:
                self.git("push", "-q", "origin", f"{cmd[5]}:refs/tags/{cmd[3]}")
            self.github_releases[cmd[3]] = Path(cmd[-1]).read_text("utf-8")
        elif cmd[1:3] == ("pr", "close"):
            self.open_pr = None
            self.git("push", "-q", "origin", ":release/next")
        else:  # pr create, pr edit
            title = cmd[cmd.index("--title") + 1]
            self.open_pr = {"number": 50, "title": title, "isCrossRepository": False}

    def update_lock_files(self) -> None:
        """What uv and npm do: the version of our own package."""
        new = json.loads((self.root / "frontend/package.json").read_text("utf-8"))["version"]
        uv = (self.root / "backend/uv.lock").read_text("utf-8")
        npm = (self.root / "frontend/package-lock.json").read_text("utf-8")
        old = json.loads(npm)["version"]
        own = 'name = "bookforge-backend"\nversion = "{}"'
        npm = npm.replace(f'"version": "{old}"', f'"version": "{new}"', 2)
        uv = uv.replace(own.format(old), own.format(new))
        self.write({"backend/uv.lock": uv, "frontend/package-lock.json": npm})

    def plan(self, sha: str) -> dict[str, str]:
        """The job "plan" of release.yml; its outputs, empty if it failed."""
        self.output.write_text("", "utf-8")
        self.env.setenv("GITHUB_OUTPUT", str(self.output))
        code = self.script.main(["decide", sha])
        self.env.delenv("GITHUB_OUTPUT")
        lines = self.output.read_text("utf-8").splitlines()
        return dict(line.split("=", 1) for line in lines) if code == 0 else {}

    def release(self, sha: str) -> int:
        """A whole run of release.yml that is no dry run; the exit code."""
        self.commands.clear()
        outputs = self.plan(sha)
        if not outputs:
            return 1
        if outputs["act"] == "false":
            return 0
        if outputs["release"]:
            self.env.setenv("RELEASE", outputs["release"])
            self.script.main(["draft", sha])
        self.after_draft()
        return self.script.main(["publish", sha])

    def published(self) -> list[str]:
        """The commands of the last run that wrote to GitHub."""
        return [cmd for cmd in self.commands if re.match(r"gh |git push", cmd)]

    def remote(self) -> dict[str, str]:
        lines = self.git("ls-remote", "origin").splitlines()
        return {name.split("/", 1)[-1]: sha for sha, name in map(str.split, lines)}

    def pr_file(self, path: str) -> str:
        return self.git("show", f"{self.remote()['heads/release/next']}:{path}")


def make_project(tmp_path: Path, monkeypatch) -> Project:
    """A project whose only release is v1.0.0."""
    for name in ("GIT_AUTHOR", "GIT_COMMITTER"):
        monkeypatch.setenv(f"{name}_NAME", "Test")
        monkeypatch.setenv(f"{name}_EMAIL", "test@example.com")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "none"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    project = Project(tmp_path, monkeypatch)
    monkeypatch.setenv("DEPLOY_REMOTE", str(project.origin))
    project.root.mkdir()
    subprocess.run(["git", "init", "-q", "--bare", str(project.origin)], check=True)
    project.git("init", "-q", "-b", "main")
    project.git("remote", "add", "origin", str(project.origin))
    project.write(START)
    project.commit("Release v1.0.0")
    project.git("tag", "v1.0.0")
    project.git("push", "-q", "origin", "main", "v1.0.0", "main:refs/heads/stable")
    return project
