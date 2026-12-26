"""Puts a finished project folder in the place of a project (import, adopting a plot variant), and
takes a series away for good.

Either the new project is there as a whole or the old one is; either the series is gone or it is
as before. Windows refuses to move a folder while a file in it is open, usually for a moment
only, so every move is tried again briefly.

In `.restore/` meanwhile: `replaced-<slug>.<random>`, the old project, or `removed-…`, the series,
and next to it a file `….running` until all is finished. Only the two together tell `recover` that
something is left to do, never the state of the place: a request that still ran may have written
into it. An unfinished replacement is taken back, also the series the file names (`_note`); an
unfinished deletion is finished from the plan in the file, which can be repeated safely. So is the
removal of one volume, from a file `leaving-…` (`app.series.removal`). The import of a
volume has a file of its own, `placed-…` or `arrived-…` (`app.backup.placed`)."""

import errno
import json
import logging
import shutil
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from app import jsonfile
from app.backup import instance
from app.backup.layout import _staging_root
from app.config import get_settings
from app.errors import AppError
from app.jobs import threads
from app.projects import store as projects

if TYPE_CHECKING:
    from app.backup import placed

log = logging.getLogger(__name__)

REPLACED = "replaced-"
REMOVED = "removed-"
RUNNING = ".running"
# What was in a place and is kept, because it may be all there is of something
DISPLACED = "displaced-"
STRAY = "stray-"
# Work folders nobody needs once BookForge was stopped. Not `old-`: up to version 1.17 that was
# a project itself.
LEFTOVERS = ("export-*", "import-*", "adopt-*", "variant-*", "discarded-*", f"{STRAY}*")
# Younger ones may belong to a BookForge that runs: a second one cleans up before it notices
LEFTOVER_SECONDS = 24 * 3600
LOOK_AGAIN_SECONDS = 1.0


def _aside(folder: Path, prefix: str) -> Path:
    """Moves `folder` to a name of its own in `.restore/`. Short, as the paths in it may be
    almost as long as Windows allows."""
    target = _staging_root() / f"{prefix}{folder.name.split('.')[0]}.{uuid.uuid4().hex[:8]}"
    folder.replace(target)
    return target


def _keep(folder: Path) -> None:
    log.warning("Kept %s as %s", folder, _aside(folder, DISPLACED))


def _delete(folder: Path) -> None:
    """Under another name first: what cannot be deleted must not look like a project."""
    shutil.rmtree(_aside(folder, STRAY), ignore_errors=True)


def place(new: Path, folder: Path, *, keep: bool) -> None:
    """Moves `new` to `folder`. What is there, although nothing should be, goes: a request that
    saved while the place was empty makes the folder anew. With `keep` it is kept."""
    if folder.exists():
        (_keep if keep else _delete)(folder)
    try:
        new.replace(folder)
    except OSError as exc:
        # Made anew just now: Windows calls that access denied, which `retry` waits for
        if exc.errno in (errno.ENOTEMPTY, errno.EEXIST):
            raise PermissionError(exc.errno, exc.strerror, str(folder)) from exc
        raise


def _move_away(folder: Path, prefix: str, **facts: object) -> Path:
    """From here on, and until `_finish`, the next start would find something to do."""
    old = _staging_root() / f"{prefix}{folder.name}.{uuid.uuid4().hex[:8]}"
    _note(old, **facts)
    try:
        jsonfile.retry(lambda: folder.replace(old))
    except BaseException:
        _marker(old).unlink(missing_ok=True)
        raise
    return old


# One replacement, deletion or repair at a time
_at_work = threading.RLock()
_repaired: set[Path] = set()


@contextmanager
def working() -> Iterator[None]:
    """Around all of an import, an adoption or a deletion, from before it looks at what is there: a
    repair the start had to leave to later is done first, and none comes in between. Otherwise it
    could put a project back that is then replaced without being in the safety backup."""
    with _at_work:
        if get_settings().bookforge_data not in _repaired and instance.hold():
            _repair_all()
        yield


type Joined = Callable[[str, bool], None]


@contextmanager
def replacing(
    folder: Path, new: Path, *, volume: "placed.Entries | None" = None
) -> Iterator[Joined]:
    """`new` is in the place of `folder`, if there is one, while the block runs. If a move or
    the block fails, everything is as before. An OSError of the moves is raised as it is.
    Before the block makes the new project a volume, it calls `joined(series, created)`. Then
    `volume` says what the entries of the old project are, and the caller ends with
    `placed.forget`. Only within `working`."""
    from app.backup import placed

    old = _move_away(folder, REPLACED) if folder.exists() else None
    if volume is not None and not old:
        placed.note(folder.name, placed.PLACED, {})

    def joined(series: str, created: bool) -> None:
        if old:
            _note(old, series=series, created=created)

    try:
        jsonfile.retry(lambda: place(new, folder, keep=False))
        yield joined
        if old:
            if volume is not None:
                placed.note(folder.name, placed.ARRIVED, volume)
            _finish(old)
    except BaseException:
        _put_back(old, folder, new)
        raise
    # A former attempt that could not be put back: from now on this project is the valid one
    for former in _unfinished(folder.name):
        try:
            jsonfile.retry(lambda former=former: _keep(former))
            _marker(former).unlink(missing_ok=True)
        except OSError:
            log.exception("%s would be put back at the next start", former)


def remove(folder: Path, plan: dict, detach: Callable[[], None], undo: Callable[[], None]) -> None:
    """Takes the series in `folder` away, then calls `detach()`. If that fails, `undo()` takes back
    what it did, and the series is as before. What is left undone the next start finishes from
    `plan` (`removal.detach`): after a stop, or if there was no way back either. Only within
    `working`."""
    old = _move_away(folder, REMOVED, plan=plan)
    try:
        detach()
        _finish(old)
    except BaseException as exc:
        try:
            undo()
            _note(old, plan=plan, undone=True)
        except Exception as failed:
            log.exception("The next start finishes deleting the series %s", folder.name)
            raise AppError(500, "series.not_finished", slug=folder.name) from failed
        _put_back(old, folder, None)
        raise exc


def _marker(old: Path) -> Path:
    return old.with_name(old.name + RUNNING)


def _note(old: Path, **facts: object) -> None:
    jsonfile.write_json(_marker(old), facts)


def _noted(old: Path) -> dict:
    return read_facts(_marker(old))


def read_facts(marker: Path) -> dict:
    """Empty if the file is damaged, e.g. after a power loss. One that cannot be opened is an
    error: what it says is not known yet."""
    try:
        return json.loads(jsonfile.read_text(marker))
    except ValueError:
        log.warning("%s is damaged", marker, exc_info=True)
        return {}


def _unfinished(slug: str) -> list[Path]:
    found = _staging_root().glob(f"{REPLACED}{slug}.*")
    return [old for old in found if old.is_dir() and _marker(old).exists()]


def is_waiting(slug: str) -> bool:
    """The project, or a former state of it, is put back at the next start."""
    return bool(_unfinished(slug))


def _finish(old: Path) -> None:
    """From here on the new project is the valid one: `recover` needs `old` and its marker, so
    it is enough that one of them can go."""
    try:
        jsonfile.retry(lambda: _marker(old).unlink(missing_ok=True))
    except OSError:
        jsonfile.retry(lambda: _delete(old))
        return
    try:
        jsonfile.retry(lambda: _delete(old))
    except OSError:
        log.warning("%s goes at the next start", old, exc_info=True)


def _put_back(old: Path | None, folder: Path, new: Path | None) -> None:
    from app.backup import placed

    try:
        if old:
            _leave_series(old, folder.name)
            jsonfile.retry(lambda: place(old, folder, keep=False))
        elif new and folder.exists():
            jsonfile.retry(lambda: folder.replace(new))
    except OSError as exc:
        log.exception("%s could not be put back", folder.name)
        code = "backup.not_put_back" if old else "backup.import_incomplete"
        if old and old.name.startswith(REMOVED):
            code = "series.not_put_back"
        # i18n-codes: backup.not_put_back backup.import_incomplete series.not_put_back
        raise AppError(500, code, slug=folder.name) from exc
    finally:
        if new:  # Also if it stays without its series: the answer tells the author
            placed.forget(folder.name)
    if old:
        try:
            _marker(old).unlink(missing_ok=True)
        except OSError:  # Without its folder it means nothing, and the next start removes it
            log.warning("%s could not be deleted", _marker(old), exc_info=True)


def _leave_series(old: Path, slug: str) -> None:
    """The new project had become a volume, the old one was none of that series. A series the
    import created goes, unless another project here is a volume of it by now."""
    from app.series import order
    from app.series import store as series_store

    try:
        noted = _noted(old)
        if "series" not in noted:
            return
        folder = series_store.series_root() / noted["series"]
        series = series_store._read(folder)
        if series is None or slug not in series.volumes:
            return
        others = [volume for volume in series.volumes if volume != slug]
        if noted["created"] and not any(projects.stored(volume) for volume in others):
            jsonfile.retry(lambda: _keep(folder))
        else:
            order.take_back(series, slug)
    except Exception:  # Whatever is wrong with the series: the project itself matters more
        log.exception("%s may still be a volume of the series of the import", slug)


def recover() -> None:
    """At the start: BookForge was stopped while a project was being replaced or a series deleted.
    Not while another BookForge runs, which may be at work, but as soon as it has ended: after a
    quick restart the old one can take a while."""
    with _at_work:
        if instance.hold():
            _repair_all()
            return
    log.warning("Another BookForge uses the data folder: nothing is repaired until it has ended")
    data = get_settings().bookforge_data
    threads.spawn(lambda: _recover_later(data), name="recover")


def _recover_later(data: Path) -> None:
    while data not in _repaired:
        with _at_work:
            if data not in _repaired and instance.hold():
                _repair_all()
                return
        time.sleep(LOOK_AGAIN_SECONDS)


def _repair_all() -> None:
    _repaired.add(get_settings().bookforge_data)
    from app.backup import placed
    from app.series import removal

    root = _staging_root()
    # Projects first: a volume must be there when it gets what it saw of its series
    _repair_each(sorted(root.glob(f"{REPLACED}*")))
    placed.repair()
    removal.finish_removals()
    _repair_each(sorted(root.glob(f"{REMOVED}*")))
    for pattern in LEFTOVERS:
        for path in root.glob(pattern):
            if time.time() - path.stat().st_mtime > LEFTOVER_SECONDS:
                shutil.rmtree(path, ignore_errors=True)


def _repair_each(paths: list[Path]) -> None:
    for old in paths:
        try:
            if old.is_dir():
                _repair(old) if old.name.startswith(REPLACED) else _repair_series(old)
            elif not old.name.endswith(RUNNING) or not old.with_suffix("").exists():
                old.unlink(missing_ok=True)
        except Exception:  # The others still can be
            log.exception("Could not repair %s", old)


def _repair(old: Path) -> None:
    from app.backup import placed

    folder = projects.projects_root() / old.name.removeprefix(REPLACED).split(".")[0]
    if not _marker(old).exists():
        # Finished, or left by a version up to 1.17, which put back only what was missing
        whole = (old / projects.PROJECT_FILE).is_file()
        if (folder / projects.PROJECT_FILE).is_file() or not whole:
            jsonfile.retry(lambda: _delete(old))
            return
    log.warning("Putting the project %s back in place", folder.name)
    placed.forget(folder.name)  # First: it is about the project that goes, not about this one
    _leave_series(old, folder.name)
    jsonfile.retry(lambda: place(old, folder, keep=True))
    _marker(old).unlink(missing_ok=True)


def _repair_series(old: Path) -> None:
    from app.series import removal
    from app.series import store as series_store

    if not _marker(old).exists():  # The series was deleted
        jsonfile.retry(lambda: _delete(old))
        return
    folder = series_store.series_root() / old.name.removeprefix(REMOVED).split(".")[0]
    noted, new = _noted(old), series_store._read(folder)  # `new`: made anew by the author
    plan, undone = noted.get("plan"), noted.get("undone")
    if plan is not None and (new or not undone):
        log.warning("Finishing the deletion of the series %s", folder.name)
        removal.detach(plan)
        if not undone:
            _finish(old)
            return
    # Not deleted, or nothing says what its volumes saw: never thrown away
    if new:
        jsonfile.retry(lambda: _keep(old))
    else:
        log.warning("Putting the series %s back in place", folder.name)
        if series := series_store._read(old):  # A volume with another series by now keeps that
            volumes = [v for v in series.volumes if not series_store.series_of_volume(v)]
            if volumes != series.volumes:
                data = series.model_copy(update={"volumes": volumes}).model_dump(mode="json")
                jsonfile.write_yaml(old / series_store.SERIES_FILE, data)
        jsonfile.retry(lambda: place(old, folder, keep=True))
    _marker(old).unlink(missing_ok=True)
