"""Puts a finished project folder in the place of a project (import, adopting a plot variant), and
takes a series away for good.

Either the new project is there as a whole or the old one is; either the series is gone or it is
as before. Windows refuses to move a folder while a file in it is open, usually for a moment
only, so every move is tried again briefly.

In `.restore/` meanwhile: `replaced-<slug>.<random>`, the old project, or `removed-…`, the series,
and next to it a file `….running` until all is finished. Only the two together tell `recover` to
put the old folder back, never the state of its place: a request that still ran may have written
into it. The file also holds what else is to be taken back then (`_note`)."""

import errno
import json
import logging
import shutil
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from app import jsonfile
from app.backup import instance
from app.backup.layout import _staging_root
from app.errors import AppError
from app.projects import store as projects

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


def _move_away(folder: Path, prefix: str) -> Path:
    """From here on, and until `_finish`, the next start would put `folder` back."""
    instance.hold()
    old = _staging_root() / f"{prefix}{folder.name}.{uuid.uuid4().hex[:8]}"
    _marker(old).touch()
    try:
        jsonfile.retry(lambda: folder.replace(old))
    except BaseException:
        _marker(old).unlink(missing_ok=True)
        raise
    return old


type Joined = Callable[[str, bool], None]


@contextmanager
def replacing(folder: Path, new: Path) -> Iterator[Joined]:
    """`new` is in the place of `folder`, if there is one, while the block runs. If a move or
    the block fails, everything is as before. An OSError of the moves is raised as it is.
    Before the block makes the new project a volume, it calls `joined(series, created)`."""
    old = _move_away(folder, REPLACED) if folder.exists() else None

    def joined(series: str, created: bool) -> None:
        if old:
            _note(old, series=series, created=created)

    try:
        jsonfile.retry(lambda: place(new, folder, keep=False))
        yield joined
        if old:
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


def remove(folder: Path, detach: Callable[[Callable[[str], None]], None], undo: Callable) -> None:
    """Takes the series in `folder` away, then calls `detach(done)`, which calls `done(volume)`
    for every volume that needs the series no more. If anything fails, `undo()` takes back what
    `detach` did, and the series is as before."""
    old, detached = _move_away(folder, REMOVED), []

    def done(volume: str) -> None:
        detached.append(volume)
        _note(old, detached=detached)

    try:
        detach(done)
        _finish(old)
    except BaseException:
        try:
            undo()
        finally:
            _put_back(old, folder, None)
        raise


def _marker(old: Path) -> Path:
    return old.with_name(old.name + RUNNING)


def _note(old: Path, **facts: object) -> None:
    jsonfile.write_json(_marker(old), facts)


def _noted(old: Path) -> dict:
    """Empty if there is nothing to take back but the folder itself."""
    try:
        return json.loads(jsonfile.read_text(_marker(old)) or "{}")
    except (OSError, ValueError):
        log.warning("%s could not be read", _marker(old), exc_info=True)
        return {}


def _unfinished(slug: str) -> list[Path]:
    found = _staging_root().glob(f"{REPLACED}{slug}.*")
    return [old for old in found if old.is_dir() and _marker(old).exists()]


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
    if old:
        try:
            _marker(old).unlink(missing_ok=True)
        except OSError:  # Without its folder it means nothing, and the next start removes it
            log.warning("%s could not be deleted", _marker(old), exc_info=True)


def _leave_series(old: Path, slug: str) -> None:
    """The new project had become a volume, the old one was none of that series. A series the
    import created goes, unless another project here is a volume of it by now."""
    from app.series import store as series_store

    noted = _noted(old)
    if "series" not in noted:
        return
    folder = series_store.series_root() / noted["series"]
    try:
        series = series_store._read(folder)
        if series is None or slug not in series.volumes:
            return
        others = [volume for volume in series.volumes if volume != slug]
        if noted["created"] and not any(projects.stored(volume) for volume in others):
            jsonfile.retry(lambda: _keep(folder))
        else:
            series_store._write(series.model_copy(update={"volumes": others}))
    except Exception:  # Whatever is wrong with the series: the project itself matters more
        log.exception("%s is still a volume of %s", slug, folder.name)


def recover() -> None:
    """At the start: BookForge was stopped while a project was being replaced or a series deleted.
    Not while another BookForge runs: it is still at work."""
    if not instance.hold(wait=True):
        log.warning("Another BookForge uses the data folder: nothing is repaired")
        return
    root = _staging_root()
    for old in sorted([*root.glob(f"{REPLACED}*"), *root.glob(f"{REMOVED}*")]):
        try:
            if old.is_dir():
                _repair(old) if old.name.startswith(REPLACED) else _repair_series(old)
            elif not old.name.endswith(RUNNING) or not old.with_suffix("").exists():
                old.unlink()
        except Exception:  # The others still can be
            log.exception("Could not repair %s", old)
    for pattern in LEFTOVERS:
        for path in root.glob(pattern):
            if time.time() - path.stat().st_mtime > LEFTOVER_SECONDS:
                shutil.rmtree(path, ignore_errors=True)


def _repair(old: Path) -> None:
    folder = projects.projects_root() / old.name.removeprefix(REPLACED).split(".")[0]
    if not _marker(old).exists():
        # Finished, or left by a version up to 1.17, which put back only what was missing
        whole = (old / projects.PROJECT_FILE).is_file()
        if (folder / projects.PROJECT_FILE).is_file() or not whole:
            jsonfile.retry(lambda: _delete(old))
            return
    log.warning("Putting the project %s back in place", folder.name)
    _leave_series(old, folder.name)
    jsonfile.retry(lambda: place(old, folder, keep=True))
    _marker(old).unlink(missing_ok=True)


def _repair_series(old: Path) -> None:
    from app.series import store as series_store

    if not _marker(old).exists():  # The series was deleted
        jsonfile.retry(lambda: _delete(old))
        return
    folder = series_store.series_root() / old.name.removeprefix(REMOVED).split(".")[0]
    log.warning("Putting the series %s back in place", folder.name)
    detached = _noted(old).get("detached", [])
    try:
        if detached and (series := series_store._read(old)):
            volumes = [volume for volume in series.volumes if volume not in detached]
            data = series.model_copy(update={"volumes": volumes}).model_dump(mode="json")
            jsonfile.write_yaml(old / series_store.SERIES_FILE, data)
    except Exception:  # Back in its place it can at least be looked at
        log.exception("%s still lists %s", folder.name, ", ".join(detached))
    jsonfile.retry(lambda: place(old, folder, keep=True))
    _marker(old).unlink(missing_ok=True)
