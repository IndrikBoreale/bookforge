"""Thin wrapper around the Git command line. Authentication via the device's Git login."""

import os
import shutil
import subprocess
from pathlib import Path

from app.errors import AppError

TIMEOUT_SECONDS = 180

OFFLINE_HINTS = (
    "could not resolve host",
    "could not resolve hostname",
    "failed to connect",
    "network is unreachable",
    "connection timed out",
    "operation timed out",
)
AUTH_HINTS = (
    "authentication failed",
    "permission denied",
    "repository not found",
    "could not read username",
    "could not read from remote repository",
    "terminal prompts disabled",
    "host key verification failed",
)
# Everything but the leftover of an interrupted write (app/jsonfile.py)
CONTENT = ("--", ".", ":(exclude)*.tmp")
REJECTED_HINTS = ("[rejected]", "non-fast-forward", "fetch first", "failed to push some refs")


class PushRejected(Exception):
    """Another device was faster; pull and upload again."""


def git_executable() -> str:
    path = shutil.which("git")
    if path is None:
        raise AppError(500, "sync.git_missing")
    return path


def _error(stderr: str) -> AppError:
    text = stderr.lower()
    if any(h in text for h in OFFLINE_HINTS):
        return AppError(503, "sync.offline")
    if any(h in text for h in AUTH_HINTS):
        return AppError(502, "sync.auth_failed")
    lines = [line for line in stderr.strip().splitlines() if line.strip()]
    return AppError(502, "sync.git_failed", detail=lines[-1][:300] if lines else "")


def run(
    args: list[str], cwd: Path | None = None, check: bool = True
) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_SSH_COMMAND": os.environ.get("GIT_SSH_COMMAND", "ssh -o BatchMode=yes"),
        "LC_ALL": "C",
    }
    try:
        result = subprocess.run(
            [git_executable(), *args],
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        raise AppError(503, "sync.offline") from exc
    if check and result.returncode != 0:
        stderr = result.stderr.lower()
        rejected = any(h in stderr for h in REJECTED_HINTS)
        if args[:1] == ["push"] and rejected and not any(h in stderr for h in AUTH_HINTS):
            raise PushRejected(result.stderr)
        raise _error(result.stderr)
    return result


def ensure_clone(url: str, branch: str, folder: Path) -> None:
    """Create the local clone or point it at the configured address."""
    if not (folder / ".git").is_dir():
        if folder.exists():
            shutil.rmtree(folder)
        folder.parent.mkdir(parents=True, exist_ok=True)
        run(["clone", "--quiet", url, str(folder)])
    else:
        run(["remote", "set-url", "origin", url], cwd=folder)
    # Own identity in the clone so no global Git profile is needed.
    run(["config", "user.name", "BookForge"], cwd=folder)
    run(["config", "user.email", "bookforge@localhost"], cwd=folder)
    run(["config", "core.autocrlf", "false"], cwd=folder)
    current = run(["symbolic-ref", "--quiet", "HEAD"], cwd=folder, check=False).stdout.strip()
    if current != f"refs/heads/{branch}":
        if remote_has_branch(folder, branch):
            run(["checkout", "--quiet", "-B", branch, f"origin/{branch}"], cwd=folder)
        elif has_commits(folder):
            run(["checkout", "--quiet", "-B", branch], cwd=folder)
        else:
            run(["symbolic-ref", "HEAD", f"refs/heads/{branch}"], cwd=folder)


def remote_has_branch(folder: Path, branch: str) -> bool:
    result = run(
        ["rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}"],
        cwd=folder,
        check=False,
    )
    return result.returncode == 0


def has_commits(folder: Path) -> bool:
    return (
        run(["rev-parse", "--verify", "--quiet", "HEAD"], cwd=folder, check=False).returncode == 0
    )


def fetch_and_reset(folder: Path, branch: str) -> bool:
    """Take over the remote state. False if the remote is still empty."""
    run(["fetch", "--quiet", "--prune", "origin"], cwd=folder)
    if not remote_has_branch(folder, branch):
        return False
    run(["reset", "--quiet", "--hard", f"origin/{branch}"], cwd=folder)
    run(["clean", "-fdq"], cwd=folder)
    return True


def changed_files(folder: Path) -> int:
    run(["add", "-A", *CONTENT], cwd=folder)
    out = run(["status", "--porcelain", *CONTENT], cwd=folder).stdout
    return len([line for line in out.splitlines() if line.strip()])


def commit_and_push(folder: Path, branch: str, message: str) -> bool:
    """True if something was uploaded."""
    if changed_files(folder) == 0:
        return False
    run(["commit", "--quiet", "-m", message], cwd=folder)
    run(["push", "--quiet", "origin", f"HEAD:refs/heads/{branch}"], cwd=folder)
    return True
