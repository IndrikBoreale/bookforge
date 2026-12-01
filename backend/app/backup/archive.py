"""Project archives: one zip with a manifest and the complete project folder.

Layout:
    manifest.json        format, version, project summary, style sources, file checksums
    project/project.yaml project settings, Bible-independent metadata, style profile, genre
    project/project.db   consistent snapshot of the project database (chapters with all
                         versions, Story Bible, checks, glossary, translation jobs, ...)
    project/...          every other file of data/projects/<slug>/ (script, chapters, export)

The project database is copied as a whole, so its internal IDs (chapter numbers,
entity IDs, glossary source IDs) stay consistent. Only references to things outside
the project are remapped on import: the project slug and the library items of the
style profile (resolved via sync ID or text fingerprint, like style templates).
Reference books and model weights live outside the project folder and are never
included.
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
from typing import BinaryIO

from app import __version__
from app.backup.models import (
    ARCHIVE_FORMAT,
    FORMAT_VERSION,
    ArchiveInfo,
    BackupReason,
    Manifest,
    ManifestFile,
    ManifestProject,
    ManifestSource,
    ManifestStats,
    Notice,
    RestoreResult,
)
from app.config import get_settings
from app.errors import bad_request, conflict
from app.projects import store as projects
from app.projects.models import Project, StyleSource

MANIFEST = "manifest.json"
PREFIX = "project/"
DB_FILE = "project.db"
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


def _style_sources(project: Project) -> list[ManifestSource]:
    from app.db import connect
    from app.library import store as library

    sources = []
    for source in project.style_profile.sources:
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


def _project_files(folder: Path) -> list[Path]:
    return sorted(
        p
        for p in folder.rglob("*")
        if p.is_file() and p.name != DB_FILE and not p.name.endswith(SKIP_SUFFIXES)
    )


def write_archive(slug: str, target: Path, reason: BackupReason = "manual") -> Manifest:
    """Write the project as an archive to `target` (written via a temp file)."""
    project = projects.get_project(slug)
    folder = projects.project_dir(slug)
    target.parent.mkdir(parents=True, exist_ok=True)
    work = _staging_root() / f"export-{uuid.uuid4().hex}"
    work.mkdir()
    partial = target.with_name(target.name + ".part")
    try:
        snapshot = work / DB_FILE
        if (folder / DB_FILE).is_file():
            _snapshot_db(folder / DB_FILE, snapshot)
        tables, stats = _db_summary(snapshot)
        entries: list[tuple[str, Path]] = [
            (p.relative_to(folder).as_posix(), p) for p in _project_files(folder)
        ]
        if snapshot.is_file():
            entries.append((DB_FILE, snapshot))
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
            style_sources=_style_sources(project),
            files=[
                ManifestFile(path=name, size=path.stat().st_size, sha256=_sha256(path))
                for name, path in entries
            ],
        )
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(MANIFEST, manifest.model_dump_json(indent=2))
            for name, path in entries:
                zf.write(path, PREFIX + name)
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


def _safe_member(name: str) -> str:
    """Relative path inside the project folder, or an error for anything odd."""
    path = PurePosixPath(name)
    if (
        not name.startswith(PREFIX)
        or "\\" in name
        or path.is_absolute()
        or any(part in ("", ".", "..") for part in path.parts)
        or ":" in name
    ):
        raise bad_request("backup.corrupt", path=name)
    return name[len(PREFIX) :]


def _extract(zf: zipfile.ZipFile, manifest: Manifest, target: Path) -> None:
    expected = {f.path: f for f in manifest.files}
    seen: set[str] = set()
    total = 0
    for info in zf.infolist():
        if info.filename == MANIFEST or info.is_dir():
            continue
        relative = _safe_member(info.filename)
        entry = expected.get(relative)
        if entry is None or info.file_size != entry.size:
            raise bad_request("backup.corrupt", path=relative)
        total += info.file_size
        if total > MAX_UNPACKED_BYTES:
            raise bad_request("backup.too_large")
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        with zf.open(info) as src, destination.open("wb") as dst:
            for block in iter(lambda: src.read(1024 * 1024), b""):
                digest.update(block)
                dst.write(block)
        if digest.hexdigest() != entry.sha256:
            raise bad_request("backup.corrupt", path=relative)
        seen.add(relative)
    missing = sorted(set(expected) - seen)
    if missing:
        raise bad_request("backup.corrupt", path=missing[0])
    if projects.PROJECT_FILE not in seen:
        raise bad_request("backup.corrupt", path=projects.PROJECT_FILE)


def _check_db(path: Path) -> None:
    """Integrity check and schema upgrade of an older backup's database."""
    from app.projects.db import SCHEMA

    if not path.is_file():
        return
    conn = sqlite3.connect(path)
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise bad_request("backup.corrupt", path=DB_FILE)
        conn.executescript(SCHEMA)
        conn.commit()
    except sqlite3.DatabaseError:
        raise bad_request("backup.corrupt", path=DB_FILE) from None
    finally:
        conn.close()


def _remap_sources(manifest: Manifest) -> tuple[list[StyleSource], list[str]]:
    from app.sync.templates import TemplateSource, _resolve

    sources = [
        TemplateSource(
            sync_id=s.sync_id,
            fingerprint=s.fingerprint,
            title=s.title or str(s.item_id),
            kind="own" if s.kind == "own" else "reference",
            weight=s.weight,
        )
        for s in manifest.style_sources
    ]
    return _resolve(sources)


def _prepare_project(folder: Path, manifest: Manifest, slug: str) -> tuple[Project, list[Notice]]:
    import yaml

    try:
        data = yaml.safe_load((folder / projects.PROJECT_FILE).read_text("utf-8"))
        project = Project.model_validate(data)
    except (ValueError, yaml.YAMLError):
        raise bad_request("backup.corrupt", path=projects.PROJECT_FILE) from None
    warnings: list[Notice] = []
    resolved, missing = _remap_sources(manifest)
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
                code="backup.translation_source_missing", params={"slug": project.translation_of}
            )
        )
    project = project.model_copy(
        update={
            "slug": slug,
            "updated_at": datetime.now(UTC),
            "style_profile": project.style_profile.model_copy(update={"sources": resolved}),
        }
    )
    tmp = folder / (projects.PROJECT_FILE + ".tmp")
    tmp.write_text(
        yaml.safe_dump(project.model_dump(mode="json"), allow_unicode=True, sort_keys=False),
        "utf-8",
    )
    tmp.replace(folder / projects.PROJECT_FILE)
    return project, warnings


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
        work = _staging_root() / f"import-{uuid.uuid4().hex}"
        work.mkdir()
        try:
            _extract(zf, manifest, work)
            _check_db(work / DB_FILE)
            project, warnings = _prepare_project(work, manifest, slug)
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
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return RestoreResult(project=project, replaced=exists, warnings=warnings, safety_backup=safety)


def after_restore(slug: str) -> None:
    """Rebuild the library entry of approved chapters (style examples) on this device."""
    import logging

    from app.learning import exemplars

    try:
        exemplars.refresh(slug)
    except Exception:
        logging.getLogger(__name__).exception("Style examples could not be rebuilt after restore")
