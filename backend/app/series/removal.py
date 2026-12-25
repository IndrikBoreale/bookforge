"""Deletes a series; its volumes become standalone books. Also what a volume keeps of a series it
leaves."""

import logging

from app.backup import swap
from app.bible import store as volume_bible
from app.errors import AppError, conflict
from app.projects import store as projects
from app.projects.models import Project
from app.series import bible, store
from app.series.models import VolumeEntity
from app.variants import guards as variants

log = logging.getLogger(__name__)

# Entries copied to a volume: ID in the series, ID in the volume's own Bible
type Copied = list[tuple[int, int]]


def copy_entries(entities: list[VolumeEntity], project_slug: str, copied: Copied) -> None:
    """When a volume leaves the series it keeps the entries it could see. `copied` grows with
    every entry, so that `_undo` knows them if a later one fails."""
    for e in entities:
        try:
            created = volume_bible.create_entity(project_slug, bible.as_own(e, project_slug))
        except AppError:
            log.info("Series entry %s already exists in %s", e.name, project_slug)
            continue
        copied.append((e.id, created.id))
        bible.remap(project_slug, -e.id, created.id)


def standalone(project: Project) -> Project:
    """With the effective settings, which are its own now."""
    return project.model_copy(update={"series": None, "volume": None, "series_overrides": []})


def delete_series(slug: str) -> None:
    """Volumes become standalone books again; they keep the settings and the Bible entries they
    see at this point. The folder goes first and in one step: if a file of it stays in use, or
    if a volume cannot be changed, the series and all its volumes are as before."""
    try:
        series = store.get_series(slug)
        for volume in series.volumes:
            variants.require_no_variants(volume)
        # All before the first one leaves: that changes the numbers of the others
        seen = [
            (projects.get_project(volume), bible.volume_entities(slug, volume))
            for volume in series.volumes
        ]
        # As written, without the settings of the series
        stored = {volume: projects.stored(volume) for volume in series.volumes}
    except PermissionError:
        log.warning("The series %s cannot be read", slug, exc_info=True)
        raise conflict("series.in_use", title=slug) from None
    changed: list[tuple[Project | None, Copied]] = []

    def detach(done) -> None:
        for project, entities in seen:
            copied: Copied = []
            changed.append((stored[project.slug], copied))
            copy_entries(entities, project.slug, copied)
            projects.replace_project(standalone(project))
            done(project.slug)

    try:
        swap.remove(store.series_dir(slug), detach, lambda: _undo(changed))
    except PermissionError:
        log.warning("Could not delete the series %s", slug, exc_info=True)
        raise conflict("series.in_use", title=series.title) from None


def _undo(changed: list[tuple[Project | None, Copied]]) -> None:
    """While the series is still away: nothing of this is shared with it."""
    failed = []
    for project, copied in reversed(changed):
        if project is None:
            continue
        try:
            for series_id, own_id in reversed(copied):
                bible.remap(project.slug, own_id, -series_id)
                volume_bible.delete_entity(project.slug, own_id)
            if projects.stored(project.slug) not in (None, project):
                projects.replace_project(project)
        except Exception:
            log.exception("%s could not be made a volume again", project.slug)
            failed.append(project.slug)
    if failed:
        raise RuntimeError(f"Volumes no longer as before: {', '.join(failed)}")
