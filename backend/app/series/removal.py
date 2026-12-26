"""Deletes a series, or removes one volume from it: volumes become standalone books and keep what
they saw of the series. A volume that is not on this computer has nothing to keep."""

import json
import logging
import sqlite3
import uuid
from pathlib import Path

from app import jsonfile
from app.backup import cause, swap
from app.backup.layout import _staging_root
from app.bible import store as volume_bible
from app.errors import AppError, conflict
from app.projects import store as projects
from app.projects.models import SHARED_FIELDS, Project
from app.series import bible, store
from app.series.models import Series, VolumeEntity
from app.variants import guards as variants

log = logging.getLogger(__name__)

# In `.restore/`: what a volume gets that is about to leave its series
LEAVING = "leaving-"

# What a volume gets from its series, see `store.resolve`
FROM_SERIES = {"series", "volume", "series_overrides", "language", "genre", *SHARED_FIELDS}
# Entries copied to a volume: ID in the series, ID in the volume's own Bible
type Copied = list[tuple[int, int]]


def copy_entries(entities: list[VolumeEntity], project_slug: str, copied: Copied) -> None:
    """When a volume leaves the series it keeps the entries it could see. `copied` grows with
    every entry, so that `_undo` knows them if a later one fails."""
    for e in entities:
        try:
            created = volume_bible.add_entity(project_slug, bible.as_own(e, project_slug))
        except AppError:
            log.info("Series entry %s already exists in %s", e.name, project_slug)
            continue
        copied.append((e.id, created.id))
        bible.remap(project_slug, -e.id, created.id)


def standalone(project: Project) -> Project:
    """With the effective settings, which are its own now."""
    return project.model_copy(update={"series": None, "volume": None, "series_overrides": []})


def files_here(volume: str) -> bool:
    """For a volume that cannot be opened: it is on this computer all the same."""
    try:
        return swap.is_waiting(volume) or any((projects.projects_root() / volume).iterdir())
    except (FileNotFoundError, NotADirectoryError):
        return False


def here(volume: str) -> Project | None:
    """None only for a volume that is really not on this computer: any other one would come back
    without what it saw of the series."""
    if swap.is_waiting(volume):
        raise conflict("backup.not_put_back", slug=volume)
    project = store.volume_here(volume)
    if project is None and files_here(volume):
        raise conflict("series.volume_incomplete", slug=volume)
    return project


def _notes(volume: str) -> list[Path]:
    """Removals of this volume that are not finished."""
    return list(_staging_root().glob(f"{LEAVING}{volume}.*"))


def forget_removal(volume: str) -> None:
    """Nothing is left to do for it: it has left, or an import made it anew."""
    for note in _notes(volume):
        try:
            jsonfile.retry(lambda note=note: note.unlink(missing_ok=True))
        except OSError:
            log.exception("The next start goes through %s again", note)


def _leave(slug: str, volume: str) -> None:
    series = store.get_series(slug)
    if volume in series.volumes:
        store._touch(series, volumes=[v for v in series.volumes if v != volume])


def remove_volume(slug: str, project_slug: str) -> Series:
    """The others go on seeing what they saw (`order.follow`). A volume that is here gets its
    copies and settings first; if that fails, nothing has changed, and after a stop the next
    start finishes it (`finish_removals`)."""
    with swap.working():  # A volume an import is replacing is not here for a moment
        store.require_volume(store.get_series(slug), project_slug)
        project = here(project_slug)
        variants.require_no_variants(project_slug)
        if project is None:
            _leave(slug, project_slug)
            return store.get_series(slug)
        if former := _notes(project_slug):  # It has some of its copies already
            _finish(former[0])
            forget_removal(project_slug)
            if project_slug not in (series := store.get_series(slug)).volumes:
                return series
            project = here(project_slug)
        plan = {project_slug: _kept(slug, project)}
        changed: list[tuple[Project, Copied]] = []
        note = _staging_root() / f"{LEAVING}{project_slug}.{uuid.uuid4().hex[:8]}"
        jsonfile.write_json(note, {"series": slug, "plan": plan})
        try:
            detach(plan, changed)
            _leave(slug, project_slug)
        except Exception:
            try:
                _undo(changed)
            except Exception as failed:
                log.exception("The next start finishes removing %s", project_slug)
                title = project.title
                raise AppError(500, "series.volume_not_finished", title=title) from failed
            forget_removal(project_slug)
            raise
        forget_removal(project_slug)
        return store.get_series(slug)


def _finish(note: Path) -> None:
    noted = json.loads(jsonfile.read_text(note))
    if (series := store._read(store.series_root() / noted["series"])) is not None:
        for volume in noted["plan"]:
            _leave(series.slug, volume)
    detach(noted["plan"])


def finish_removals() -> None:
    """At the start: BookForge was stopped, or the way back failed as well."""
    for note in _notes("*"):
        log.warning("Finishing the removal of a volume: %s", note.name)
        try:
            _finish(note)
        except ValueError:  # Damaged, e.g. after a power loss: the volume stays where it is
            log.exception("%s is damaged", note)
        except Exception:  # The others still can be
            log.exception("%s is left for the next start", note)
            continue
        note.unlink(missing_ok=True)


def delete_series(slug: str) -> None:
    """Volumes become standalone books again; they keep the settings and the Bible entries they
    see at this point. The folder goes first and in one step: if a file of it stays in use, or
    if a volume cannot be read or changed, the series and all its volumes are as before. Volumes
    that are not on this computer are left out; importing one creates the series again."""
    with swap.working():
        _delete(slug)


def _delete(slug: str) -> None:
    title = slug
    changed: list[tuple[Project, Copied]] = []
    try:
        series = store.get_series(slug)
        title = series.title
        for volume in series.volumes:
            variants.require_no_variants(volume)
        # All before the first one leaves: that changes the numbers of the others
        found = {volume: project for volume in series.volumes if (project := here(volume))}
        plan = {volume: _kept(slug, project) for volume, project in found.items()}
        folder = store.series_dir(slug)
        swap.remove(folder, plan, lambda: detach(plan, changed), lambda: _undo(changed))
    except (PermissionError, sqlite3.OperationalError) as exc:
        if isinstance(exc, sqlite3.Error) and not cause.is_locked(exc):
            raise
        log.warning("Could not delete the series %s", slug, exc_info=True)
        raise conflict("series.in_use", title=title) from None


def _kept(slug: str, project: Project) -> dict:
    """What the volume sees, as JSON: a start after a stop finishes with it. Every setting as
    (what is written now, what is to be written)."""
    volume = project.slug
    after = standalone(project).model_dump(mode="json", include=FROM_SERIES)
    before = (projects.stored(volume) or project).model_dump(mode="json", include=FROM_SERIES)
    settings = {field: (before[field], after[field]) for field in after}
    entries = [e.model_dump(mode="json") for e in bible.volume_entities(slug, volume)]
    return {"settings": settings, "entries": entries}


def detach(plan: dict, changed: list[tuple[Project, Copied]] | None = None) -> None:
    """Gives every volume what `plan` says. Without `changed` it was begun before, and any step may
    be done already: an entry that is there is the copy, and a setting that is not as it was has
    its new value or one the author chose since."""
    for volume, kept in plan.items():
        project = projects.stored(volume)
        if project is None:
            log.warning("%s is gone, so it keeps nothing of its series", volume)
            continue
        if changed is None and store.series_of_volume(volume):
            log.warning("%s is a volume of another series by now", volume)
            continue
        entries = [VolumeEntity.model_validate(e) for e in kept["entries"]]
        copied: Copied = []
        if changed is None:
            own = {(e.type, e.name): e.id for e in volume_bible.list_entities(volume)}
            for e in entries:
                if (e.type, e.name) in own:
                    bible.remap(volume, -e.id, own[e.type, e.name])
            entries = [e for e in entries if (e.type, e.name) not in own]
        else:
            changed.append((project, copied))
        copy_entries(entries, volume, copied)
        data = project.model_dump(mode="json")
        for field, (before, after) in kept["settings"].items():
            if data[field] == before:
                data[field] = after
        projects.replace_project(Project.model_validate(data))


def _undo(changed: list[tuple[Project, Copied]]) -> None:
    """Nothing of this is shared with the series."""
    for project, copied in reversed(changed):
        if projects.stored(project.slug) not in (None, project):
            projects.replace_project(project)
        for series_id, own_id in reversed(copied):
            bible.remap(project.slug, own_id, -series_id)
            volume_bible.delete_entity(project.slug, own_id)
