"""Automatic backups into a configurable folder (e.g. a cloud-synced one).

Layout: <folder>/<slug>/<slug>_<timestamp>_<reason>.bookforge.zip. Per project only the
newest `keep` backups are kept. Settings live in data/backup.json."""

import logging
import re
import threading
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from app.backup import archive
from app.backup.models import BackupInfo, BackupReason, BackupSettings, BackupSettingsOut
from app.config import get_settings
from app.errors import bad_request, not_found
from app.projects import store as projects

SETTINGS_FILE = "backup.json"
SUFFIX = ".bookforge.zip"
NAME_RE = re.compile(
    r"(?P<slug>[a-z0-9][a-z0-9-]{0,62})_(?P<stamp>\d{8}-\d{6}-\d{6})_(?P<reason>[a-z-]+)\.bookforge\.zip"
)
_lock = threading.Lock()
log = logging.getLogger(__name__)


def get_settings_file() -> Path:
    return get_settings().bookforge_data / SETTINGS_FILE


def load_settings() -> BackupSettings:
    path = get_settings_file()
    if not path.is_file():
        return BackupSettings()
    try:
        return BackupSettings.model_validate_json(path.read_text("utf-8"))
    except ValueError:
        log.warning("Invalid %s, using defaults", path)
        return BackupSettings()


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
    path = get_settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(data.model_dump_json(indent=2), "utf-8")
    tmp.replace(path)
    return settings_out(data)


def _project_folder(slug: str) -> Path:
    return backup_root() / slug


def _files(slug: str) -> list[Path]:
    folder = _project_folder(slug)
    if not folder.is_dir():
        return []
    files = [p for p in folder.iterdir() if p.is_file() and NAME_RE.fullmatch(p.name)]
    # The timestamp in the name sorts chronologically; newest first.
    return sorted(files, key=lambda p: NAME_RE.fullmatch(p.name)["stamp"], reverse=True)


def _prune(slug: str, keep: int) -> None:
    for old in _files(slug)[keep:]:
        try:
            old.unlink()
        except OSError:
            log.warning("Could not delete old backup %s", old)


def create_backup(slug: str, reason: BackupReason = "manual", prune: bool = True) -> BackupInfo:
    """Write a backup; `prune=False` keeps all older ones (used before a restore)."""
    projects.get_project(slug)
    settings = load_settings()
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
    target = backup_root(settings) / slug / f"{slug}_{stamp}_{reason}{SUFFIX}"
    with _lock:
        try:
            archive.write_archive(slug, target, reason)
        except OSError:
            raise bad_request("backup.folder_invalid", folder=str(target.parent)) from None
        if prune:
            _prune(slug, settings.keep)
    return _info(target)


def auto_backup_safely(slug: str) -> None:
    """Backup after a chapter approval. Never fails the caller."""
    if not load_settings().enabled:
        return
    try:
        create_backup(slug, "auto")
    except Exception:
        log.exception("Automatic backup of %s failed", slug)


def _info(path: Path) -> BackupInfo:
    manifest = archive.read_manifest(path)
    return BackupInfo(
        name=path.name,
        created_at=manifest.created_at,
        reason=manifest.reason,
        size=path.stat().st_size,
        chapters=manifest.stats.chapters,
        approved=manifest.stats.approved,
        words=manifest.stats.words,
    )


def list_backups(slug: str) -> list[BackupInfo]:
    result = []
    for path in _files(slug):
        try:
            result.append(_info(path))
        except (Exception, zipfile.BadZipFile):
            log.warning("Skipping unreadable backup %s", path)
    return result


def backup_path(slug: str, name: str) -> Path:
    match = NAME_RE.fullmatch(name)
    if not match or match["slug"] != slug:
        raise not_found("backup.not_found", name=name)
    path = _project_folder(slug) / name
    if not path.is_file():
        raise not_found("backup.not_found", name=name)
    return path
