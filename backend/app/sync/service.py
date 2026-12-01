"""Kontext-Sync: Git ist nur der Transportweg, zusammengeführt wird in der Datenbank.

Holen:      fetch + reset auf den Remote-Stand, dann Dateien in die DB übernehmen.
Hochladen:  holen, DB in Dateien schreiben, commit, push (ein Wiederholversuch).
"""

import logging
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.config import get_settings
from app.db import connect
from app.errors import AppError, bad_request
from app.sync import git
from app.sync.export import export_all
from app.sync.importer import ImportResult, import_all, index_imported

log = logging.getLogger(__name__)

_lock = threading.Lock()


class SyncStatus(BaseModel):
    configured: bool
    repo: str
    branch: str
    device: str
    state: Literal["idle", "busy"]
    last_pull: datetime | None
    last_push: datetime | None
    last_error: str | None
    pending: int | None


class SyncResult(BaseModel):
    added: int
    updated: int
    deleted: int
    pushed: bool = False


def repo_dir() -> Path:
    return get_settings().bookforge_data / "sync" / "repo"


def _set_state(**values: str | None) -> None:
    with connect() as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO sync_state (key, value) VALUES (?, ?)", values.items()
        )


def _state() -> dict[str, str | None]:
    with connect() as conn:
        return {r["key"]: r["value"] for r in conn.execute("SELECT * FROM sync_state")}


def _require_config():
    settings = get_settings()
    if not settings.sync_configured:
        raise bad_request("sync.not_configured")
    return settings


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _pull_locked() -> ImportResult:
    settings = _require_config()
    folder = repo_dir()
    git.ensure_clone(settings.bookforge_sync_repo.strip(), settings.bookforge_sync_branch, folder)
    if git.fetch_and_reset(folder, settings.bookforge_sync_branch):
        result = import_all(folder)
    else:
        result = ImportResult()
    _set_state(last_pull=_now(), last_error=None)
    return result


def _remember_error(exc: Exception) -> None:
    detail = getattr(exc, "detail", None)
    code = detail.get("code") if isinstance(detail, dict) else "sync.git_failed"
    _set_state(last_error=code)


def pull() -> SyncResult:
    with _lock:
        try:
            result = _pull_locked()
        except Exception as exc:
            _remember_error(exc)
            raise
    index_imported(result)
    return SyncResult(added=result.added, updated=result.updated, deleted=result.deleted)


def push() -> SyncResult:
    settings = _require_config()
    with _lock:
        try:
            for attempt in range(2):
                result = _pull_locked()
                export_all(repo_dir())
                message = f"Sync von {settings.bookforge_device_name or 'BookForge'}"
                try:
                    pushed = git.commit_and_push(
                        repo_dir(), settings.bookforge_sync_branch, message
                    )
                    break
                except git.PushRejected:
                    if attempt == 1:
                        raise AppError(409, "sync.push_rejected") from None
            _set_state(last_push=_now(), last_error=None)
        except Exception as exc:
            _remember_error(exc)
            raise
    index_imported(result)
    return SyncResult(
        added=result.added, updated=result.updated, deleted=result.deleted, pushed=pushed
    )


def _pending() -> int | None:
    """Anzahl lokaler Änderungen gegenüber dem zuletzt geholten Stand."""
    folder = repo_dir()
    if not (folder / ".git").is_dir():
        return None
    try:
        export_all(folder)
        return git.changed_files(folder)
    except Exception:
        log.exception("Sync-Status nicht ermittelbar")
        return None


def status() -> SyncStatus:
    settings = get_settings()
    configured = settings.sync_configured
    pending = None
    busy = not _lock.acquire(blocking=False)
    if not busy:
        try:
            if configured:
                pending = _pending()
        finally:
            _lock.release()
    state = _state()
    return SyncStatus(
        configured=configured,
        repo=settings.bookforge_sync_repo.strip(),
        branch=settings.bookforge_sync_branch,
        device=settings.bookforge_device_name,
        state="busy" if busy else "idle",
        last_pull=state.get("last_pull"),
        last_push=state.get("last_push"),
        last_error=state.get("last_error"),
        pending=pending,
    )


def pull_on_startup() -> None:
    """Beim Start im Hintergrund holen. Offline ist kein Fehler, nur ein Status."""
    if not get_settings().sync_configured:
        return
    try:
        pull()
    except Exception:
        log.warning("Kontext-Sync beim Start nicht möglich", exc_info=True)
