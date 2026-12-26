"""Export: write a project (and its series folder) as an archive."""

import hashlib
import logging
import os
import shutil
import sqlite3
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from app import __version__, jsonfile
from app.backup import cause
from app.backup.layout import (
    DB_FILE,
    MANIFEST,
    PREFIX,
    SERIES_DB,
    SERIES_ENTRIES,
    SERIES_PREFIX,
    SKIP_FILES,
    SKIP_SUFFIXES,
    SLUG_RE,
    _staging_root,
)
from app.backup.models import (
    ARCHIVE_FORMAT,
    FORMAT_VERSION,
    ArchivedEntries,
    BackupReason,
    Manifest,
    ManifestFile,
    ManifestProject,
    ManifestSeries,
    ManifestSource,
    ManifestStats,
)
from app.config import get_settings
from app.errors import not_found
from app.projects import store as projects
from app.projects.models import StyleProfile

log = logging.getLogger(__name__)

# A folder is copied again when a file vanished meanwhile
COPY_ATTEMPTS = 5


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _snapshot_db(source: Path, target: Path) -> None:
    """Copy the database with SQLite's backup API (consistent even during writes)."""
    src = sqlite3.connect(source, timeout=30)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def _db_summary(path: Path) -> tuple[dict[str, int], ManifestStats]:
    if not path.is_file():
        return {}, ManifestStats()
    conn = sqlite3.connect(path)
    try:
        tables = {
            name: conn.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
            for (name,) in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
                " AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        }
        stats = ManifestStats(
            chapters=tables.get("chapters", 0),
            versions=tables.get("chapter_versions", 0),
            entities=tables.get("entities", 0),
        )
        if "chapters" in tables:
            stats.approved = conn.execute(
                "SELECT count(*) FROM chapters WHERE status = 'approved'"
            ).fetchone()[0]
        if "chapter_versions" in tables:
            latest = conn.execute(
                "SELECT v.content FROM chapter_versions v JOIN ("
                " SELECT chapter, max(version) AS version FROM chapter_versions GROUP BY chapter"
                ") m ON m.chapter = v.chapter AND m.version = v.version"
            ).fetchall()
            stats.words = sum(len(content.split()) for (content,) in latest)
    finally:
        conn.close()
    return tables, stats


def _style_sources(profile: StyleProfile) -> list[ManifestSource]:
    from app.db import connect
    from app.library import store as library

    sources = []
    for source in profile.sources:
        with connect() as conn:
            row = conn.execute(
                "SELECT title, kind, sync_id FROM library_items WHERE id = ?", (source.item_id,)
            ).fetchone()
        if row is None:
            continue
        sources.append(
            ManifestSource(
                item_id=source.item_id,
                sync_id=row["sync_id"] if row["kind"] == "own" else None,
                fingerprint=library.fingerprint(source.item_id),
                title=row["title"],
                kind=row["kind"],
                weight=source.weight,
            )
        )
    return sources


def _files(folder: Path) -> list[Path]:
    """Every file below `folder`. Unlike `rglob`, a folder that cannot be read is an error."""

    def fail(error: OSError) -> None:
        raise error

    walk = os.walk(folder, onerror=fail)
    paths = sorted(Path(root) / name for root, _dirs, names in walk for name in names)
    return [path for path in paths if path.exists() or not path.is_symlink()]


def _copy_files(folder: Path, db_name: str, copies: Path) -> list[tuple[str, Path]]:
    """The copies have numbers for names: their paths are never longer than Windows allows."""
    entries = []
    copies.mkdir(parents=True)
    for path in jsonfile.retry(lambda: _files(folder)):
        name = path.relative_to(folder).as_posix()
        if path.name == db_name or path.name.endswith(SKIP_SUFFIXES) or name in SKIP_FILES:
            continue
        copy = copies / str(len(entries))
        try:
            jsonfile.copy(path, copy)
        except OSError as exc:
            exc.filename = exc.filename or str(path)  # Windows leaves it out for a locked file
            raise
        entries.append((name, copy))
    return entries


def _folder_entries(folder: Path, db_name: str, work: Path) -> list[tuple[str, Path]]:
    """All files of a folder as (archive name, path of a copy in `work`); the database as a
    snapshot. Copies, because the files may be replaced between reading their checksum and
    their content. A file that vanished since the listing may only have a new name, so the
    folder is copied again; one that cannot be read is an error, never left out."""
    for attempt in range(1, COPY_ATTEMPTS + 1):
        copies = work / f"files{attempt}"
        try:
            entries = _copy_files(folder, db_name, copies)
            break
        except FileNotFoundError:
            if attempt == COPY_ATTEMPTS:
                raise
            shutil.rmtree(copies, ignore_errors=True)
    if (folder / db_name).is_file():
        work.mkdir(parents=True, exist_ok=True)
        try:
            _snapshot_db(folder / db_name, work / db_name)
        except sqlite3.Error as exc:
            raise cause.database_error(exc, folder / db_name) from exc
        entries.append((db_name, work / db_name))
    return entries


def _file_list(entries: list[tuple[str, Path]]) -> list[ManifestFile]:
    return [
        ManifestFile(path=name, size=path.stat().st_size, sha256=_sha256(path))
        for name, path in entries
    ]


def _series_entries(slug: str, work: Path) -> tuple[ManifestSeries | None, list[tuple[str, Path]]]:
    """The series folder of a volume (M18), or nothing for a standalone book and for a plot
    variant (M31), which is no volume itself."""
    from app.series import store as series_store

    series = series_store.find_series_of(slug)
    if series is None or projects.is_variant(slug):
        return None, []
    entries = _folder_entries(series_store.series_dir(series.slug), SERIES_DB, work)
    manifest = ManifestSeries(
        slug=series.slug,
        title=series.title,
        volume=series.volumes.index(slug) + 1,
        volumes=list(series.volumes),
        style_sources=_style_sources(series.style_profile),
        files=_file_list(entries),
    )
    return manifest, entries


def _seen_entries(slug: str, work: Path) -> list[tuple[str, Path]]:
    """What a restore needs to map the series entries a plot variant (M31) or the glossary of a
    translation refers to. A project that still waits for its original has this file in its
    folder, with the IDs it still uses."""
    from app.series import bible, store
    from app.variants import guards

    source = projects.get_project(slug).translation_of
    if source is None and not projects.is_variant(slug):
        return []
    reader = source or slug
    series = store.find_series_of(reader)
    waiting = projects.project_dir(slug) / SERIES_ENTRIES
    if series is None or waiting.is_file():
        return []
    entries = guards.seen_entries(reader, bible.list_entities(series.slug))
    path = work / SERIES_ENTRIES
    jsonfile.write_model(
        path, ArchivedEntries(title=series.title, volumes=series.volumes, entries=entries)
    )
    return [(SERIES_ENTRIES, path)]


def write_archive(slug: str, target: Path, reason: BackupReason = "manual") -> Manifest:
    """Write the project as an archive to `target` (written via a temp file). An error names what
    is in the way (`backup/cause.py`)."""
    if not SLUG_RE.fullmatch(slug):
        raise not_found("project.not_found", slug=slug)
    project = cause.read_project(slug)
    folder = projects.project_dir(slug)
    with cause.writing(target.parent):
        target.parent.mkdir(parents=True, exist_ok=True)
    with cause.reading(project.title, folder):
        work = _staging_root() / f"export-{uuid.uuid4().hex}"
        work.mkdir()
    partial = target.with_name(target.name + ".part")
    try:
        with cause.reading(project.title, folder):
            entries = _folder_entries(folder, DB_FILE, work / "project")
            entries += _seen_entries(slug, work / "project")
            tables, stats = _db_summary(work / "project" / DB_FILE)
            series, series_entries = _series_entries(slug, work / "series")
            files = _file_list(entries)
        manifest = Manifest(
            format=ARCHIVE_FORMAT,
            format_version=FORMAT_VERSION,
            app_version=__version__,
            created_at=datetime.now(UTC),
            reason=reason,
            device=get_settings().bookforge_device_name,
            project=ManifestProject(
                slug=project.slug,
                title=project.title,
                language=project.language,
                genre=project.genre,
                translation_of=project.translation_of,
            ),
            stats=stats,
            tables=tables,
            style_sources=_style_sources(project.style_profile),
            files=files,
            series=series,
        )
        with cause.writing(target.parent):
            with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr(MANIFEST, manifest.model_dump_json(indent=2))
                for name, path in entries:
                    zf.write(path, PREFIX + name)
                for name, path in series_entries:
                    zf.write(path, SERIES_PREFIX + name)
            jsonfile.retry(lambda: partial.replace(target))
        return manifest
    finally:
        try:
            partial.unlink(missing_ok=True)
        except OSError:  # The drive is gone: must not hide the error that tells so
            log.warning("%s could not be deleted", partial, exc_info=True)
        shutil.rmtree(work, ignore_errors=True)
