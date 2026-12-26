"""Import: read, check and restore an archive (see `app.backup.archive` for series rules)."""

import logging
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

from app import jsonfile
from app.backup import swap
from app.backup.layout import (
    DB_FILE,
    PREFIX,
    SERIES_DB,
    SERIES_FILE,
    SERIES_PREFIX,
    SLUG_RE,
    _staging_root,
)
from app.backup.models import (
    Manifest,
    ManifestSeries,
    ManifestSource,
    Notice,
    RestoreResult,
)
from app.backup.read import (  # noqa: F401 (re-exported)
    _check_db,
    _extract,
    _manifest,
    _open,
    _safe_member,
    free_slug,
    inspect,
    read_manifest,
    require_short_paths,
)
from app.errors import bad_request, conflict
from app.llm.tasks import run_safely
from app.projects import store as projects
from app.projects.models import SHARED_FIELDS, Project, StyleSource

if TYPE_CHECKING:
    from app.backup import placed
    from app.series.models import Series


log = logging.getLogger(__name__)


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
        return model.model_validate(jsonfile.load_yaml(path.read_text("utf-8")))
    except (OSError, ValueError, yaml.YAMLError):
        raise bad_request("backup.corrupt", path=path.name) from None


def _write_yaml(path: Path, data: dict) -> None:
    jsonfile.write_yaml(path, data)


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


def _exists_here(series: "Series") -> bool:
    from app.series import store as series_store

    return (series_store.series_root() / series.slug / SERIES_FILE).is_file()


def _attach_series(
    series: "Series", folder: Path, manifest: ManifestSeries, slug: str, joined: swap.Joined
) -> list[Notice]:
    """Make the restored project a volume of its series again (see `app.backup.archive`)."""
    from app.backup import series_ids
    from app.series import bible as series_bible
    from app.series import store as series_store

    order = manifest.volumes
    target = series_store.series_root() / series.slug
    if _exists_here(series):
        local = series_store.get_series(series.slug)
        if slug in local.volumes:
            return []
        volumes = list(local.volumes)
        later = [v for v in order[order.index(slug) + 1 :] if v in volumes]
        joining = series_ids.joining(folder, series, local, slug)
        joined(series.slug, False)
        volumes.insert(volumes.index(later[0]) if later else len(volumes), slug)
        series_store.save(local, local.model_copy(update={"volumes": volumes}), joining)
        return []
    # New on this device: other volumes keep their place, unless their slug belongs to an
    # unrelated project here.
    root = projects.projects_root()
    volumes = [v for v in order if v == slug or not (root / v / projects.PROJECT_FILE).is_file()]
    series_bible.read_file(folder / SERIES_DB, series.volumes)  # Notes what the numbers stand for
    _write_yaml(
        folder / SERIES_FILE, series.model_copy(update={"volumes": volumes}).model_dump(mode="json")
    )
    joined(series.slug, True)
    # `target` can exist: the leftover of a series that has no series.yaml any more
    jsonfile.retry(lambda: swap.place(folder, target, keep=True))
    absent = [v for v in order if v != slug]
    if not absent:
        return []
    return [
        Notice(
            code="backup.series_volumes_missing",
            params={"series": series.title, "volumes": ", ".join(absent)},
        )
    ]


def _require_same_book(slug: str, archived: Project, confirmed: bool) -> None:
    """Refuses to replace a project with another book (see `read_book`) that nobody confirmed."""
    if confirmed:
        return
    current = projects.stored(slug)
    if current and current.created_at != archived.created_at:
        raise conflict("backup.other_book", title=current.title, other=archived.title)


@swap.working()
def restore(
    source: BinaryIO | Path,
    *,
    slug: str | None = None,
    replace: bool = False,
    other_book: bool = False,
) -> RestoreResult:
    """Import an archive as project `slug` (default: the slug in the archive).

    An existing project is only overwritten with `replace=True`, and with another book (see
    `read_book`) only if `other_book=True` confirms that; a safety backup of it is taken
    first."""
    from app.backup import auto, glossary_ids, placed, series_ids
    from app.generation import writing
    from app.series import store as series_store
    from app.variants import guards as variants
    from app.variants import restore as variant_restore

    with _open(source) as zf:
        manifest = _manifest(zf)
        slug = slug or manifest.project.slug
        if not SLUG_RE.fullmatch(slug):
            raise bad_request("backup.invalid_slug", slug=slug)
        destination = projects.projects_root() / slug
        exists = destination.exists()
        if exists and not replace:
            raise conflict("backup.slug_taken", slug=slug, suggestion=free_slug(slug))
        require_short_paths((f.path for f in manifest.files), destination, "backup.path_too_long")
        writing.require_none(slug)  # Its text would end up in the restored book
        staging = _staging_root() / f"import-{uuid.uuid4().hex[:8]}"
        work, series_work = staging / "p", staging / "s"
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
            if joins and exists and series_store.find_series_of(slug) is None:
                variants.require_no_variants(slug)
            project, missing_own = _prepare_project(work, manifest, slug, None if joins else series)

            warnings = variant_restore.check(project)
            _require_same_book(slug, project, other_book)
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

            # First the ID range: the mapping may add entries to the project's own Bible
            variant_restore.renew_ids(work / DB_FILE, project)
            if series is not None and not joins:
                here = series_store.series_of_volume(slug)
                series_ids.detach(work, series_work, series, manifest.project.slug, here)
            elif series is not None and _exists_here(series):
                warnings += series_ids.adopt(work, series_work, series, slug)
            glossary_ids.map_glossary(work, project)
            warnings += variant_restore.map_series(work, project)
            (work / projects.SCRIPT_DIR).mkdir(exist_ok=True)
            safety = None
            volume = glossary_ids.own_entries(slug) if joins else None
            if (destination / projects.PROJECT_FILE).is_file():
                safety = auto.create_backup(slug, "pre-restore", prune=False).name
            try:
                # Nothing is written again: the backup may have taken a while
                with (
                    writing.none_running(slug),
                    swap.replacing(destination, work, volume=volume) as joined,
                ):
                    if joins and series is not None and manifest.series is not None:
                        warnings += _attach_series(
                            series, series_work, manifest.series, slug, joined
                        )
            except PermissionError:
                log.warning("Could not put the project %s in place", slug, exc_info=True)
                raise conflict("backup.in_use", title=project.title) from None
            warnings += complete(slug, volume)
            placed.forget(slug)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    return RestoreResult(
        project=projects.get_project(slug),
        replaced=exists,
        warnings=warnings,
        safety_backup=safety,
    )


def complete(slug: str, volume: "placed.Entries | None") -> list[Notice]:
    """The project is in place, a volume unless `volume` is None (see `swap.replacing`). After a
    stop this is done once more. What fails for another project is only tried again after another
    import."""
    from app.backup import failures, glossary_ids
    from app.series import removal
    from app.variants import restore as variant_restore

    notices: list[Notice] = []
    failures.clear(slug)
    removal.forget_removal(slug)
    failure = "Projects waiting for another one could not be completed"
    run_safely(lambda: notices.extend(variant_restore.map_waiting()), failure)
    run_safely(glossary_ids.map_waiting, failure)
    if volume is not None:
        run_safely(lambda: glossary_ids.map_translations(slug, volume), failure)
    return notices


def after_restore(slug: str) -> None:
    """Rebuild the library entry of approved chapters (style examples) on this device."""
    from app.learning import exemplars
    from app.llm.tasks import run_safely

    run_safely(lambda: exemplars.refresh(slug), "Style examples could not be rebuilt after restore")
