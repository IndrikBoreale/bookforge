"""Project archives: one zip with a manifest and the complete project folder.

Layout:
    manifest.json        format, version, project summary, style sources, file checksums
    project/project.yaml project settings, Bible-independent metadata, style profile, genre
    project/project.db   consistent snapshot of the project database (chapters with all
                         versions, Story Bible, checks, glossary, translation jobs, ...)
    project/...          every other file of data/projects/<slug>/ (script, chapters, export)
    series/...           only for a volume of a series (M18): the series folder
                         data/series/<slug>/ with series.yaml and a snapshot of series.db

The project database is copied as a whole, so its internal IDs (chapter numbers,
entity IDs, glossary source IDs) stay consistent. Only references to things outside
the project are remapped on import: the project slug and the library items of the
style profile (resolved via sync ID or text fingerprint, like style templates).
Reference books and model weights live outside the project folder and are never
included.

Series: imported with its original slug, a volume rejoins its series. If the series does
not exist on this device, it is created from the archive with its full volume list, so
volume numbers stay right; missing volumes keep their place until they are imported too.
An existing series is never overwritten: it is shared with other volumes and usually
newer. Imported under another slug, the project becomes a standalone book that keeps
the series settings it had.
"""

import hashlib
import json
import re
import shutil
import sqlite3
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, BinaryIO

from app import __version__
from app.backup.models import (
    ARCHIVE_FORMAT,
    FORMAT_VERSION,
    ArchiveInfo,
    BackupReason,
    Manifest,
    ManifestFile,
    ManifestProject,
    ManifestSeries,
    ManifestSource,
    ManifestStats,
    Notice,
    RestoreResult,
)
from app.config import get_settings
from app.errors import bad_request, conflict
from app.migrations import Migration, migrate
from app.projects import store as projects
from app.projects.models import SHARED_FIELDS, Project, StyleProfile, StyleSource

if TYPE_CHECKING:
    from app.series.models import Series

MANIFEST = "manifest.json"
PREFIX = "project/"
DB_FILE = "project.db"
SERIES_PREFIX = "series/"
SERIES_FILE = "series.yaml"
SERIES_DB = "series.db"
# Never archived: SQLite side files and leftovers of atomic writes.
SKIP_SUFFIXES = ("-journal", "-wal", "-shm", ".tmp", ".part")
# Upper bound for the unpacked size, protects against zip bombs.
MAX_UNPACKED_BYTES = 4 * 1024**3
SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")


def _staging_root() -> Path:
    """Work folder for restores; same file system as the projects, so moves are atomic."""
    root = get_settings().bookforge_data / ".restore"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


# --- Export ----------------------------------------------------------------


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


def _folder_entries(folder: Path, db_name: str, work: Path) -> list[tuple[str, Path]]:
    """All files of a folder as (archive name, source path); the database as a snapshot."""
    entries = [
        (p.relative_to(folder).as_posix(), p)
        for p in sorted(folder.rglob("*"))
        if p.is_file() and p.name != db_name and not p.name.endswith(SKIP_SUFFIXES)
    ]
    if (folder / db_name).is_file():
        work.mkdir(parents=True, exist_ok=True)
        _snapshot_db(folder / db_name, work / db_name)
        entries.append((db_name, work / db_name))
    return entries


def _file_list(entries: list[tuple[str, Path]]) -> list[ManifestFile]:
    return [
        ManifestFile(path=name, size=path.stat().st_size, sha256=_sha256(path))
        for name, path in entries
    ]


def _series_entries(slug: str, work: Path) -> tuple[ManifestSeries | None, list[tuple[str, Path]]]:
    """The series folder of a volume (M18), or nothing for a standalone book."""
    from app.series import store as series_store

    series = series_store.find_series_of(slug)
    if series is None:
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


def write_archive(slug: str, target: Path, reason: BackupReason = "manual") -> Manifest:
    """Write the project as an archive to `target` (written via a temp file)."""
    project = projects.get_project(slug)
    folder = projects.project_dir(slug)
    target.parent.mkdir(parents=True, exist_ok=True)
    work = _staging_root() / f"export-{uuid.uuid4().hex}"
    work.mkdir()
    partial = target.with_name(target.name + ".part")
    try:
        entries = _folder_entries(folder, DB_FILE, work / "project")
        tables, stats = _db_summary(work / "project" / DB_FILE)
        series, series_entries = _series_entries(slug, work / "series")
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
            files=_file_list(entries),
            series=series,
        )
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(MANIFEST, manifest.model_dump_json(indent=2))
            for name, path in entries:
                zf.write(path, PREFIX + name)
            for name, path in series_entries:
                zf.write(path, SERIES_PREFIX + name)
        partial.replace(target)
        return manifest
    finally:
        partial.unlink(missing_ok=True)
        shutil.rmtree(work, ignore_errors=True)


# --- Reading and checking --------------------------------------------------


def _open(source: BinaryIO | Path) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(source)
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


def free_slug(base: str) -> str:
    root = projects.projects_root()
    if not (root / base).exists():
        return base
    stem = base[:58]
    n = 2
    while (root / f"{stem}-{n}").exists():
        n += 1
    return f"{stem}-{n}"


def inspect(source: BinaryIO | Path) -> ArchiveInfo:
    manifest = read_manifest(source)
    slug = manifest.project.slug
    exists = (projects.projects_root() / slug / projects.PROJECT_FILE).is_file()
    return ArchiveInfo(manifest=manifest, exists=exists, suggested_slug=free_slug(slug))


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
        destination.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        with zf.open(info) as src, destination.open("wb") as dst:
            for block in iter(lambda: src.read(1024 * 1024), b""):
                digest.update(block)
                dst.write(block)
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


def _check_db(path: Path, migrations: list[Migration]) -> None:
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


def _remap_sources(archived: list[ManifestSource]) -> tuple[list[StyleSource], list[str]]:
    from app.sync.templates import TemplateSource, _resolve

    sources = [
        TemplateSource(
            sync_id=s.sync_id,
            fingerprint=s.fingerprint,
            title=s.title or str(s.item_id),
            kind="own" if s.kind == "own" else "reference",
            weight=s.weight,
        )
        for s in archived
    ]
    return _resolve(sources)


def _read_yaml(path: Path, model):
    import yaml

    try:
        return model.model_validate(yaml.safe_load(path.read_text("utf-8")))
    except (OSError, ValueError, yaml.YAMLError):
        raise bad_request("backup.corrupt", path=path.name) from None


def _write_yaml(path: Path, data: dict) -> None:
    import yaml

    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), "utf-8")
    tmp.replace(path)


def _prepare_series(folder: Path, manifest: ManifestSeries) -> tuple["Series", list[str]]:
    """Check the archived series and map its style sources to this device."""
    from app.series.db import MIGRATIONS
    from app.series.models import Series

    _check_db(folder / SERIES_DB, MIGRATIONS)
    series = _read_yaml(folder / SERIES_FILE, Series)
    resolved, missing = _remap_sources(manifest.style_sources)
    profile = series.style_profile.model_copy(update={"sources": resolved})
    return series.model_copy(update={"style_profile": profile}), missing


def _prepare_project(
    folder: Path, manifest: Manifest, slug: str, standalone_of: "Series | None"
) -> tuple[Project, list[str]]:
    """Check project.yaml and the database, remap slug and style sources. A volume
    imported under another slug (`standalone_of` = its archived series) keeps the series
    settings it had, like a volume removed from its series."""
    from app.projects.db import MIGRATIONS

    _check_db(folder / DB_FILE, MIGRATIONS)
    project = _read_yaml(folder / projects.PROJECT_FILE, Project)
    resolved, missing = _remap_sources(manifest.style_sources)
    update: dict[str, object] = {
        "slug": slug,
        "updated_at": datetime.now(UTC),
        "style_profile": project.style_profile.model_copy(update={"sources": resolved}),
    }
    if standalone_of is not None:
        series = standalone_of
        update.update(language=series.language, genre=series.genre, series_overrides=[])
        for field in SHARED_FIELDS:
            if field not in project.series_overrides:
                update[field] = getattr(series, field)
        update.update(series=None, volume=None)
    project = project.model_copy(update=update)
    _write_yaml(folder / projects.PROJECT_FILE, project.model_dump(mode="json"))
    return project, missing


def _attach_series(
    series: "Series", folder: Path, manifest: ManifestSeries, slug: str
) -> list[Notice]:
    """Make the restored project a volume of its series again (see module docstring)."""
    from app.series import store as series_store

    order = manifest.volumes
    target = series_store.series_root() / series.slug
    if (target / SERIES_FILE).is_file():
        local = series_store.get_series(series.slug)
        if slug in local.volumes:
            return []
        volumes = list(local.volumes)
        later = [v for v in order[order.index(slug) + 1 :] if v in volumes]
        volumes.insert(volumes.index(later[0]) if later else len(volumes), slug)
        series_store._write(local.model_copy(update={"volumes": volumes}))
        return []
    # New on this device: other volumes keep their place, unless their slug belongs to an
    # unrelated project here.
    root = projects.projects_root()
    volumes = [v for v in order if v == slug or not (root / v / projects.PROJECT_FILE).is_file()]
    _write_yaml(
        folder / SERIES_FILE, series.model_copy(update={"volumes": volumes}).model_dump(mode="json")
    )
    folder.replace(target)
    absent = [v for v in order if v != slug]
    if not absent:
        return []
    return [
        Notice(
            code="backup.series_volumes_missing",
            params={"series": series.title, "volumes": ", ".join(absent)},
        )
    ]


def restore(
    source: BinaryIO | Path,
    *,
    slug: str | None = None,
    replace: bool = False,
) -> RestoreResult:
    """Import an archive as project `slug` (default: the slug in the archive).

    An existing project is only overwritten with `replace=True`; a safety backup of it
    is taken first."""
    from app.backup import auto

    with _open(source) as zf:
        manifest = _manifest(zf)
        slug = slug or manifest.project.slug
        if not SLUG_RE.fullmatch(slug):
            raise bad_request("backup.invalid_slug", slug=slug)
        destination = projects.projects_root() / slug
        exists = destination.exists()
        if exists and not replace:
            raise conflict("backup.slug_taken", slug=slug, suggestion=free_slug(slug))
        staging = _staging_root() / f"import-{uuid.uuid4().hex}"
        work, series_work = staging / "project", staging / "series"
        work.mkdir(parents=True)
        try:
            groups = {PREFIX: (manifest.files, work)}
            if manifest.series:
                groups[SERIES_PREFIX] = (manifest.series.files, series_work)
            _extract(zf, groups)

            series, missing = None, []
            if manifest.series:
                series, missing = _prepare_series(series_work, manifest.series)
            joins = series is not None and slug == manifest.project.slug
            project, missing_own = _prepare_project(work, manifest, slug, None if joins else series)

            warnings: list[Notice] = []
            missing = list(dict.fromkeys([*missing_own, *missing]))
            if missing:
                warnings.append(
                    Notice(code="backup.missing_sources", params={"titles": ", ".join(missing)})
                )
            if (
                project.translation_of
                and not (
                    projects.projects_root() / project.translation_of / projects.PROJECT_FILE
                ).is_file()
            ):
                warnings.append(
                    Notice(
                        code="backup.translation_source_missing",
                        params={"slug": project.translation_of},
                    )
                )
            if series is not None and not joins:
                warnings.append(
                    Notice(code="backup.series_not_joined", params={"series": series.title})
                )

            (work / projects.SCRIPT_DIR).mkdir(exist_ok=True)
            safety = None
            if exists:
                if (destination / projects.PROJECT_FILE).is_file():
                    safety = auto.create_backup(slug, "pre-restore", prune=False).name
                old = _staging_root() / f"old-{uuid.uuid4().hex}"
                destination.replace(old)
                try:
                    work.replace(destination)
                except OSError:
                    old.replace(destination)
                    raise
                shutil.rmtree(old, ignore_errors=True)
            else:
                work.replace(destination)
            if joins and series is not None and manifest.series is not None:
                warnings += _attach_series(series, series_work, manifest.series, slug)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    return RestoreResult(
        project=projects.get_project(slug),
        replaced=exists,
        warnings=warnings,
        safety_backup=safety,
    )


def after_restore(slug: str) -> None:
    """Rebuild the library entry of approved chapters (style examples) on this device."""
    import logging

    from app.learning import exemplars

    try:
        exemplars.refresh(slug)
    except Exception:
        logging.getLogger(__name__).exception("Style examples could not be rebuilt after restore")
