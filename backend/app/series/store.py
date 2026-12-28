"""Storage of series in the file system: data/series/<slug>/series.yaml (+ series.db).

The series is the single source of truth for which projects are its volumes and in which
order. Projects only store which shared fields they override; everything else is resolved
on read (see resolve())."""

import logging
import re
from datetime import UTC, datetime
from pathlib import Path

from app import jsonfile
from app.appendix import service as appendix
from app.clarify import store as clarify
from app.config import get_settings
from app.errors import AppError, bad_request, conflict, not_found
from app.hooks import keeps_slug
from app.llm.tasks import error_code
from app.projects import store as projects
from app.projects.models import SHARED_FIELDS, BookInfo, Project, ProjectCreate, SharedField
from app.relations import store as relations
from app.series import glossary, order
from app.series.models import (
    MissingVolume,
    NextVolume,
    Series,
    SeriesCreate,
    SeriesDetail,
    SeriesUpdate,
    VolumeInfo,
)
from app.timeline import store as timeline
from app.variants import guards as variants

log = logging.getLogger(__name__)

SERIES_FILE = "series.yaml"


def series_root() -> Path:
    root = get_settings().bookforge_data / "series"
    root.mkdir(parents=True, exist_ok=True)
    return root


def series_dir(slug: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", slug):
        raise not_found("series.not_found", slug=slug)
    path = series_root() / slug
    if not (path / SERIES_FILE).is_file():
        raise not_found("series.not_found", slug=slug)
    return path


def _write(series: Series) -> None:
    path = series_root() / series.slug
    path.mkdir(parents=True, exist_ok=True)
    jsonfile.write_yaml(path / SERIES_FILE, series.model_dump(mode="json"))


def _read(path: Path) -> Series | None:
    """None without a file, also if the series is deleted at this moment. A file that cannot
    be read is an error, never a missing series."""
    try:
        text = jsonfile.read_text(path / SERIES_FILE)
    except (FileNotFoundError, NotADirectoryError):
        return None
    return Series.model_validate(jsonfile.load_yaml(text))


def list_series() -> list[Series]:
    items = [series for p in series_root().iterdir() if (series := _read(p)) is not None]
    return sorted(items, key=lambda s: s.updated_at, reverse=True)


def get_series(slug: str) -> Series:
    series = _read(series_dir(slug))
    if series is None:
        raise not_found("series.not_found", slug=slug)
    return series


def series_of_volume(project_slug: str, among: list[Series] | None = None) -> Series | None:
    """The series that lists the project itself as a volume, out of `among` or all."""
    found = list_series() if among is None else among
    return next((s for s in found if project_slug in s.volumes), None)


@keeps_slug
def is_volume(project_slug: str) -> bool:
    """Also a volume that is not on this device yet: a new project would take its place."""
    return series_of_volume(project_slug) is not None


def find_series_of(project_slug: str) -> Series | None:
    """The series a project reads; a plot variant (M31) reads its original's and is not in
    `volumes` itself."""
    return series_of_volume(projects.book_of(project_slug))


def save(series: Series, updated: Series, joining: order.Joining | None = None) -> None:
    """With another list of volumes the series Bible follows it."""
    if updated.volumes == series.volumes:
        with order.lock:  # A volume may have joined or left since `series` was read
            volumes = get_series(series.slug).volumes
            _write(updated.model_copy(update={"volumes": volumes}))
    else:
        order.reorder(series, updated, joining)


def _touch(series: Series, **update: object) -> Series:
    updated = series.model_copy(update={**update, "updated_at": datetime.now(UTC)})
    save(series, updated)
    return updated


def _append(slug: str, project_slug: str) -> Series:
    with order.lock:  # Making the project may have taken a while
        series = get_series(slug)
        return _touch(series, volumes=[*series.volumes, project_slug])


# --- Resolving volumes --------------------------------------------------------


def _shared_value(series: Series, field: SharedField) -> object:
    value = getattr(series, field)
    return value.model_copy(deep=True) if hasattr(value, "model_copy") else list(value)


def resolve(project: Project, among: list[Series] | None = None) -> Project:
    """Fill in series membership and the shared settings the volume doesn't override. A plot
    variant takes the place of its original."""
    book = project.variant_of or project.slug
    series = series_of_volume(book, among)
    if series is None:
        if project.series is None and project.volume is None:
            return project
        return project.model_copy(update={"series": None, "volume": None})
    update: dict[str, object] = {
        "series": series.slug,
        "volume": series.volumes.index(book) + 1,
        "language": series.language,
        "genre": series.genre,
    }
    for field in SHARED_FIELDS:
        if field not in project.series_overrides:
            update[field] = _shared_value(series, field)
    return project.model_copy(update=update)


def track_overrides(before: Project, updated: Project, changes: dict) -> Project:
    """A volume that changes a shared field overrides it for itself. Setting it back to
    the series value removes the override again."""
    series = get_series(before.series or "")
    for key in ("language", "genre"):
        if key in changes and getattr(updated, key) != getattr(series, key):
            raise bad_request("series.shared_setting", field=key)
    overrides = list(before.series_overrides)
    for field in SHARED_FIELDS:
        if field not in changes:
            continue
        if getattr(updated, field) == getattr(series, field):
            if field in overrides:
                overrides.remove(field)
        elif field not in overrides:
            overrides.append(field)
    return updated.model_copy(update={"series_overrides": overrides})


# --- Series CRUD ---------------------------------------------------------------


def _standalone(project: Project) -> None:
    projects.require_original(project, "series.translation_volume")
    variants.refuse_variant(project, "variants.no_volume")
    if project.series:
        raise conflict("series.already_volume", series=project.series)
    variants.require_no_variants(project.slug)


def _forget_former_series(slug: str) -> None:
    """The new series reuses the IDs of the former one."""
    from app.series import removal

    removal.forget_removal(slug)  # It would leave the new series at the next start
    timeline.forget_series_states(slug)
    for feature in (relations, clarify, appendix, glossary):
        feature.forget_series(slug)


def create_series(data: SeriesCreate) -> Series:
    slug = data.slug or projects.slugify(data.title)
    if (series_root() / slug).exists():
        raise conflict("series.slug_taken", slug=slug)
    base: dict[str, object] = {"title": data.title, "description": data.description}
    volumes: list[str] = []
    if data.from_project:
        project = projects.get_project(data.from_project)
        _standalone(project)
        if project.genre is None:
            raise bad_request("project.genre_missing")
        _forget_former_series(project.slug)
        base.update(language=project.language, genre=project.genre)
        for field in SHARED_FIELDS:
            base[field] = getattr(project, field)
        volumes = [project.slug]
    else:
        if data.genre is None:
            raise bad_request("series.genre_required")
        base.update(language=data.language or "de", genre=data.genre)
    series = Series(slug=slug, volumes=volumes, **base)
    _write(series)
    if volumes:
        project = projects.get_project(volumes[0])
        projects.replace_project(project.model_copy(update={"series_overrides": []}))
    return series


def update_series(slug: str, data: SeriesUpdate) -> Series:
    series = get_series(slug)
    changes = data.model_dump(exclude_unset=True)
    if "volumes" in changes and (
        changes["volumes"] is None or sorted(changes["volumes"]) != sorted(series.volumes)
    ):
        raise bad_request("series.volumes_mismatch")
    changes = {k: v for k, v in changes.items() if v is not None}
    merged = Series.model_validate(
        {**series.model_dump(mode="json"), **changes, "updated_at": datetime.now(UTC)}
    )
    from app.genres.service import validate_settings

    extras = [g for g in merged.extra_genres if g != merged.genre]
    merged.extra_genres = [g for i, g in enumerate(extras) if g not in extras[:i]]
    validate_settings(merged.genre, merged.genre_settings, merged.language, merged.extra_genres)
    save(series, merged)
    return merged


# --- Volumes -------------------------------------------------------------------


def require_volume(series: Series, project_slug: str) -> None:
    variants.refuse_series_write(project_slug)
    if project_slug not in series.volumes:
        raise not_found("series.volume_not_found", slug=project_slug)


def _volume(series: Series, project_slug: str) -> Project:
    require_volume(series, project_slug)
    return projects.get_project(project_slug)


def volume_here(project_slug: str) -> Project | None:
    """None if the volume is not on this computer, or its folder is being replaced right now. One
    that cannot be read is an error, never missing."""
    try:
        return projects.get_project(project_slug)
    except FileNotFoundError:
        return None
    except AppError as exc:
        if error_code(exc) != "project.not_found":
            raise
        return None


def add_volume(slug: str, project_slug: str) -> Series:
    series = get_series(slug)
    project = projects.get_project(project_slug)
    _standalone(project)
    if project.language != series.language:
        raise bad_request("series.language_mismatch")
    if project.genre is not None and project.genre != series.genre:
        raise bad_request("series.genre_mismatch")
    _forget_former_series(project.slug)
    # A finished book keeps its own settings where they differ from the series.
    overrides = [f for f in SHARED_FIELDS if getattr(project, f) != getattr(series, f)]
    projects.replace_project(
        project.model_copy(update={"genre": series.genre, "series_overrides": overrides})
    )
    return _append(slug, project.slug)


def _previous(series: Series) -> Project | None:
    """The last volume that is on this computer."""
    from app.series import removal

    return next((p for v in reversed(series.volumes) if (p := removal.here(v))), None)


def append_new_volume(series: Series, title: str, project_slug: str | None = None) -> Project:
    """Create a project after the last volume: series settings, author details of the
    previous volume."""
    previous = _previous(series)
    project = projects.create_project(
        ProjectCreate(
            title=title,
            slug=project_slug,
            language=series.language,
            genre=series.genre,
            description="",
            book=BookInfo(
                author=previous.book.author,
                imprint=previous.book.imprint,
                about_author=previous.book.about_author,
            )
            if previous
            else BookInfo(),
            dictionary=previous.dictionary if previous else [],
        )
    )
    _append(series.slug, project.slug)
    return project


def next_volume(slug: str, data: NextVolume) -> Project:
    """Start a new volume after the last one: same series settings, same author details."""
    from app.series import recap

    series = get_series(slug)
    previous = _previous(series)
    project = append_new_volume(series, data.title, data.slug)
    if previous is not None and not recap.get_summary(slug, previous.slug).summary:
        try:
            recap.generate_summary(slug, previous.slug)
        except Exception:
            # Optional: the recap falls back to the chapter summaries.
            log.warning("Volume summary for %s not generated", previous.slug, exc_info=True)
    return projects.get_project(project.slug)


def adopt_settings(slug: str, project_slug: str, fields: list[SharedField] | None) -> Series:
    """Make a volume's own settings the series settings (for all volumes without override)."""
    series = get_series(slug)
    project = _volume(series, project_slug)
    chosen = fields if fields is not None else list(project.series_overrides)
    update = {f: getattr(project, f) for f in chosen}
    series = _touch(series, **update)
    remaining = [f for f in project.series_overrides if f not in chosen]
    projects.replace_project(project.model_copy(update={"series_overrides": remaining}))
    return series


def reset_overrides(slug: str, project_slug: str, fields: list[SharedField] | None) -> Project:
    series = get_series(slug)
    project = _volume(series, project_slug)
    remaining = [f for f in project.series_overrides if fields is not None and f not in fields]
    projects.replace_project(project.model_copy(update={"series_overrides": remaining}))
    return projects.get_project(project_slug)


def detail(series: Series) -> SeriesDetail:
    from app.chapters import store as chapters
    from app.series import recap, removal

    infos, missing = [], []
    for number, volume in enumerate(series.volumes, start=1):
        project = volume_here(volume)
        if project is None:
            files_here = removal.files_here(volume)
            missing.append(MissingVolume(number=number, slug=volume, files_here=files_here))
            continue
        chapter_list = chapters.list_chapters(volume)
        approved = sum(1 for c in chapter_list if c.status == "approved")
        summary = recap.get_summary(series.slug, volume)
        infos.append(
            VolumeInfo(
                number=number,
                slug=volume,
                title=project.title,
                chapters=len(chapter_list),
                approved=approved,
                overrides=project.series_overrides,
                imported=project.imported,
                finished=project.finished,
                summary=summary.summary,
                summary_generated=summary.generated,
                summary_outdated=bool(summary.summary) and summary.approved_chapters != approved,
            )
        )
    return SeriesDetail(
        **series.model_dump(),
        volume_info=infos,
        missing_volumes=missing,
        progress=_progress(infos),
    )


def _progress(infos: list[VolumeInfo]) -> float:
    if not infos:
        return 0.0
    done = [1.0 if v.finished else v.approved / v.chapters if v.chapters else 0.0 for v in infos]
    return sum(done) / len(infos)
