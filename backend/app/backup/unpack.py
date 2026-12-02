"""Import: read, check and restore an archive (see `app.backup.archive` for series rules)."""

import hashlib
import json
import shutil
import sqlite3
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, BinaryIO

from app.backup.layout import (
    DB_FILE,
    MANIFEST,
    MAX_UNPACKED_BYTES,
    PREFIX,
    SERIES_DB,
    SERIES_FILE,
    SERIES_PREFIX,
    SLUG_RE,
    _staging_root,
)
from app.backup.models import (
    ARCHIVE_FORMAT,
    FORMAT_VERSION,
    ArchiveInfo,
    Manifest,
    ManifestFile,
    ManifestSeries,
    ManifestSource,
    Notice,
    RestoreResult,
)
from app.errors import bad_request, conflict
from app.migrations import Migration, migrate
from app.projects import store as projects
from app.projects.models import SHARED_FIELDS, Project, StyleSource

if TYPE_CHECKING:
    from app.series.models import Series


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
    """Make the restored project a volume of its series again (see `app.backup.archive`)."""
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
    from app.learning import exemplars
    from app.llm.tasks import run_safely

    run_safely(lambda: exemplars.refresh(slug), "Style examples could not be rebuilt after restore")
