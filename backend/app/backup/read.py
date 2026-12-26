"""Import, first half: open an archive, read its manifest and extract and verify its files."""

import errno
import hashlib
import json
import logging
import os
import sqlite3
import zipfile
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from pydantic import TypeAdapter

from app import jsonfile
from app.backup import layout
from app.backup.layout import (
    MANIFEST,
    MAX_UNPACKED_BYTES,
    PREFIX,
    SERIES_FILE,
    SERIES_PREFIX,
    SLUG_RE,
)
from app.backup.models import (
    ARCHIVE_FORMAT,
    FORMAT_VERSION,
    ArchiveInfo,
    ExistingProject,
    Manifest,
    ManifestFile,
)
from app.errors import bad_request
from app.migrations import Step, migrate
from app.projects import store as projects

log = logging.getLogger(__name__)


def _open(source: BinaryIO | Path) -> zipfile.ZipFile:
    try:
        # A virus scanner or a sync program opens a new file at once
        return jsonfile.retry(lambda: zipfile.ZipFile(source))
    except (zipfile.BadZipFile, OSError):
        raise bad_request("backup.invalid_archive") from None


def _manifest(zf: zipfile.ZipFile) -> Manifest:
    try:
        data = json.loads(zf.read(MANIFEST))
    except (KeyError, ValueError, zipfile.BadZipFile):
        raise bad_request("backup.invalid_archive") from None
    if not isinstance(data, dict) or data.get("format") != ARCHIVE_FORMAT:
        raise bad_request("backup.invalid_archive")
    version = data.get("format_version")
    if not isinstance(version, int) or version < 1:
        raise bad_request("backup.invalid_archive")
    if version > FORMAT_VERSION:
        raise bad_request(
            "backup.too_new",
            version=version,
            supported=FORMAT_VERSION,
            app_version=str(data.get("app_version", "")),
        )
    try:
        return Manifest.model_validate(data)
    except ValueError:
        raise bad_request("backup.invalid_archive") from None


def read_manifest(source: BinaryIO | Path) -> Manifest:
    with _open(source) as zf:
        return _manifest(zf)


def read_book(source: BinaryIO | Path) -> tuple[Manifest, datetime | None]:
    """The manifest, and when the archived project was created. That tells books apart: every
    archive has it in its project.yaml, and neither a new title nor a restore changes it. None
    if it cannot be read."""
    with _open(source) as zf:
        manifest = _manifest(zf)
        try:
            data = jsonfile.load_yaml(zf.read(PREFIX + projects.PROJECT_FILE).decode("utf-8"))
            created = TypeAdapter(datetime).validate_python(data["created_at"])
        except Exception:  # whatever is wrong with the file, the book is unknown
            log.warning("No creation time in backup %s", source, exc_info=True)
            created = None
    return manifest, created


def free_slug(base: str) -> str:
    """`base` itself unless a project has it: its backup folder may well be that of the archive
    to import, e.g. in a cloud-synced folder on a new computer."""
    if not (projects.projects_root() / base).exists():
        return base
    return projects.next_slug(base)


def inspect(source: BinaryIO | Path) -> ArchiveInfo:
    manifest, created = read_book(source)
    slug = manifest.project.slug
    here = projects.stored(slug) if SLUG_RE.fullmatch(slug) else None
    return ArchiveInfo(
        manifest=manifest,
        exists=here is not None,
        suggested_slug=free_slug(slug),
        book_created_at=created,
        existing=here
        and ExistingProject(
            title=here.title, created_at=here.created_at, other_book=here.created_at != created
        ),
    )


def _safe_member(name: str) -> tuple[str, str]:
    """(prefix, relative path) of an archive member, or an error for anything odd."""
    path = PurePosixPath(name)
    prefix = next((p for p in (PREFIX, SERIES_PREFIX) if name.startswith(p)), None)
    if (
        prefix is None
        or "\\" in name
        or path.is_absolute()
        or any(part in ("", ".", "..") for part in path.parts)
        or ":" in name
    ):
        raise bad_request("backup.corrupt", path=name)
    return prefix, name[len(prefix) :]


def _extract(zf: zipfile.ZipFile, groups: dict[str, tuple[list[ManifestFile], Path]]) -> None:
    """Extract every member and verify it against the file list of its group (by prefix)."""
    expected = {
        (prefix, f.path): (f, target) for prefix, (files, target) in groups.items() for f in files
    }
    seen: set[tuple[str, str]] = set()
    total = 0
    for info in zf.infolist():
        if info.filename == MANIFEST or info.is_dir():
            continue
        key = _safe_member(info.filename)
        found = expected.get(key)
        if found is None or info.file_size != found[0].size:
            raise bad_request("backup.corrupt", path=info.filename)
        entry, target = found
        total += info.file_size
        if total > MAX_UNPACKED_BYTES:
            raise bad_request("backup.too_large")
        destination = target / key[1]
        digest = hashlib.sha256()
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, destination.open("wb") as dst:
                for block in iter(lambda: src.read(1024 * 1024), b""):
                    digest.update(block)
                    dst.write(block)
        except OSError as exc:
            if exc.errno == errno.ENAMETOOLONG:
                raise bad_request("backup.path_too_long", path=key[1]) from None
            raise
        if digest.hexdigest() != entry.sha256:
            raise bad_request("backup.corrupt", path=info.filename)
        seen.add(key)
    missing = sorted(set(expected) - seen)
    if missing:
        raise bad_request("backup.corrupt", path="".join(missing[0]))
    if (PREFIX, projects.PROJECT_FILE) not in seen:
        raise bad_request("backup.corrupt", path=PREFIX + projects.PROJECT_FILE)
    if SERIES_PREFIX in groups and (SERIES_PREFIX, SERIES_FILE) not in seen:
        raise bad_request("backup.corrupt", path=SERIES_PREFIX + SERIES_FILE)


def require_short_paths(names: Iterable[str], folder: Path, code: str) -> None:
    """Refuses, with the error `code`, files whose path in `folder` this computer could not open."""
    longest = layout.longest_path()
    if longest is None:
        return
    root = len(os.path.abspath(folder)) + 1
    for name in names:
        # Windows counts UTF-16 units, and a part of a path has a limit of its own
        parts = [len(part.encode("utf-16-le", "replace")) // 2 for part in name.split("/")]
        if root + sum(parts) + len(parts) - 1 > longest or max(parts) > 255:
            # i18n-codes: backup.path_too_long variants.path_too_long
            raise bad_request(code, path=name)


def _check_db(path: Path, migrations: list[Step]) -> None:
    """Integrity check and schema upgrade of an older backup's database."""
    if not path.is_file():
        return
    conn = sqlite3.connect(path)
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise bad_request("backup.corrupt", path=path.name)
        migrate(conn, migrations)
    except sqlite3.DatabaseError:
        raise bad_request("backup.corrupt", path=path.name) from None
    finally:
        conn.close()
