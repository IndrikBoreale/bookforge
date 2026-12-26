"""Automatic backups into a configurable folder (e.g. a cloud-synced one).

Layout: <folder>/<slug>/<slug>_<timestamp>_<reason>.bookforge.zip. Per project the newest
`keep` automatic and the newest `keep` manual backups are kept; every other file in the folder
stays, also backups of a former book with the same slug (`BackupInfo.other_book`), until the
author deletes it (`delete_backup`). Settings live in data/backup.json."""

import logging
import re
import threading
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from app import hooks, jsonfile
from app.backup import archive, cause, failures, reach
from app.backup.models import (
    BackupInfo,
    BackupReason,
    BackupSettings,
    BackupSettingsOut,
    BackupStatus,
)
from app.backup.read import read_book
from app.config import get_settings
from app.errors import AppError, bad_request, conflict, not_found
from app.hooks import keeps_slug
from app.projects import store as projects
from app.projects.models import Project

SETTINGS_FILE = "backup.json"
SUFFIX = ".bookforge.zip"
NAME_RE = re.compile(
    r"(?P<slug>[a-z0-9][a-z0-9-]{0,62})_(?P<stamp>\d{8}-\d{6}-\d{6})_(?P<reason>[a-z-]+)\.bookforge\.zip"
)
# The only backups ever deleted without the author asking for it. The `pre-` ones are the way back
# from replacing or deleting a book, and a reason unknown here may come from a newer version.
PRUNED_REASONS: tuple[BackupReason, ...] = ("manual", "auto")
_lock = threading.Lock()
log = logging.getLogger(__name__)


def get_settings_file() -> Path:
    return get_settings().bookforge_data / SETTINGS_FILE


def load_settings() -> BackupSettings:
    return jsonfile.read_model(get_settings_file(), BackupSettings, BackupSettings())


def backup_root(settings: BackupSettings | None = None) -> Path:
    settings = settings or load_settings()
    if settings.folder.strip():
        return Path(settings.folder.strip()).expanduser()
    return get_settings().bookforge_data / "backups"


def settings_out(settings: BackupSettings | None = None) -> BackupSettingsOut:
    settings = settings or load_settings()
    return BackupSettingsOut(**settings.model_dump(), resolved_folder=str(backup_root(settings)))


def save_settings(data: BackupSettings) -> BackupSettingsOut:
    data = data.model_copy(update={"folder": data.folder.strip()})
    folder = backup_root(data)
    if data.folder and not folder.is_absolute():
        raise bad_request("backup.folder_invalid", folder=data.folder)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".bookforge-write-test"
        probe.write_text("ok", "utf-8")
        probe.unlink()
    except OSError:
        raise bad_request("backup.folder_invalid", folder=str(folder)) from None
    jsonfile.write_model(get_settings_file(), data)
    return settings_out(data)


def _reachable(settings: BackupSettings, patient: bool = False) -> bool:
    """Only a folder the author set must be there: the default one is made with the first backup."""
    return not settings.folder.strip() or reach.is_folder(backup_root(settings), patient=patient)


def _unreachable(root: Path) -> AppError:
    return conflict("backup.folder_unreachable", folder=str(root))


def _project_folder(slug: str, *, patient: bool = False) -> Path:
    """An error if the backup folder is not there (an unplugged drive, a cloud folder that was
    moved): nothing is known about its backups then."""
    settings = load_settings()
    root = backup_root(settings)
    if not _reachable(settings, patient):
        raise _unreachable(root)
    return root / slug


@keeps_slug
def has_folder(slug: str) -> bool:
    settings = load_settings()
    return _reachable(settings) and (backup_root(settings) / slug).exists()


def _files(slug: str) -> list[Path]:
    folder = _project_folder(slug)
    try:
        if not folder.is_dir():
            return []
        files = [p for p in folder.iterdir() if p.is_file() and NAME_RE.fullmatch(p.name)]
    except OSError as exc:
        log.warning("%s cannot be read", folder, exc_info=True)
        raise _unreachable(folder.parent) from exc
    # The timestamp in the name sorts chronologically; newest first.
    return sorted(files, key=lambda p: NAME_RE.fullmatch(p.name)["stamp"], reverse=True)


def _prune(slug: str, project: Project, reason: BackupReason, keep: int) -> None:
    """Delete all but the newest `keep` backups of this book made for the same reason."""
    if reason not in PRUNED_REASONS:
        return
    own = [p for p in _files(slug) if _made_for(p, slug, reason)]
    if len(own) <= keep:
        return  # nothing to delete, so no need to open them
    own = [p for p in own if _is_of(p, project)]
    for old in own[keep:]:
        try:
            old.unlink()
        except OSError:
            log.warning("Could not delete old backup %s", old)


def _made_for(path: Path, slug: str, reason: BackupReason) -> bool:
    match = NAME_RE.fullmatch(path.name)
    return match is not None and (match["slug"], match["reason"]) == (slug, reason)


def _is_of(path: Path, project: Project) -> bool:
    """Surely a backup of this book: not of another one, and readable."""
    try:
        return not _info(path, project).other_book
    except Exception:
        log.warning("Keeping unreadable backup %s", path)
        return False


def create_backup(slug: str, reason: BackupReason = "manual", prune: bool = True) -> BackupInfo:
    """Write a backup, then delete older ones of the same reason (see `PRUNED_REASONS`);
    `prune=False` deletes nothing (used before a restore or a deletion)."""
    started = datetime.now(UTC)
    project = cause.read_project(slug)
    settings = load_settings()
    stamp = started.strftime("%Y%m%d-%H%M%S-%f")
    # Never made anew: with an empty folder in the old place the backups would look lost. A drive
    # may take its time to wake up here: no page waits for an automatic backup
    target = _project_folder(slug, patient=True) / f"{slug}_{stamp}_{reason}{SUFFIX}"
    with _lock:
        archive.write_archive(slug, target, reason)
        if prune:
            _prune(slug, project, reason, settings.keep)
    info = _info(target, project)
    failures.clear(slug, started)
    return info


def auto_backup_safely(slug: str) -> None:
    """Backup after a chapter approval. Never fails the caller; the author learns of a failure from
    a note on the pages of the project (`status`)."""
    started = datetime.now(UTC)
    try:
        if load_settings().enabled:
            create_backup(slug, "auto")
    except Exception as exc:
        log.exception("Automatic backup of %s failed", slug)
        failures.record(slug, started, exc)


def status(slug: str) -> BackupStatus:
    """What the pages of a project say about its automatic backups. Never looks at the backup
    folder: no page waits for a drive because of it."""
    project = projects.get_project(slug)
    if not load_settings().enabled:
        return BackupStatus()
    # In this order: what failed before the last step ended must not be missed
    running = bool(hooks.following(slug))
    return BackupStatus(running=running, failure=failures.current(project))


def _info(path: Path, project: Project) -> BackupInfo:
    manifest, book_created_at = read_book(path)
    return BackupInfo(
        name=path.name,
        created_at=manifest.created_at,
        reason=manifest.reason,
        size=path.stat().st_size,
        chapters=manifest.stats.chapters,
        approved=manifest.stats.approved,
        words=manifest.stats.words,
        title=manifest.project.title,
        book_created_at=book_created_at,
        other_book=book_created_at != project.created_at,
    )


def list_backups(slug: str) -> list[BackupInfo]:
    project = projects.get_project(slug)
    result = []
    files = _files(slug)
    for path in files:
        try:
            result.append(_info(path, project))
        except (Exception, zipfile.BadZipFile):
            log.warning("Skipping unreadable backup %s", path)
    if len(result) < len(files):
        _project_folder(slug)  # Unplugged just now?
    return result


def backup_path(slug: str, name: str) -> Path:
    match = NAME_RE.fullmatch(name)
    if not match or match["slug"] != slug:
        raise not_found("backup.not_found", name=name)
    path = _project_folder(slug) / name
    if not path.is_file():
        raise not_found("backup.not_found", name=name)
    return path


def delete_backup(slug: str, name: str) -> None:
    """Delete this one file for good. The folder stays, also an empty one: it keeps the slug
    (`has_folder`), and deleting backups must not change which names are free."""
    projects.get_project(slug)
    with _lock:
        try:
            path = backup_path(slug, name)
            jsonfile.retry(path.unlink)
        except FileNotFoundError:
            _project_folder(slug)  # Unplugged just now?
            raise not_found("backup.not_found", name=name) from None
        except OSError:
            log.warning("Could not delete backup %s of %s", name, slug, exc_info=True)
            raise conflict("backup.not_deleted", name=name) from None
