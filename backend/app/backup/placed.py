"""An import of a volume that is not finished (#497, #498). In `.restore/` lies until its end a file

- `placed-<slug>.<random>.running` if it replaces nothing. BookForge may be stopped after the folder
  is in place and before the book is in the list of its series. As a book of its own it would lose
  what it says about the entries of the series as soon as the author adds it as a volume.
- `arrived-…` if it replaced a project: only what comes after that may be missing. It holds what
  the entries of the old project were.

At the next start the lists of volumes decide. If the book is in a series, the import is finished.
If not, a book that was only placed goes, and the author imports it again; its folder is kept.
Neither happens if somebody has worked in the book since: then the note is an old one that could
not go, and says nothing about the book any more."""

import logging
import uuid
from pathlib import Path

from pydantic import TypeAdapter

from app import jsonfile
from app.backup import swap
from app.backup.layout import _staging_root
from app.bible.models import Entity
from app.projects import store as projects

log = logging.getLogger(__name__)

PLACED = "placed-"
ARRIVED = "arrived-"
type Entries = dict[int, Entity]
_ENTRIES = TypeAdapter(Entries)


def note(slug: str, prefix: str, before: Entries) -> None:
    path = _staging_root() / f"{prefix}{slug}.{uuid.uuid4().hex[:8]}{swap.RUNNING}"
    jsonfile.write_json(path, _ENTRIES.dump_python(before, mode="json"))


def _notes(slug: str, prefix: str) -> list[Path]:
    return list(_staging_root().glob(f"{prefix}{slug}.*{swap.RUNNING}"))


def forget(slug: str) -> None:
    """The import is finished, or taken back."""
    for path in [*_notes(slug, PLACED), *_notes(slug, ARRIVED)]:
        try:
            jsonfile.retry(lambda path=path: path.unlink(missing_ok=True))
        except OSError:
            log.exception("%s goes at the next start", path)


def repair() -> None:
    notes = {prefix: _notes("*", prefix) for prefix in (PLACED, ARRIVED)}
    for slug in {p.name.removeprefix(x).split(".")[0] for x, found in notes.items() for p in found}:
        try:
            _repair(slug)
            forget(slug)
        except Exception:  # The others still can be; this one the next time
            log.exception("The import of %s could not be finished", slug)


def _repair(slug: str) -> None:
    from app.backup import unpack
    from app.series import store as series_store

    folder = projects.projects_root() / slug
    if not folder.exists():
        return
    placed, arrived = _notes(slug, PLACED), _notes(slug, ARRIVED)
    if _changed_since(folder, [*placed, *arrived]):
        return
    if series_store.series_of_volume(slug):
        log.warning("Finishing the import of %s", slug)
        before: Entries = {}
        for path in arrived:
            before |= _ENTRIES.validate_python(swap.read_facts(path))
        unpack.complete(slug, before)
    elif not arrived:
        log.warning("The import of %s was not finished: import it again", slug)
        jsonfile.retry(lambda: swap._keep(folder))


def _changed_since(folder: Path, notes: list[Path]) -> bool:
    """All files of an import are written before its note, and moving the folder changes none."""
    noted = max(path.stat().st_mtime_ns for path in notes)
    return any(p.stat().st_mtime_ns > noted for p in folder.rglob("*") if p.is_file())
